import tempfile, unittest
from pathlib import Path

from scppms.repositories import SqliteUserRepository, SqliteVehicleRepository, connect
from scppms.security import DocumentStore, FakeDirectory
from scppms.services import AppError, AuthService, VehicleService


class Member1Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = connect(":memory:")
        self.addCleanup(db.close)
        self.codes = []
        self.directory = FakeDirectory({"20250001": "student", "90001": "staff"})
        self.auth = AuthService(SqliteUserRepository(db), self.directory, lambda e, c: self.codes.append(c))
        self.cars = VehicleService(SqliteVehicleRepository(db), DocumentStore(Path(tmp.name) / "docs"), self.auth)
        self.photo = Path(tmp.name) / "licence.png"
        self.photo.write_bytes(b"\x89PNG test")
        self.auth.register("20250001", "Ali", "ali@uni.edu", "Secret123")
        self.auth.register("90001", "Mona", "mona@uni.edu", "Secret123")

    def add(self, plate="ABC 1234"):
        return self.cars.register(plate, "Toyota Corolla", "White", str(self.photo))

    def test_at01_valid_login(self):
        self.assertEqual(self.auth.login("20250001", "Secret123").role, "student")

    def test_at02_invalid_login(self):
        with self.assertRaises(AppError):
            self.auth.login("20250001", "wrong")
        self.assertIsNone(self.auth.current_user)

    def test_at03_register_vehicle(self):
        self.auth.login("20250001", "Secret123")
        self.assertEqual(self.add().status, "Pending Verification")
        self.assertEqual(len(self.cars.list_mine()), 1)

    def test_at04_missing_plate(self):
        self.auth.login("90001", "Secret123")
        with self.assertRaises(AppError):
            self.add("")
        self.assertEqual(self.cars.list_mine(), [])

    def test_duplicate_plate_and_ownership(self):
        self.auth.login("20250001", "Secret123")
        car = self.add()
        self.auth.login("90001", "Secret123")
        with self.assertRaises(AppError):
            self.add("abc-1234")
        with self.assertRaises(AppError):
            self.cars.remove(car.vehicle_id)

    def test_update_and_remove(self):
        self.auth.login("20250001", "Secret123")
        car = self.add()
        self.cars.update(car.vehicle_id, "ABC 1234", "Kia", "Red")
        self.assertEqual(self.cars.list_mine()[0].model, "Kia")
        self.cars.remove(car.vehicle_id)
        self.assertEqual(self.cars.list_mine(), [])

    def test_lock_after_five_failures(self):
        for _ in range(5):
            with self.assertRaises(AppError):
                self.auth.login("20250001", "wrong")
        with self.assertRaisesRegex(AppError, "locked"):
            self.auth.login("20250001", "Secret123")

    def test_inactive_user_denied(self):
        del self.directory.records["20250001"]
        with self.assertRaisesRegex(AppError, "Inactive"):
            self.auth.login("20250001", "Secret123")

    def test_admin_needs_2fa(self):
        self.auth.create_privileged("admin", "admin", "A", "a@uni.edu", "Admin@12345")
        self.assertIsNone(self.auth.login("admin", "Admin@12345"))
        self.assertIsNone(self.auth.current_user)
        self.assertEqual(self.auth.verify_code(self.codes[-1]).role, "admin")


if __name__ == "__main__":
    unittest.main()
