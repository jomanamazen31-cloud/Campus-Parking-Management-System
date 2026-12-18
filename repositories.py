"""Persistence. Services depend on the abstract interfaces only (DIP)."""
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import asdict

from .models import (
    ROLES, User, Vehicle, Permit, PermitStatus,
    ParkingSpace, SpaceStatus, Guest, GuestRequestStatus,
    Booking, BookingStatus, Violation, ViolationStatus,
    Fine, FineStatus,
)


class UserRepository(ABC):
    @abstractmethod
    def get(self, user_id: str) -> User | None: ...
    @abstractmethod
    def save(self, user: User) -> None: ...


class VehicleRepository(ABC):
    @abstractmethod
    def save(self, vehicle: Vehicle) -> Vehicle: ...
    @abstractmethod
    def get(self, vehicle_id: int) -> Vehicle | None: ...
    @abstractmethod
    def by_owner(self, owner_id: str) -> list[Vehicle]: ...
    @abstractmethod
    def by_plate(self, plate: str) -> Vehicle | None: ...


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(user_id TEXT PRIMARY KEY, role TEXT, name TEXT,
      email TEXT, phone TEXT, password_hash TEXT, failed_attempts INT, major TEXT, department TEXT);
    CREATE TABLE IF NOT EXISTS vehicles(vehicle_id INTEGER PRIMARY KEY, owner_id TEXT, plate TEXT,
      model TEXT, color TEXT, licence_file TEXT, status TEXT, active INT);
    CREATE UNIQUE INDEX IF NOT EXISTS one_active_plate ON vehicles(plate) WHERE active=1;
    CREATE TABLE IF NOT EXISTS permits(
      permit_id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL,
      vehicle_id INTEGER NOT NULL,
      start_date TEXT NOT NULL,
      end_date TEXT NOT NULL,
      status TEXT NOT NULL,
      reviewed_by TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT '',
      FOREIGN KEY(user_id) REFERENCES users(user_id),
      FOREIGN KEY(vehicle_id) REFERENCES vehicles(vehicle_id)
    );
    CREATE INDEX IF NOT EXISTS permits_by_user ON permits(user_id);
    CREATE INDEX IF NOT EXISTS permits_by_status ON permits(status);
    CREATE TABLE IF NOT EXISTS parking_spaces(
      space_id TEXT PRIMARY KEY,
      zone TEXT NOT NULL DEFAULT 'General',
      status TEXT NOT NULL DEFAULT 'Available',
      current_vehicle_plate TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS guests(
      guest_id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      email TEXT NOT NULL,
      phone TEXT NOT NULL,
      vehicle_plate TEXT NOT NULL,
      vehicle_model TEXT NOT NULL DEFAULT '',
      visit_date TEXT NOT NULL DEFAULT '',
      purpose TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'Pending',
      assigned_space_id TEXT NOT NULL DEFAULT '',
      reviewed_by TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS bookings(
      booking_id TEXT PRIMARY KEY,
      space_id TEXT NOT NULL,
      vehicle_plate TEXT NOT NULL,
      user_id TEXT NOT NULL DEFAULT '',
      guest_id TEXT NOT NULL DEFAULT '',
      start_time TEXT NOT NULL DEFAULT '',
      end_time TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'Active',
      FOREIGN KEY(space_id) REFERENCES parking_spaces(space_id)
    );
    CREATE TABLE IF NOT EXISTS violations(
      violation_id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL,
      vehicle_plate TEXT NOT NULL,
      description TEXT NOT NULL,
      recorded_by TEXT NOT NULL,
      recorded_date TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Recorded',
      appeal_reason TEXT NOT NULL DEFAULT '',
      reviewed_by TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS fines(
      fine_id TEXT PRIMARY KEY,
      violation_id TEXT NOT NULL,
      user_id TEXT NOT NULL,
      amount REAL NOT NULL,
      status TEXT NOT NULL DEFAULT 'Unpaid',
      issued_date TEXT NOT NULL DEFAULT '',
      paid_date TEXT NOT NULL DEFAULT '',
      FOREIGN KEY(violation_id) REFERENCES violations(violation_id)
    );
    CREATE TABLE IF NOT EXISTS reservations(
      reservation_id TEXT PRIMARY KEY, space_id TEXT NOT NULL, user_id TEXT NOT NULL,
      vehicle_plate TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'Active',
      FOREIGN KEY(space_id) REFERENCES parking_spaces(space_id)
    );
    CREATE TABLE IF NOT EXISTS guest_passes(
      pass_id TEXT PRIMARY KEY, host_id TEXT NOT NULL, visitor_name TEXT NOT NULL,
      visitor_plate TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
      qr_code TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Active',
      FOREIGN KEY(host_id) REFERENCES users(user_id)
    );
    CREATE TABLE IF NOT EXISTS notifications(
      notification_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, message TEXT NOT NULL,
      created_at TEXT NOT NULL, read INT NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS gate_log(
      log_id INTEGER PRIMARY KEY, at TEXT NOT NULL, plate TEXT NOT NULL, confidence REAL,
      method TEXT NOT NULL, allowed INT NOT NULL, message TEXT NOT NULL
    );
    """)
    return db


class SqliteUserRepository(UserRepository):
    def __init__(self, db):
        self.db = db

    def get(self, user_id):
        row = self.db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        cls = ROLES[data.pop("role")]
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def save(self, user):
        data = {**asdict(user), "role": user.role}
        cols = ",".join(data)
        marks = ",".join("?" * len(data))
        with self.db:
            self.db.execute(f"INSERT OR REPLACE INTO users({cols}) VALUES({marks})", list(data.values()))


class SqliteVehicleRepository(VehicleRepository):
    def __init__(self, db):
        self.db = db

    def save(self, vehicle):
        data = asdict(vehicle)
        cols = ",".join(data)
        marks = ",".join("?" * len(data))
        with self.db:
            cur = self.db.execute(f"INSERT OR REPLACE INTO vehicles({cols}) VALUES({marks})", list(data.values()))
        vehicle.vehicle_id = vehicle.vehicle_id or cur.lastrowid
        return vehicle

    def _find(self, where, value):
        rows = self.db.execute(f"SELECT * FROM vehicles WHERE {where}", (value,)).fetchall()
        return [Vehicle(**{**dict(r), "active": bool(r["active"])}) for r in rows]

    def get(self, vehicle_id):
        return next(iter(self._find("vehicle_id=?", vehicle_id)), None)

    def by_owner(self, owner_id):
        return self._find("active=1 AND owner_id=?", owner_id)

    def by_plate(self, plate):
        return next(iter(self._find("active=1 AND plate=?", plate)), None)


# ---------------------------------------------------------------------------
# Member 2: Permit persistence (Repository pattern / Dependency Inversion)
# ---------------------------------------------------------------------------
class PermitRepository(ABC):
    @abstractmethod
    def save(self, permit: Permit) -> Permit: ...

    @abstractmethod
    def get(self, permit_id: str) -> Permit | None: ...

    @abstractmethod
    def all(self) -> list[Permit]: ...

    @abstractmethod
    def by_user(self, user_id: str) -> list[Permit]: ...

    @abstractmethod
    def by_status(self, status: PermitStatus) -> list[Permit]: ...


class SqlitePermitRepository(PermitRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        data = dict(row)
        data["status"] = PermitStatus(data["status"])
        return Permit(**data)

    def save(self, permit: Permit) -> Permit:
        with self.db:
            self.db.execute(
                """INSERT INTO permits
                   (permit_id,user_id,vehicle_id,start_date,end_date,status,reviewed_by,created_at)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(permit_id) DO UPDATE SET
                   user_id=excluded.user_id, vehicle_id=excluded.vehicle_id,
                   start_date=excluded.start_date, end_date=excluded.end_date,
                   status=excluded.status, reviewed_by=excluded.reviewed_by,
                   created_at=excluded.created_at""",
                (permit.permit_id, permit.user_id, permit.vehicle_id,
                 permit.start_date, permit.end_date, permit.status.value,
                 permit.reviewed_by, permit.created_at),
            )
        return permit

    def get(self, permit_id: str) -> Permit | None:
        row = self.db.execute("SELECT * FROM permits WHERE permit_id=?", (permit_id,)).fetchone()
        return self._from_row(row)

    def all(self) -> list[Permit]:
        rows = self.db.execute("SELECT * FROM permits ORDER BY created_at, permit_id").fetchall()
        return [self._from_row(row) for row in rows]

    def by_user(self, user_id: str) -> list[Permit]:
        rows = self.db.execute(
            "SELECT * FROM permits WHERE user_id=? ORDER BY created_at, permit_id", (user_id,)
        ).fetchall()
        return [self._from_row(row) for row in rows]

    def by_status(self, status: PermitStatus) -> list[Permit]:
        rows = self.db.execute(
            "SELECT * FROM permits WHERE status=? ORDER BY created_at, permit_id",
            (PermitStatus(status).value,),
        ).fetchall()
        return [self._from_row(row) for row in rows]


# ---------------------------------------------------------------------------
# Member 3: Parking Space, Guest, Booking, Violation & Fine repositories
# ---------------------------------------------------------------------------
class ParkingSpaceRepository(ABC):
    @abstractmethod
    def save(self, space: ParkingSpace) -> ParkingSpace: ...
    @abstractmethod
    def get(self, space_id: str) -> ParkingSpace | None: ...
    @abstractmethod
    def all(self) -> list[ParkingSpace]: ...
    @abstractmethod
    def available(self) -> list[ParkingSpace]: ...


class SqliteParkingSpaceRepository(ParkingSpaceRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        d = dict(row)
        d["status"] = SpaceStatus(d["status"])
        return ParkingSpace(**d)

    def save(self, space: ParkingSpace) -> ParkingSpace:
        with self.db:
            self.db.execute(
                """INSERT INTO parking_spaces(space_id, zone, status, current_vehicle_plate)
                   VALUES(?,?,?,?)
                   ON CONFLICT(space_id) DO UPDATE SET
                   zone=excluded.zone, status=excluded.status,
                   current_vehicle_plate=excluded.current_vehicle_plate""",
                (space.space_id, space.zone, space.status.value, space.current_vehicle_plate),
            )
        return space

    def get(self, space_id: str) -> ParkingSpace | None:
        row = self.db.execute("SELECT * FROM parking_spaces WHERE space_id=?", (space_id,)).fetchone()
        return self._from_row(row)

    def all(self) -> list[ParkingSpace]:
        rows = self.db.execute("SELECT * FROM parking_spaces ORDER BY space_id").fetchall()
        return [self._from_row(r) for r in rows]

    def available(self) -> list[ParkingSpace]:
        rows = self.db.execute(
            "SELECT * FROM parking_spaces WHERE status=? ORDER BY space_id",
            (SpaceStatus.AVAILABLE.value,),
        ).fetchall()
        return [self._from_row(r) for r in rows]


class GuestRepository(ABC):
    @abstractmethod
    def save(self, guest: Guest) -> Guest: ...
    @abstractmethod
    def get(self, guest_id: str) -> Guest | None: ...
    @abstractmethod
    def all(self) -> list[Guest]: ...
    @abstractmethod
    def by_status(self, status: GuestRequestStatus) -> list[Guest]: ...


class SqliteGuestRepository(GuestRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        d = dict(row)
        d["status"] = GuestRequestStatus(d["status"])
        return Guest(**d)

    def save(self, guest: Guest) -> Guest:
        with self.db:
            self.db.execute(
                """INSERT INTO guests(
                     guest_id, name, email, phone, vehicle_plate, vehicle_model,
                     visit_date, purpose, status, assigned_space_id, reviewed_by
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(guest_id) DO UPDATE SET
                   name=excluded.name, email=excluded.email, phone=excluded.phone,
                   vehicle_plate=excluded.vehicle_plate, vehicle_model=excluded.vehicle_model,
                   visit_date=excluded.visit_date, purpose=excluded.purpose,
                   status=excluded.status, assigned_space_id=excluded.assigned_space_id,
                   reviewed_by=excluded.reviewed_by""",
                (guest.guest_id, guest.name, guest.email, guest.phone,
                 guest.vehicle_plate, guest.vehicle_model, guest.visit_date,
                 guest.purpose, guest.status.value, guest.assigned_space_id,
                 guest.reviewed_by),
            )
        return guest

    def get(self, guest_id: str) -> Guest | None:
        row = self.db.execute("SELECT * FROM guests WHERE guest_id=?", (guest_id,)).fetchone()
        return self._from_row(row)

    def all(self) -> list[Guest]:
        rows = self.db.execute("SELECT * FROM guests ORDER BY guest_id").fetchall()
        return [self._from_row(r) for r in rows]

    def by_status(self, status: GuestRequestStatus) -> list[Guest]:
        rows = self.db.execute(
            "SELECT * FROM guests WHERE status=? ORDER BY guest_id",
            (GuestRequestStatus(status).value,),
        ).fetchall()
        return [self._from_row(r) for r in rows]


class BookingRepository(ABC):
    @abstractmethod
    def save(self, booking: Booking) -> Booking: ...
    @abstractmethod
    def get(self, booking_id: str) -> Booking | None: ...
    @abstractmethod
    def active_by_space(self, space_id: str) -> Booking | None: ...
    @abstractmethod
    def all(self) -> list[Booking]: ...


class SqliteBookingRepository(BookingRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        d = dict(row)
        d["status"] = BookingStatus(d["status"])
        return Booking(**d)

    def save(self, booking: Booking) -> Booking:
        with self.db:
            self.db.execute(
                """INSERT INTO bookings(
                     booking_id, space_id, vehicle_plate, user_id, guest_id,
                     start_time, end_time, status
                   ) VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(booking_id) DO UPDATE SET
                   space_id=excluded.space_id, vehicle_plate=excluded.vehicle_plate,
                   user_id=excluded.user_id, guest_id=excluded.guest_id,
                   start_time=excluded.start_time, end_time=excluded.end_time,
                   status=excluded.status""",
                (booking.booking_id, booking.space_id, booking.vehicle_plate,
                 booking.user_id, booking.guest_id, booking.start_time,
                 booking.end_time, booking.status.value),
            )
        return booking

    def get(self, booking_id: str) -> Booking | None:
        row = self.db.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,)).fetchone()
        return self._from_row(row)

    def active_by_space(self, space_id: str) -> Booking | None:
        row = self.db.execute(
            "SELECT * FROM bookings WHERE space_id=? AND status=? ORDER BY start_time DESC LIMIT 1",
            (space_id, BookingStatus.ACTIVE.value),
        ).fetchone()
        return self._from_row(row)

    def all(self) -> list[Booking]:
        rows = self.db.execute("SELECT * FROM bookings ORDER BY booking_id").fetchall()
        return [self._from_row(r) for r in rows]


class ViolationRepository(ABC):
    @abstractmethod
    def save(self, violation: Violation) -> Violation: ...
    @abstractmethod
    def get(self, violation_id: str) -> Violation | None: ...
    @abstractmethod
    def by_user(self, user_id: str) -> list[Violation]: ...
    @abstractmethod
    def by_status(self, status: ViolationStatus) -> list[Violation]: ...
    @abstractmethod
    def all(self) -> list[Violation]: ...


class SqliteViolationRepository(ViolationRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        d = dict(row)
        d["status"] = ViolationStatus(d["status"])
        return Violation(**d)

    def save(self, violation: Violation) -> Violation:
        with self.db:
            self.db.execute(
                """INSERT INTO violations(
                     violation_id, user_id, vehicle_plate, description,
                     recorded_by, recorded_date, status, appeal_reason, reviewed_by
                   ) VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(violation_id) DO UPDATE SET
                   user_id=excluded.user_id, vehicle_plate=excluded.vehicle_plate,
                   description=excluded.description, recorded_by=excluded.recorded_by,
                   recorded_date=excluded.recorded_date, status=excluded.status,
                   appeal_reason=excluded.appeal_reason, reviewed_by=excluded.reviewed_by""",
                (violation.violation_id, violation.user_id, violation.vehicle_plate,
                 violation.description, violation.recorded_by, violation.recorded_date,
                 violation.status.value, violation.appeal_reason, violation.reviewed_by),
            )
        return violation

    def get(self, violation_id: str) -> Violation | None:
        row = self.db.execute("SELECT * FROM violations WHERE violation_id=?", (violation_id,)).fetchone()
        return self._from_row(row)

    def by_user(self, user_id: str) -> list[Violation]:
        rows = self.db.execute(
            "SELECT * FROM violations WHERE user_id=? ORDER BY recorded_date, violation_id",
            (user_id,),
        ).fetchall()
        return [self._from_row(r) for r in rows]

    def by_status(self, status: ViolationStatus) -> list[Violation]:
        rows = self.db.execute(
            "SELECT * FROM violations WHERE status=? ORDER BY recorded_date, violation_id",
            (ViolationStatus(status).value,),
        ).fetchall()
        return [self._from_row(r) for r in rows]

    def all(self) -> list[Violation]:
        rows = self.db.execute("SELECT * FROM violations ORDER BY recorded_date, violation_id").fetchall()
        return [self._from_row(r) for r in rows]


class FineRepository(ABC):
    @abstractmethod
    def save(self, fine: Fine) -> Fine: ...
    @abstractmethod
    def get(self, fine_id: str) -> Fine | None: ...
    @abstractmethod
    def by_violation(self, violation_id: str) -> Fine | None: ...
    @abstractmethod
    def by_user(self, user_id: str) -> list[Fine]: ...
    @abstractmethod
    def all(self) -> list[Fine]: ...


class SqliteFineRepository(FineRepository):
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _from_row(row):
        if row is None:
            return None
        d = dict(row)
        d["status"] = FineStatus(d["status"])
        return Fine(**d)

    def save(self, fine: Fine) -> Fine:
        with self.db:
            self.db.execute(
                """INSERT INTO fines(
                     fine_id, violation_id, user_id, amount, status, issued_date, paid_date
                   ) VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(fine_id) DO UPDATE SET
                   violation_id=excluded.violation_id, user_id=excluded.user_id,
                   amount=excluded.amount, status=excluded.status,
                   issued_date=excluded.issued_date, paid_date=excluded.paid_date""",
                (fine.fine_id, fine.violation_id, fine.user_id, fine.amount,
                 fine.status.value, fine.issued_date, fine.paid_date),
            )
        return fine

    def get(self, fine_id: str) -> Fine | None:
        row = self.db.execute("SELECT * FROM fines WHERE fine_id=?", (fine_id,)).fetchone()
        return self._from_row(row)

    def by_violation(self, violation_id: str) -> Fine | None:
        row = self.db.execute("SELECT * FROM fines WHERE violation_id=?", (violation_id,)).fetchone()
        return self._from_row(row)

    def by_user(self, user_id: str) -> list[Fine]:
        rows = self.db.execute(
            "SELECT * FROM fines WHERE user_id=? ORDER BY issued_date, fine_id",
            (user_id,),
        ).fetchall()
        return [self._from_row(r) for r in rows]

    def all(self) -> list[Fine]:
        rows = self.db.execute("SELECT * FROM fines ORDER BY issued_date, fine_id").fetchall()
        return [self._from_row(r) for r in rows]
