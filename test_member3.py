"""Automated unit tests for Member 3: Parking Spaces, Guests, Violations & Fines."""
import unittest
from datetime import date, timedelta

from scppms.models import (
    Admin,
    BookingStatus,
    FineStatus,
    GuestRequestStatus,
    SpaceStatus,
    Student,
    ViolationStatus,
)
from scppms.permit_service import PermitService
from scppms.repositories import (
    SqliteBookingRepository,
    SqliteFineRepository,
    SqliteGuestRepository,
    SqliteParkingSpaceRepository,
    SqlitePermitRepository,
    SqliteUserRepository,
    SqliteVehicleRepository,
    SqliteViolationRepository,
    connect,
)
from scppms.member3_services import GuestService, ParkingService, ViolationService
from scppms.services import AppError


class FakeAuth:
    def __init__(self, user=None):
        self.user = user

    def require_user(self):
        if not self.user:
            raise AppError("Not logged in.")
        return self.user


class TestMember3(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.users = SqliteUserRepository(self.db)
        self.vehicles = SqliteVehicleRepository(self.db)
        self.permits = SqlitePermitRepository(self.db)
        self.spaces = SqliteParkingSpaceRepository(self.db)
        self.guests = SqliteGuestRepository(self.db)
        self.bookings = SqliteBookingRepository(self.db)
        self.violations = SqliteViolationRepository(self.db)
        self.fines = SqliteFineRepository(self.db)

        self.admin = Admin(user_id="A001", name="Admin", email="admin@cu.edu.eg")
        self.student = Student(user_id="S001", name="Jomana", email="jomana@cu.edu.eg", major="CS")
        self.users.save(self.admin)
        self.users.save(self.student)

        from scppms.models import Vehicle
        self.vehicle = self.vehicles.save(
            Vehicle(
                owner_id="S001",
                plate="ABC-123",
                model="Corolla",
                color="White",
                licence_file="lic.pdf",
                status="Verified",
            )
        )

        self.auth = FakeAuth(self.admin)
        self.permit_service = PermitService(self.permits, self.users, self.vehicles, self.auth)
        self.parking_service = ParkingService(self.spaces, self.bookings, self.vehicles, self.permit_service, self.auth)
        self.guest_service = GuestService(self.guests, self.spaces, self.bookings, self.auth)
        self.violation_service = ViolationService(self.violations, self.fines, self.users, self.vehicles, self.auth)

    def tearDown(self):
        self.db.close()

    def test_parking_space_lifecycle_with_valid_permit(self):
        self.auth.user = self.admin
        self.parking_service.add_space("A-01", "North")
        self.assertTrue(self.parking_service.check_availability("A-01"))

        # Request & approve permit
        self.auth.user = self.student
        today = date.today()
        p = self.permit_service.request_permit(
            self.vehicle.vehicle_id,
            today.isoformat(),
            (today + timedelta(days=30)).isoformat(),
        )
        self.auth.user = self.admin
        self.permit_service.approve_permit(p.permit_id)

        # Assign space to vehicle
        self.auth.user = self.student
        booking = self.parking_service.assign_space_to_vehicle("A-01", self.vehicle.vehicle_id)
        self.assertEqual(booking.status, BookingStatus.ACTIVE)
        self.assertFalse(self.parking_service.check_availability("A-01"))

        # Release space (only admin/security may release - fixed at integration)
        with self.assertRaises(AppError):
            self.parking_service.release_space("A-01")
        self.auth.user = self.admin
        released = self.parking_service.release_space("A-01")
        self.assertEqual(released.status, SpaceStatus.AVAILABLE)
        self.assertEqual(self.bookings.get(booking.booking_id).status, BookingStatus.COMPLETED)

    def test_guest_normal_use_case_flow(self):
        self.auth.user = self.admin
        self.parking_service.add_space("G-01", "Visitor")

        guest = self.guest_service.register_guest_request(
            name="Visitor Ali",
            email="ali@example.com",
            phone="01000000000",
            vehicle_plate="XYZ-999",
            vehicle_model="Civic",
            visit_date=date.today().isoformat(),
            purpose="Seminar",
        )
        self.assertEqual(guest.status, GuestRequestStatus.PENDING)

        self.guest_service.approve_guest_request(guest.guest_id)
        booking = self.guest_service.assign_space_to_guest(guest.guest_id, "G-01")
        self.assertEqual(booking.status, BookingStatus.ACTIVE)
        self.assertEqual(self.guests.get(guest.guest_id).status, GuestRequestStatus.CHECKED_IN)
        self.assertEqual(self.spaces.get("G-01").status, SpaceStatus.OCCUPIED)

        self.guest_service.check_out_guest(guest.guest_id)
        self.assertEqual(self.guests.get(guest.guest_id).status, GuestRequestStatus.CHECKED_OUT)
        self.assertEqual(self.spaces.get("G-01").status, SpaceStatus.AVAILABLE)

    def test_violation_appeal_and_fine_waiver(self):
        self.auth.user = self.admin
        v, f = self.violation_service.record_violation("S001", "ABC-123", "Parked in reserved zone", 250.0)
        self.assertEqual(v.status, ViolationStatus.RECORDED)
        self.assertEqual(f.status, FineStatus.UNPAID)

        self.auth.user = self.student
        self.violation_service.appeal_violation(v.violation_id, "Had temporary authorization")
        self.assertEqual(self.violations.get(v.violation_id).status, ViolationStatus.APPEALED)

        self.auth.user = self.admin
        self.violation_service.review_appeal(v.violation_id, approve=True)
        self.assertEqual(self.violations.get(v.violation_id).status, ViolationStatus.APPEAL_APPROVED)
        self.assertEqual(self.fines.get(f.fine_id).status, FineStatus.WAIVED)

    def test_violation_fine_payment(self):
        self.auth.user = self.admin
        v, f = self.violation_service.record_violation("S001", "ABC-123", "No permit displayed", 150.0)

        self.auth.user = self.student
        paid = self.violation_service.pay_fine(f.fine_id)
        self.assertEqual(paid.status, FineStatus.PAID)
        self.assertEqual(self.violations.get(v.violation_id).status, ViolationStatus.RESOLVED)


if __name__ == "__main__":
    unittest.main()
