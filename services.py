"""Business rules."""
import re, secrets

from .models import ROLES, Vehicle
from .security import hash_password, verify_password


class AppError(Exception):
    pass


def required(**fields):
    missing = [k for k, v in fields.items() if not str(v).strip()]
    if missing:
        raise AppError("Missing required field(s): " + ", ".join(missing))


def check_contact(email, phone):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise AppError("Invalid email.")
    if phone and not re.fullmatch(r"\+?\d{8,15}", phone):
        raise AppError("Invalid phone number.")


def check_password(password):
    if len(password) < 8:
        raise AppError("Password must be at least 8 characters.")


class AuthService:
    def __init__(self, users, directory, send_code):
        self.users, self.directory, self.send_code = users, directory, send_code
        self.current_user = None
        self._pending = None

    def register(self, user_id, name, email, password, phone=""):
        required(user_id=user_id, name=name, email=email, password=password)
        check_contact(email, phone)
        check_password(password)
        if self.users.get(user_id):
            raise AppError("This university ID is already registered.")
        role = self.directory.active_role(user_id)   # role comes from SIS/HR, never from the user
        if role not in ("student", "staff"):
            raise AppError("No active student/staff record. Contact Admissions/HR.")
        user = ROLES[role](user_id, name, email, phone, hash_password(password))
        self.users.save(user)
        return user

    def create_privileged(self, role, user_id, name, email, password):
        """Setup only; not exposed in the public menu."""
        check_password(password)
        self.users.save(ROLES[role](user_id, name, email, password_hash=hash_password(password)))

    def login(self, user_id, password):
        """Returns the user, or None when a 2FA code is still needed."""
        self.logout()
        user = self.users.get(user_id)
        if user and user.is_locked:
            raise AppError("Account locked. Contact an administrator.")
        if not user or not verify_password(password, user.password_hash):
            if user:
                user.failed_attempts += 1
                self.users.save(user)
            raise AppError("Invalid credentials.")
        if user.can_own_vehicle and self.directory.active_role(user_id) != user.role:
            raise AppError("Inactive status. Contact Admissions/HR.")
        user.failed_attempts = 0
        self.users.save(user)
        if user.requires_2fa:
            code = f"{secrets.randbelow(10**6):06d}"
            self._pending = (user, code)
            self.send_code(user.email, code)
            return None
        self.current_user = user
        return user

    def verify_code(self, code):
        pending, self._pending = self._pending, None   # single attempt
        if not pending or not secrets.compare_digest(pending[1].encode(), code.encode()):
            raise AppError("Wrong code. Log in again.")
        self.current_user = pending[0]
        return self.current_user

    def logout(self):
        self.current_user = self._pending = None

    def require_user(self):
        if not self.current_user:
            raise AppError("Please log in first.")
        return self.current_user

    def update_profile(self, name, email, phone):
        user = self.require_user()
        required(name=name, email=email)
        check_contact(email, phone)
        user.name, user.email, user.phone = name, email, phone
        self.users.save(user)

    def change_password(self, old, new):
        user = self.require_user()
        if not verify_password(old, user.password_hash):
            raise AppError("Current password is wrong.")
        check_password(new)
        user.password_hash = hash_password(new)
        self.users.save(user)

    def unlock(self, user_id):
        if self.require_user().role != "admin":
            raise AppError("Administrators only.")
        user = self.users.get(user_id)
        if not user:
            raise AppError("User not found.")
        user.failed_attempts = 0
        self.users.save(user)


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize_plate(plate):
    value = re.sub(r"[\s\-]", "", plate).translate(DIGITS).upper()
    if not re.fullmatch(r"(?:[A-Z]{1,4}|[ء-ي]{1,4})[0-9]{1,4}", value):
        raise AppError("Invalid plate format (letters then numbers, e.g. ABC 1234).")
    return value


class VehicleService:
    def __init__(self, vehicles, documents, auth):
        self.vehicles, self.documents, self.auth = vehicles, documents, auth

    def _owner(self):
        user = self.auth.require_user()
        if not user.can_own_vehicle:
            raise AppError("Only students and staff can manage vehicles.")
        return user

    def _owned(self, vehicle_id):
        owner = self._owner()
        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active or vehicle.owner_id != owner.user_id:
            raise AppError("Vehicle not found.")
        return vehicle

    def _free_plate(self, plate, vehicle_id=None):
        value = normalize_plate(plate)
        other = self.vehicles.by_plate(value)
        if other and other.vehicle_id != vehicle_id:
            raise AppError("This plate is already registered.")
        return value

    def _store(self, path):
        try:
            return self.documents.save(path)
        except ValueError as error:
            raise AppError(str(error)) from error

    def register(self, plate, model, color, licence_path):
        owner = self._owner()
        required(plate=plate, model=model, color=color, licence_photo=licence_path)
        plate = self._free_plate(plate)
        return self.vehicles.save(Vehicle(owner.user_id, plate, model, color, self._store(licence_path)))

    def list_mine(self):
        return self.vehicles.by_owner(self._owner().user_id)

    def update(self, vehicle_id, plate, model, color, licence_path=""):
        vehicle = self._owned(vehicle_id)
        required(plate=plate, model=model, color=color)
        plate = self._free_plate(plate, vehicle_id)
        if plate != vehicle.plate and not licence_path:
            raise AppError("Changing the plate requires a new licence photo.")
        if licence_path:
            vehicle.licence_file = self._store(licence_path)
            vehicle.status = "Pending Verification"
        vehicle.plate, vehicle.model, vehicle.color = plate, model, color
        return self.vehicles.save(vehicle)

    def remove(self, vehicle_id):
        vehicle = self._owned(vehicle_id)
        vehicle.active = False      # soft delete keeps violation/permit history
        self.vehicles.save(vehicle)
