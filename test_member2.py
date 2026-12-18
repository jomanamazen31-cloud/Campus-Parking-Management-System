import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from scppms.models import PermitStatus
from scppms.repositories import (
    SqliteUserRepository, SqliteVehicleRepository, SqlitePermitRepository, connect
)
from scppms.security import DocumentStore, FakeDirectory
from scppms.services import AppError, AuthService, VehicleService
from scppms.permit_service import PermitService


class Member2PermitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.codes = []
        self.directory = FakeDirectory({"20250001": "student", "90001": "staff"})
        self.users = SqliteUserRepository(self.db)
        self.vehicle_repo = SqliteVehicleRepository(self.db)
        self.permit_repo = SqlitePermitRepository(self.db)
        self.auth = AuthService(self.users, self.directory, lambda email, code: self.codes.append(code))
        self.cars = VehicleService(
            self.vehicle_repo, DocumentStore(Path(temp.name) / "docs"), self.auth
        )
        self.photo = Path(temp.name) / "licence.png"
        self.photo.write_bytes(b"\x89PNG\r\n\x1a\n" + b"test-image-data")
        self.auth.register("20250001", "Ali", "ali@uni.edu", "Secret123")
        self.auth.register("90001", "Mona", "mona@uni.edu", "Secret123")
        self.auth.create_privileged("admin", "admin", "Admin", "admin@uni.edu", "Admin@12345")
        self.auth.login("20250001", "Secret123")
        self.vehicle = self.cars.register("ABC 1234", "Toyota", "White", str(self.photo))
        self.vehicle.status = "Verified"
        self.vehicle_repo.save(self.vehicle)
        self.service = PermitService(self.permit_repo, self.users, self.vehicle_repo, self.auth)

    def dates(self):
        today = date.today()
        return today.isoformat(), (today + timedelta(days=30)).isoformat()

    def test_request_creates_pending_permit(self):
        start, end = self.dates()
        permit = self.service.request_permit(self.vehicle.vehicle_id, start, end)
        self.assertEqual(permit.status, PermitStatus.PENDING)
        self.assertEqual(permit.user_id, "20250001")

    def test_unverified_vehicle_cannot_request_permit(self):
        self.vehicle.status = "Pending Verification"
        self.vehicle_repo.save(self.vehicle)
        start, end = self.dates()
        with self.assertRaisesRegex(AppError, "verified"):
            self.service.request_permit(self.vehicle.vehicle_id, start, end)

    def test_non_admin_cannot_approve(self):
        start, end = self.dates()
        permit = self.service.request_permit(self.vehicle.vehicle_id, start, end)
        with self.assertRaisesRegex(AppError, "Administrators"):
            self.service.approve_permit(permit.permit_id)

    def test_admin_can_approve_and_validity_is_checked(self):
        start, end = self.dates()
        permit = self.service.request_permit(self.vehicle.vehicle_id, start, end)
        self.auth.login("admin", "Admin@12345")
        self.auth.verify_code(self.codes[-1])
        approved = self.service.approve_permit(permit.permit_id)
        self.assertEqual(approved.status, PermitStatus.APPROVED)
        self.assertTrue(self.service.check_permit_validity(permit.permit_id))

    def test_rejected_permit_is_not_valid(self):
        start, end = self.dates()
        permit = self.service.request_permit(self.vehicle.vehicle_id, start, end)
        self.auth.login("admin", "Admin@12345")
        self.auth.verify_code(self.codes[-1])
        self.service.reject_permit(permit.permit_id)
        self.assertFalse(self.service.check_permit_validity(permit.permit_id))

    def test_owner_cannot_request_duplicate_pending_permit(self):
        start, end = self.dates()
        self.service.request_permit(self.vehicle.vehicle_id, start, end)
        with self.assertRaisesRegex(AppError, "already has"):
            self.service.request_permit(self.vehicle.vehicle_id, start, end)

    def test_user_cannot_request_permit_for_another_users_vehicle(self):
        self.auth.login("90001", "Secret123")
        start, end = self.dates()
        with self.assertRaises(AppError):
            self.service.request_permit(self.vehicle.vehicle_id, start, end)


if __name__ == "__main__":
    unittest.main()
