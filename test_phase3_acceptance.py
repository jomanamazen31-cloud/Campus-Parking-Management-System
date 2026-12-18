"""Phase 3 tests for the Section 10 acceptance cases added at the final review.

AT numbers follow the Phase 2 document (Section 10).
"""
import unittest
from datetime import date, datetime, timedelta

from scppms.models import GuestPass, Reservation, Staff, Student
from scppms.services import AppError
from tests.helpers import AppCase

TODAY = date.today()
D = lambda n: (TODAY + timedelta(days=n)).isoformat()  # noqa: E731
T = lambda days, hour: (datetime.now() + timedelta(days=days)).strftime(f"%Y-%m-%d {hour:02d}:00")  # noqa: E731


class Base(AppCase, unittest.TestCase):
    def setUp(self):
        self.make_app()
        a = self.app
        a.auth.register("20250001", "Sara", "sara@u.edu", "Passw0rd1")
        self.login_as("20250001", "Passw0rd1")
        v = a.vehicle_service.register("ABC 1234", "Toyota", "White", str(self.photo))
        self.vid = v.vehicle_id
        self.login_as("admin", "Admin@12345")
        a.verification.verify(self.vid)
        self.login_as("20250001", "Passw0rd1")
        permit = a.permit_service.request_permit(self.vid, D(0), D(30))
        self.login_as("admin", "Admin@12345")
        a.permit_service.approve_permit(permit.permit_id)
        self.login_as("20250001", "Passw0rd1")


class TestReservations(Base):          # FR8 / NFR5 (AT: reserve, overlap rejected)
    def test_reserve_and_overlap_rejected(self):
        r = self.app.reservations.reserve("B-01", self.vid, T(1, 9), T(1, 11))
        self.assertEqual(r.status, "Active")
        with self.assertRaisesRegex(AppError, "already reserved"):
            self.app.reservations.reserve("B-01", self.vid, T(1, 10), T(1, 12))

    def test_back_to_back_is_allowed(self):
        self.app.reservations.reserve("B-01", self.vid, T(1, 9), T(1, 11))
        self.app.reservations.reserve("B-01", self.vid, T(1, 11), T(1, 13))

    def test_cancel_frees_the_slot(self):
        r = self.app.reservations.reserve("B-01", self.vid, T(1, 9), T(1, 11))
        self.app.reservations.cancel(r.reservation_id)
        self.app.reservations.reserve("B-01", self.vid, T(1, 9), T(1, 11))

    def test_rules(self):
        svc = self.app.reservations
        with self.assertRaisesRegex(AppError, "after start"):
            svc.reserve("B-01", self.vid, T(1, 11), T(1, 9))
        with self.assertRaisesRegex(AppError, "past"):
            svc.reserve("B-01", self.vid, T(-1, 9), T(-1, 10))
        with self.assertRaisesRegex(AppError, "Staff zone"):
            svc.reserve("A-01", self.vid, T(1, 9), T(1, 10))      # students cannot use the Staff zone
        with self.assertRaisesRegex(AppError, "not found"):
            svc.reserve("Z-99", self.vid, T(1, 9), T(1, 10))

    def test_needs_valid_permit(self):
        self.app.auth.register("20250002", "Omar", "o@u.edu", "Passw0rd1")
        self.login_as("20250002", "Passw0rd1")
        v = self.app.vehicle_service.register("XYZ 99", "Kia", "Red", str(self.photo))
        with self.assertRaisesRegex(AppError, "belong|permit"):
            self.app.reservations.reserve("B-02", v.vehicle_id, T(1, 9), T(1, 10))


class TestGuestPasses(Base):           # FR10/FR11, UC07 as a normal use case
    def test_issue_extend_cancel(self):
        svc = self.app.guest_passes
        p = svc.issue("Visitor One", "GST 111", D(0), D(1))
        self.assertTrue(p.qr_code)
        svc.extend(p.pass_id, D(2))
        self.assertEqual(svc.mine()[0].end_date, D(2))
        svc.cancel(p.pass_id)
        self.assertEqual(svc.mine()[0].status, "Canceled")

    def test_max_three_active_passes(self):
        svc = self.app.guest_passes
        for i in range(3):
            svc.issue(f"V{i}", f"GST {i + 1}", D(0), D(0))
        with self.assertRaisesRegex(AppError, "3 active"):
            svc.issue("V4", "GST 44", D(0), D(0))
        svc.cancel(svc.mine()[0].pass_id)                    # cancelling frees a slot
        svc.issue("V4", "GST 44", D(0), D(0))

    def test_duration_limits(self):
        svc = self.app.guest_passes
        with self.assertRaisesRegex(AppError, "at most 3"):
            svc.issue("V", "GST 1", D(0), D(3))
        p = svc.issue("V", "GST 1", D(0), D(2))
        with self.assertRaisesRegex(AppError, "at most 3"):
            svc.extend(p.pass_id, D(3))

    def test_cannot_touch_someone_elses_pass(self):
        p = self.app.guest_passes.issue("V", "GST 1", D(0), D(1))
        self.app.auth.register("20250003", "Mona", "m@u.edu", "Passw0rd1")
        self.login_as("20250003", "Passw0rd1")
        with self.assertRaisesRegex(AppError, "not found"):
            self.app.guest_passes.cancel(p.pass_id)

    def test_admin_cannot_issue(self):
        self.login_as("admin", "Admin@12345")
        with self.assertRaisesRegex(AppError, "students and staff"):
            self.app.guest_passes.issue("V", "GST 1", D(0), D(1))


class TestGateAnprQr(Base):            # FR12: >= 85 % confidence, otherwise QR
    def test_low_confidence_asks_for_qr(self):
        self.login_as("security", "Security@12345")
        d = self.app.gate.check_plate_with_confidence("ABC 1234", 70)
        self.assertFalse(d.allowed)
        self.assertIn("QR", d.message)

    def test_good_confidence_uses_permit(self):
        self.login_as("security", "Security@12345")
        self.assertTrue(self.app.gate.check_plate_with_confidence("ABC 1234", 90).allowed)
        self.assertFalse(self.app.gate.check_plate_with_confidence("NOPE 1", 99).allowed)

    def test_qr_of_guest_pass_opens_gate_and_is_logged(self):
        p = self.app.guest_passes.issue("V", "GST 1", D(0), D(1))
        self.login_as("security", "Security@12345")
        self.assertTrue(self.app.gate.check_qr(p.qr_code).allowed)
        self.assertFalse(self.app.gate.check_qr("BADCODE").allowed)
        log = self.app.gate.log.all()
        self.assertEqual([row["allowed"] for row in log], [1, 0])

    def test_canceled_pass_qr_denied(self):
        p = self.app.guest_passes.issue("V", "GST 1", D(0), D(1))
        self.app.guest_passes.cancel(p.pass_id)
        self.login_as("security", "Security@12345")
        self.assertFalse(self.app.gate.check_qr(p.qr_code).allowed)


class TestAppealsNotificationsReports(Base):
    def _violation(self, days_ago=0):
        self.login_as("security", "Security@12345")
        v, _ = self.app.violation_service.record_violation("20250001", "ABC1234", "Wrong zone", 150)
        if days_ago:
            v.recorded_date = D(-days_ago)
            self.app.violation_repo.save(v)
        self.login_as("20250001", "Passw0rd1")
        return v

    def test_appeal_inside_7_days_ok(self):
        v = self._violation(days_ago=7)
        self.app.violation_service.appeal_violation(v.violation_id, "I had a permit")

    def test_appeal_after_7_days_rejected(self):
        v = self._violation(days_ago=8)
        with self.assertRaisesRegex(AppError, "7-day"):
            self.app.violation_service.appeal_violation(v.violation_id, "late")

    def test_notifications_created_and_marked_read(self):
        self.assertTrue(any("approved" in n.message for n in self.app.notifications.mine(mark_read=False)))
        self.app.notifications.mine()          # opening the inbox marks everything as read
        self.assertTrue(all(n.read for n in self.app.notifications.notifications.by_user("20250001")))

    def test_report_by_date_range(self):
        self._violation()
        self.login_as("admin", "Admin@12345")
        report = self.app.reports.activity(D(-1), D(1))
        self.assertEqual(report["Violations recorded"], 1)
        self.assertEqual(report["Fines issued (EGP)"], 150)
        with self.assertRaisesRegex(AppError, "before"):
            self.app.reports.activity(D(1), D(-1))

    def test_report_is_admin_only(self):
        with self.assertRaises(AppError):
            self.app.reports.activity(D(-1), D(1))


class TestModels(unittest.TestCase):
    def test_student_and_staff_methods(self):          # instructor note 2
        s, f = Student("1", "A", "a@u.edu"), Staff("2", "B", "b@u.edu")
        self.assertNotIn("Staff", s.allowed_zones())
        self.assertIn("Staff", f.allowed_zones())
        self.assertLess(s.permit_fee(), f.permit_fee())
        self.assertFalse(s.can_receive_designated_space())
        self.assertTrue(f.can_receive_designated_space())

    def test_reservation_overlap_math(self):
        r = Reservation("R", "A", "u", "P", "2026-01-01T09:00", "2026-01-01T10:00")
        self.assertTrue(r.overlaps("2026-01-01T09:30", "2026-01-01T11:00"))
        self.assertFalse(r.overlaps("2026-01-01T10:00", "2026-01-01T11:00"))

    def test_guest_pass_validation(self):
        with self.assertRaises(ValueError):
            GuestPass("G", "h", "v", "P", "2026-01-01", "2026-01-05")


class TestTryAgain(Base):              # instructor note 3: "try again" path in the console flow
    def test_retry_after_error_then_success(self):
        self.run_menu("Guest passes", "Issue a guest pass",
                      "Visitor", "GST 1", D(0), D(9), "y",          # 10 days -> error -> try again
                      "Visitor", "GST 1", D(0), D(1), "Back", "Logout", "Exit")
        self.assertEqual(len(self.app.guest_pass_repo.by_host("20250001")), 1)
        self.assertEqual(self.view.text.count("Error:"), 1)

    def test_decline_retry_returns_to_menu(self):
        self.run_menu("Guest passes", "Issue a guest pass", "Visitor", "GST 1", D(0), D(9), "n",
                      "Back", "Logout", "Exit")
        self.assertEqual(self.app.guest_pass_repo.by_host("20250001"), [])


if __name__ == "__main__":
    unittest.main()
