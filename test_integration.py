"""Member 4 integration tests: whole-system flows driven through the real menus and MainController."""
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from scppms.app import build_app
from scppms.models import FineStatus, GuestRequestStatus, PermitStatus, SpaceStatus
from scppms.services import AppError
from scppms.views import AdminMenu, MainMenu, SecurityMenu, UserMenu
from tests.helpers import AppCase

TODAY = date.today().isoformat()
NEXT_MONTH = (date.today() + timedelta(days=30)).isoformat()


class TestMenusByRole(AppCase, unittest.TestCase):
    def setUp(self):
        self.make_app()

    def labels(self, menu):
        return [label for label, _ in menu.entries]

    def test_each_role_gets_its_own_menu(self):
        self.assertIsInstance(self.app.controller.root_menu(), MainMenu)
        self.app.auth.register("20250001", "Sara", "s@u.edu", "Passw0rd1")
        self.login_as("20250001", "Passw0rd1")
        self.assertIsInstance(self.app.controller.root_menu(), UserMenu)
        self.login_as("admin", "Admin@12345")
        self.assertIsInstance(self.app.controller.root_menu(), AdminMenu)
        self.login_as("security", "Security@12345")
        self.assertIsInstance(self.app.controller.root_menu(), SecurityMenu)

    def test_guest_menu_has_no_admin_or_user_actions(self):
        labels = self.labels(MainMenu())
        self.assertIn("Guest registration (visitor parking request)", labels)
        self.assertNotIn("Admin dashboard", labels)
        self.assertNotIn("Pay a fine", labels)

    def test_every_menu_target_has_a_handler(self):
        """No menu item may point to a missing action (catches wiring mistakes)."""
        def keys(menu):
            for _, target in menu.entries:
                if isinstance(target, str):
                    yield target
                else:
                    yield from keys(target)
        for menu in (MainMenu(), UserMenu(), AdminMenu(), SecurityMenu()):
            for key in keys(menu):
                self.assertTrue(key in ("exit", "back") or key in self.app.controller.handlers, key)

    def test_invalid_choice_does_not_crash(self):
        self.run_menu("99", "abc", "Exit")
        self.assertEqual(self.view.text.count("Invalid choice."), 2)


class TestEndToEndFlows(AppCase, unittest.TestCase):
    def setUp(self):
        self.make_app()

    def test_student_parks_after_admin_approvals_through_menus(self):
        a = self.app
        # 1. student registers, logs in, registers a vehicle, logs out
        self.run_menu(
            "Register", "20250001", "Sara Ali", "sara@u.edu", "Passw0rd1", "",
            "Login", "20250001", "Passw0rd1",
            "My vehicles", "Register vehicle", "ABC 1234", "Toyota", "White", str(self.photo), "Back",
            "Logout", "Exit")
        self.assertEqual(a.vehicle_repo.by_owner("20250001")[0].status, "Pending Verification")
        vehicle_id = a.vehicle_repo.by_owner("20250001")[0].vehicle_id

        # 2. permit request is refused while the vehicle is unverified
        self.run_menu(
            "Login", "20250001", "Passw0rd1",
            "My permits", "Request parking permit",
            str(vehicle_id), TODAY, NEXT_MONTH, "n", "Back", "Logout", "Exit")   # "n" = do not try again
        self.assertIn("must be verified", self.view.text)

        # 3. admin verifies the vehicle (2FA code read at run time)
        self.run_menu(
            "Login", "admin", "Admin@12345", lambda: self.last_code(),
            "Vehicles & permits", "Verify / reject vehicles", str(vehicle_id), "v", "Back", "Logout", "Exit")
        self.assertEqual(a.vehicle_repo.get(vehicle_id).status, "Verified")

        # 4. student requests a permit
        self.run_menu(
            "Login", "20250001", "Passw0rd1",
            "My permits", "Request parking permit", str(vehicle_id), TODAY, NEXT_MONTH, "Back", "Logout", "Exit")
        permit = a.permit_repo.by_user("20250001")[0]
        self.assertEqual(permit.status, PermitStatus.PENDING)

        # 5. parking is refused until the admin approves the permit
        self.run_menu(
            "Login", "20250001", "Passw0rd1",
            "Parking", "Park my vehicle (assign a space)", "B-01", str(vehicle_id), "n", "Back", "Logout", "Exit")
        self.assertIn("valid, approved parking permit", self.view.text)

        self.run_menu(
            "Login", "admin", "Admin@12345", lambda: self.last_code(),
            "Vehicles & permits", "Approve a permit", permit.permit_id, "Back", "Logout", "Exit")
        self.assertEqual(a.permit_repo.get(permit.permit_id).status, PermitStatus.APPROVED)

        # 6. now the student can park and the space becomes occupied
        self.run_menu(
            "Login", "20250001", "Passw0rd1",
            "Parking", "Park my vehicle (assign a space)", "B-01", str(vehicle_id), "Back", "Logout", "Exit")
        self.assertEqual(a.space_repo.get("B-01").status, SpaceStatus.OCCUPIED)
        self.assertEqual(a.space_repo.get("B-01").current_vehicle_plate, "ABC1234")

    def test_guest_visit_flow_through_menus(self):
        a = self.app
        self.run_menu("Guest registration (visitor parking request)",
                      "Omar Guest", "omar@x.com", "01012345678", "XYZ 777", "Honda", TODAY, "Meeting", "Exit")
        guest = a.guest_repo.all()[0]
        self.assertEqual(guest.status, GuestRequestStatus.PENDING)

        self.run_menu(
            "Login", "admin", "Admin@12345", lambda: self.last_code(),
            "Guests", "Approve a guest request", guest.guest_id,
            "Assign a space to a guest (check in)", guest.guest_id, "G-01",
            "Back", "Dashboard summary", "Logout", "Exit")
        self.assertEqual(a.guest_repo.get(guest.guest_id).status, GuestRequestStatus.CHECKED_IN)
        self.assertEqual(a.space_repo.get("G-01").status, SpaceStatus.OCCUPIED)
        self.assertIn("Guests currently checked in: 1", self.view.text)

        self.run_menu(
            "Login", "security", "Security@12345", lambda: self.last_code(),
            "Guest check-out", guest.guest_id, "Logout", "Exit")
        self.assertEqual(a.space_repo.get("G-01").status, SpaceStatus.AVAILABLE)

    def test_violation_fine_payment_flow_through_menus(self):
        a = self.app
        a.auth.register("20250001", "Sara", "s@u.edu", "Passw0rd1")
        self.run_menu(
            "Login", "security", "Security@12345", lambda: self.last_code(),
            "Record a violation", "20250001", "ABC 1234", "Parked in a reserved space", "150", "Logout", "Exit")
        fine = a.fine_repo.by_user("20250001")[0]
        self.assertEqual(fine.amount, 150.0)
        self.assertEqual(fine.status, FineStatus.UNPAID)

        self.run_menu(
            "Login", "20250001", "Passw0rd1",
            "Violations & fines", "Pay a fine", fine.fine_id, "Back", "Logout", "Exit")
        self.assertEqual(a.fine_repo.get(fine.fine_id).status, FineStatus.PAID)

    def test_appeal_approved_waives_fine(self):
        a = self.app
        a.auth.register("20250001", "Sara", "s@u.edu", "Passw0rd1")
        self.login_as("security", "Security@12345")
        violation, fine = a.violation_service.record_violation("20250001", "ABC1234", "No permit", 100)
        self.login_as("20250001", "Passw0rd1")
        a.violation_service.appeal_violation(violation.violation_id, "Permit was valid")
        a.auth.logout()
        self.run_menu(
            "Login", "admin", "Admin@12345", lambda: self.last_code(),
            "Violations & fines", "Review appeals", violation.violation_id, "y", "Back", "Logout", "Exit")
        self.assertEqual(a.fine_repo.get(fine.fine_id).status, FineStatus.WAIVED)


class TestIntegrationRules(AppCase, unittest.TestCase):
    """Rules that only exist because the modules are connected."""

    def setUp(self):
        self.make_app()
        a = self.app
        a.auth.register("20250001", "Sara", "s@u.edu", "Passw0rd1")
        self.login_as("20250001", "Passw0rd1")
        self.vehicle = a.vehicle_service.register("ABC 1234", "Toyota", "White", str(self.photo))

    def verify_and_permit(self, approve=True):
        a = self.app
        self.login_as("admin", "Admin@12345")
        a.verification.verify(self.vehicle.vehicle_id)
        self.login_as("20250001", "Passw0rd1")
        permit = a.permit_service.request_permit(self.vehicle.vehicle_id, TODAY, NEXT_MONTH)
        if approve:
            self.login_as("admin", "Admin@12345")
            a.permit_service.approve_permit(permit.permit_id)
            self.login_as("20250001", "Passw0rd1")
        return permit

    def test_only_admin_can_verify_vehicles(self):
        with self.assertRaises(AppError):
            self.app.verification.verify(self.vehicle.vehicle_id)

    def test_rejected_vehicle_cannot_get_permit(self):
        a = self.app
        self.login_as("admin", "Admin@12345")
        a.verification.reject(self.vehicle.vehicle_id)
        with self.assertRaises(AppError):
            a.verification.verify(self.vehicle.vehicle_id)      # already decided
        self.login_as("20250001", "Passw0rd1")
        with self.assertRaises(AppError):
            a.permit_service.request_permit(self.vehicle.vehicle_id, TODAY, NEXT_MONTH)

    def test_cannot_remove_vehicle_with_active_or_pending_permit(self):
        self.verify_and_permit(approve=False)
        with self.assertRaises(AppError):
            self.app.vehicle_service.remove(self.vehicle.vehicle_id)

    def test_can_remove_vehicle_without_permit(self):
        self.app.vehicle_service.remove(self.vehicle.vehicle_id)
        self.assertEqual(self.app.vehicle_service.list_mine(), [])

    def test_gate_decisions(self):
        a = self.app
        self.verify_and_permit(approve=True)
        self.login_as("security", "Security@12345")
        self.assertTrue(a.gate.check_plate("abc-1234").allowed)          # registered + valid permit
        self.assertFalse(a.gate.check_plate("ZZZ 999").allowed)          # unknown
        a.guest_service.register_guest_request("Omar", "o@x.com", "0100000000", "XYZ 777", "", TODAY, "")
        self.assertFalse(a.gate.check_plate("XYZ 777").allowed)          # guest still pending
        self.login_as("admin", "Admin@12345")
        guest = a.guest_repo.all()[0]
        a.guest_service.approve_guest_request(guest.guest_id)
        self.login_as("security", "Security@12345")
        decision = a.gate.check_plate("XYZ 777")
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.category, "Guest")

    def test_students_cannot_release_spaces_or_check_out_guests(self):
        a = self.app
        self.verify_and_permit(approve=True)
        a.parking_service.assign_space_to_vehicle("B-01", self.vehicle.vehicle_id)   # student parks own car
        with self.assertRaises(AppError):
            a.parking_service.release_space("B-01")
        with self.assertRaises(AppError):
            a.guest_service.check_out_guest("GST-NOPE")
        self.assertEqual(a.space_repo.get("B-01").status, SpaceStatus.OCCUPIED)
        self.login_as("security", "Security@12345")
        a.parking_service.release_space("B-01")                                       # officer may
        self.assertEqual(a.space_repo.get("B-01").status, SpaceStatus.AVAILABLE)

    def test_gate_is_for_staff_only(self):
        with self.assertRaises(AppError):
            self.app.gate.check_plate("ABC 1234")

    def test_dashboard_counts(self):
        a = self.app
        self.verify_and_permit(approve=False)
        self.login_as("admin", "Admin@12345")
        summary = a.dashboard.summary()
        self.assertEqual(summary["Parking spaces (total)"], 8)
        self.assertEqual(summary["Pending permit requests"], 1)
        self.assertEqual(summary["Vehicles waiting for verification"], 0)

    def test_dashboard_is_admin_only(self):
        with self.assertRaises(AppError):
            self.app.dashboard.summary()

    def test_export_writes_json_without_secrets(self):
        a = self.app
        self.login_as("admin", "Admin@12345")
        paths = a.exporter.export_all()
        self.assertEqual({p.name for p in paths},
                         {"users.json", "vehicles.json", "permits.json", "spaces.json",
                          "guests.json", "bookings.json", "violations.json", "fines.json"})
        users = json.loads((paths[0].parent / "users.json").read_text(encoding="utf-8"))
        self.assertTrue(any(u["user_id"] == "20250001" for u in users))
        self.assertFalse(any("password_hash" in u for u in users))
        vehicles = json.loads((paths[0].parent / "vehicles.json").read_text(encoding="utf-8"))
        self.assertFalse(any("licence_file" in v for v in vehicles))

    def test_export_is_admin_only(self):
        with self.assertRaises(AppError):
            self.app.exporter.export_all()


class TestPersistence(AppCase, unittest.TestCase):
    def test_data_survives_restart(self):
        folder = tempfile.mkdtemp()
        db_file = str(Path(folder) / "scppms.db")
        first = self.make_app(db_file, folder)
        first.auth.register("20250001", "Sara", "s@u.edu", "Passw0rd1")
        first.auth.login("20250001", "Passw0rd1")
        first.vehicle_service.register("ABC 1234", "Toyota", "White", str(self.photo))
        first.db.close()

        second = self.make_app(db_file, folder)
        self.assertIsNotNone(second.users.get("20250001"))
        self.assertEqual(second.vehicle_repo.by_owner("20250001")[0].plate, "ABC1234")
        self.assertEqual(len(second.space_repo.all()), 8)               # seed is not duplicated
        second.db.close()


if __name__ == "__main__":
    unittest.main()
