"""Model layer: domain entities (FR1, FR2)."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class User(ABC):
    user_id: str
    name: str
    email: str
    phone: str = ""
    password_hash: str = ""
    failed_attempts: int = 0

    MAX_FAILED = 5                # UC-01 A1
    requires_2fa = False          # UC-01 step 4
    can_own_vehicle = False       # FR2

    @property
    @abstractmethod
    def role(self) -> str: ...

    @property
    def is_locked(self) -> bool:
        return self.failed_attempts >= self.MAX_FAILED


@dataclass
class Student(User):
    major: str = ""
    can_own_vehicle = True
    PERMIT_FEE = 200.0       # EGP per permit (demo value)

    @property
    def role(self):
        return "student"

    def allowed_zones(self) -> tuple:
        """Zones a student may park in (class-diagram method, instructor note 2)."""
        return ("Student", "Guest")

    def permit_fee(self) -> float:
        return self.PERMIT_FEE

    def can_receive_designated_space(self) -> bool:
        return False


@dataclass
class Staff(User):
    department: str = ""
    can_own_vehicle = True
    PERMIT_FEE = 400.0

    @property
    def role(self):
        return "staff"

    def allowed_zones(self) -> tuple:
        """Staff may use staff zones and student zones."""
        return ("Staff", "Student", "Guest")

    def permit_fee(self) -> float:
        return self.PERMIT_FEE

    def can_receive_designated_space(self) -> bool:
        """FR9: only staff can be given a designated space."""
        return True


@dataclass
class Admin(User):
    requires_2fa = True

    @property
    def role(self):
        return "admin"


@dataclass
class SecurityOfficer(User):
    requires_2fa = True

    @property
    def role(self):
        return "security"


ROLES = {"student": Student, "staff": Staff, "admin": Admin, "security": SecurityOfficer}


@dataclass
class Vehicle:
    owner_id: str
    plate: str
    model: str
    color: str
    licence_file: str
    status: str = "Pending Verification"   # UC-02
    active: bool = True
    vehicle_id: int | None = None


# ---------------------------------------------------------------------------
# Member 2: Parking Permit domain model
# ---------------------------------------------------------------------------
from datetime import date, datetime
from enum import Enum


class PermitStatus(str, Enum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    EXPIRED = "Expired"


@dataclass
class Permit:
    """A parking permit linked to exactly one user and one registered vehicle."""

    permit_id: str
    user_id: str
    vehicle_id: int
    start_date: str
    end_date: str
    status: PermitStatus = PermitStatus.PENDING
    reviewed_by: str = ""
    created_at: str = ""

    def __post_init__(self):
        # Accept strings when loading from SQLite, but always store an Enum.
        if not isinstance(self.status, PermitStatus):
            self.status = PermitStatus(self.status)
        self._validate_dates()

    def _validate_dates(self):
        try:
            start = date.fromisoformat(self.start_date)
            end = date.fromisoformat(self.end_date)
        except (TypeError, ValueError) as error:
            raise ValueError("Permit dates must use YYYY-MM-DD format.") from error
        if end < start:
            raise ValueError("Permit end date cannot be before its start date.")

    def approve(self, admin_id: str):
        if self.status != PermitStatus.PENDING:
            raise ValueError("Only pending permits can be approved.")
        self.status = PermitStatus.APPROVED
        self.reviewed_by = admin_id

    def reject(self, admin_id: str):
        if self.status != PermitStatus.PENDING:
            raise ValueError("Only pending permits can be rejected.")
        self.status = PermitStatus.REJECTED
        self.reviewed_by = admin_id

    def is_valid(self, on_date: date | None = None) -> bool:
        on_date = on_date or date.today()
        if self.status != PermitStatus.APPROVED:
            return False
        return date.fromisoformat(self.start_date) <= on_date <= date.fromisoformat(self.end_date)

    def expire(self, on_date: date | None = None) -> bool:
        on_date = on_date or date.today()
        if self.status == PermitStatus.APPROVED and date.fromisoformat(self.end_date) < on_date:
            self.status = PermitStatus.EXPIRED
            return True
        return False

    def renew(self, new_end_date: str, on_date: date | None = None):
        on_date = on_date or date.today()
        if self.status not in (PermitStatus.APPROVED, PermitStatus.EXPIRED):
            raise ValueError("Only approved or expired permits can be renewed.")
        try:
            new_end = date.fromisoformat(new_end_date)
        except (TypeError, ValueError) as error:
            raise ValueError("New end date must use YYYY-MM-DD format.") from error
        if new_end <= on_date:
            raise ValueError("Renewal end date must be in the future.")
        current_end = date.fromisoformat(self.end_date)
        new_start = max(current_end + __import__("datetime").timedelta(days=1), on_date)
        if new_end < new_start:
            raise ValueError("New end date must be after the renewal start date.")
        self.start_date = new_start.isoformat()
        self.end_date = new_end.isoformat()
        self.status = PermitStatus.APPROVED
        self.reviewed_by = ""


# ---------------------------------------------------------------------------
# Member 3: Parking Space, Guest, Booking, Violation & Fine domain models
# ---------------------------------------------------------------------------
class SpaceStatus(str, Enum):
    AVAILABLE = "Available"
    OCCUPIED = "Occupied"
    UNAVAILABLE = "Unavailable"


class GuestRequestStatus(str, Enum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    CHECKED_IN = "Checked In"
    CHECKED_OUT = "Checked Out"
    CANCELED = "Canceled"


class BookingStatus(str, Enum):
    ACTIVE = "Active"
    COMPLETED = "Completed"
    CANCELED = "Canceled"


class ViolationStatus(str, Enum):
    RECORDED = "Recorded"
    APPEALED = "Appealed"
    APPEAL_APPROVED = "Appeal Approved"
    APPEAL_REJECTED = "Appeal Rejected"
    RESOLVED = "Resolved"


class FineStatus(str, Enum):
    UNPAID = "Unpaid"
    PAID = "Paid"
    WAIVED = "Waived"


@dataclass
class ParkingSpace:
    """Represents a physical parking space on campus."""

    space_id: str
    zone: str = "General"
    status: SpaceStatus = SpaceStatus.AVAILABLE
    current_vehicle_plate: str = ""

    def __post_init__(self):
        if not isinstance(self.status, SpaceStatus):
            self.status = SpaceStatus(self.status)

    def is_available(self) -> bool:
        return self.status == SpaceStatus.AVAILABLE

    def occupy(self, plate: str = "") -> bool:
        if self.status != SpaceStatus.AVAILABLE:
            return False
        self.status = SpaceStatus.OCCUPIED
        self.current_vehicle_plate = plate
        return True

    def release(self) -> bool:
        if self.status != SpaceStatus.OCCUPIED:
            return False
        self.status = SpaceStatus.AVAILABLE
        self.current_vehicle_plate = ""
        return True

    def set_status(self, new_status: SpaceStatus):
        if not isinstance(new_status, SpaceStatus):
            new_status = SpaceStatus(new_status)
        self.status = new_status
        if new_status != SpaceStatus.OCCUPIED:
            self.current_vehicle_plate = ""


@dataclass
class Guest:
    """Represents a campus guest and their visitor parking request (normal use case)."""

    guest_id: str
    name: str
    email: str
    phone: str
    vehicle_plate: str
    vehicle_model: str = ""
    visit_date: str = ""
    purpose: str = ""
    status: GuestRequestStatus = GuestRequestStatus.PENDING
    assigned_space_id: str = ""
    reviewed_by: str = ""

    def __post_init__(self):
        if not isinstance(self.status, GuestRequestStatus):
            self.status = GuestRequestStatus(self.status)

    def request_guest_pass(self):
        self.status = GuestRequestStatus.PENDING

    def approve(self, admin_id: str):
        if self.status != GuestRequestStatus.PENDING:
            raise ValueError("Only pending guest requests can be approved.")
        self.status = GuestRequestStatus.APPROVED
        self.reviewed_by = admin_id

    def reject(self, admin_id: str):
        if self.status != GuestRequestStatus.PENDING:
            raise ValueError("Only pending guest requests can be rejected.")
        self.status = GuestRequestStatus.REJECTED
        self.reviewed_by = admin_id

    def check_in(self, space_id: str):
        if self.status != GuestRequestStatus.APPROVED:
            raise ValueError("Only approved guest requests can check in.")
        self.assigned_space_id = space_id
        self.status = GuestRequestStatus.CHECKED_IN

    def check_out(self):
        if self.status != GuestRequestStatus.CHECKED_IN:
            raise ValueError("Guest must be checked in before checking out.")
        self.status = GuestRequestStatus.CHECKED_OUT

    def cancel(self):
        if self.status not in (GuestRequestStatus.PENDING, GuestRequestStatus.APPROVED):
            raise ValueError("Only pending or approved guest requests can be canceled.")
        self.status = GuestRequestStatus.CANCELED


@dataclass
class Booking:
    """Links a vehicle (registered user or guest) to a parking space."""

    booking_id: str
    space_id: str
    vehicle_plate: str
    user_id: str = ""
    guest_id: str = ""
    start_time: str = ""
    end_time: str = ""
    status: BookingStatus = BookingStatus.ACTIVE

    def __post_init__(self):
        if not isinstance(self.status, BookingStatus):
            self.status = BookingStatus(self.status)

    def complete(self, end_time: str):
        if self.status != BookingStatus.ACTIVE:
            raise ValueError("Only active bookings can be completed.")
        self.end_time = end_time
        self.status = BookingStatus.COMPLETED

    def cancel(self):
        if self.status != BookingStatus.ACTIVE:
            raise ValueError("Only active bookings can be canceled.")
        self.status = BookingStatus.CANCELED


@dataclass
class Violation:
    """Represents a parking violation recorded against a user/vehicle."""

    violation_id: str
    user_id: str
    vehicle_plate: str
    description: str
    recorded_by: str
    recorded_date: str
    status: ViolationStatus = ViolationStatus.RECORDED
    appeal_reason: str = ""
    reviewed_by: str = ""

    def __post_init__(self):
        if not isinstance(self.status, ViolationStatus):
            self.status = ViolationStatus(self.status)

    def appeal(self, reason: str):
        if self.status != ViolationStatus.RECORDED:
            raise ValueError("Only newly recorded violations can be appealed.")
        if not reason.strip():
            raise ValueError("Appeal reason cannot be empty.")
        self.appeal_reason = reason.strip()
        self.status = ViolationStatus.APPEALED

    def approve_appeal(self, admin_id: str):
        if self.status != ViolationStatus.APPEALED:
            raise ValueError("Only appealed violations can be approved.")
        self.status = ViolationStatus.APPEAL_APPROVED
        self.reviewed_by = admin_id

    def reject_appeal(self, admin_id: str):
        if self.status != ViolationStatus.APPEALED:
            raise ValueError("Only appealed violations can be rejected.")
        self.status = ViolationStatus.APPEAL_REJECTED
        self.reviewed_by = admin_id

    def resolve(self):
        self.status = ViolationStatus.RESOLVED


@dataclass
class Fine:
    """Represents a monetary fine attached to a parking violation."""

    fine_id: str
    violation_id: str
    user_id: str
    amount: float
    status: FineStatus = FineStatus.UNPAID
    issued_date: str = ""
    paid_date: str = ""

    def __post_init__(self):
        if not isinstance(self.status, FineStatus):
            self.status = FineStatus(self.status)
        if self.amount < 0:
            raise ValueError("Fine amount cannot be negative.")

    def pay(self, paid_date: str):
        if self.status != FineStatus.UNPAID:
            raise ValueError("Only unpaid fines can be paid.")
        self.status = FineStatus.PAID
        self.paid_date = paid_date

    def waive(self):
        if self.status == FineStatus.PAID:
            raise ValueError("Paid fines cannot be waived.")
        self.status = FineStatus.WAIVED


# ---------------------------------------------------------------------------
# Phase 3 additions: classes from the Phase 2 class diagram that were missing
# (Reservation, GuestPass/Host rules, Notification).
# ---------------------------------------------------------------------------
@dataclass
class Reservation:
    """FR8: a space reserved for a vehicle for a date/time window (no overlaps, NFR5)."""

    reservation_id: str
    space_id: str
    user_id: str
    vehicle_plate: str
    start_time: str          # ISO "YYYY-MM-DDTHH:MM"
    end_time: str
    status: str = "Active"   # Active / Canceled

    def __post_init__(self):
        if datetime.fromisoformat(self.end_time) <= datetime.fromisoformat(self.start_time):
            raise ValueError("End time must be after start time.")

    def overlaps(self, start: str, end: str) -> bool:
        """True when the window [start, end) intersects this reservation."""
        return (self.status == "Active"
                and datetime.fromisoformat(start) < datetime.fromisoformat(self.end_time)
                and datetime.fromisoformat(end) > datetime.fromisoformat(self.start_time))

    def cancel(self):
        if self.status != "Active":
            raise ValueError("Only active reservations can be canceled.")
        self.status = "Canceled"


@dataclass
class GuestPass:
    """FR10/FR11: a pass a Host (student/staff) issues for a visitor.

    Business rules: 1-3 days per pass, at most 3 active passes per host,
    extend/cancel are normal host operations (instructor note 1: not an <<extend>> use case).
    """

    pass_id: str
    host_id: str
    visitor_name: str
    visitor_plate: str
    start_date: str
    end_date: str
    qr_code: str = ""
    status: str = "Active"   # Active / Canceled / Expired

    MAX_DAYS = 3
    MAX_ACTIVE = 3

    def __post_init__(self):
        if self.duration_days() < 1:
            raise ValueError("End date cannot be before start date.")
        if self.duration_days() > self.MAX_DAYS:
            raise ValueError(f"A guest pass can last at most {self.MAX_DAYS} days.")

    def duration_days(self) -> int:
        return (date.fromisoformat(self.end_date) - date.fromisoformat(self.start_date)).days + 1

    def is_active(self, on_date: date | None = None) -> bool:
        on_date = on_date or date.today()
        return self.status == "Active" and date.fromisoformat(self.end_date) >= on_date

    def valid_today(self, on_date: date | None = None) -> bool:
        on_date = on_date or date.today()
        return self.is_active(on_date) and date.fromisoformat(self.start_date) <= on_date

    def extend(self, new_end_date: str):
        if not self.is_active():
            raise ValueError("Only active passes can be extended.")
        new_end = date.fromisoformat(new_end_date)
        if new_end <= date.fromisoformat(self.end_date):
            raise ValueError("New end date must be after the current end date.")
        if (new_end - date.fromisoformat(self.start_date)).days + 1 > self.MAX_DAYS:
            raise ValueError(f"A guest pass can last at most {self.MAX_DAYS} days in total.")
        self.end_date = new_end_date

    def cancel(self):
        if self.status != "Active":
            raise ValueError("Only active passes can be canceled.")
        self.status = "Canceled"


@dataclass
class Notification:
    """FR15: a message stored for a user."""

    notification_id: str
    user_id: str
    message: str
    created_at: str
    read: bool = False
