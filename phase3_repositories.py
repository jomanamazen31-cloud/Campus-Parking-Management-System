"""Persistence for the Phase 3 additions (reservations, guest passes, notifications, gate log).

Each repository has an abstract interface so services depend on abstractions (DIP).
"""
from abc import ABC, abstractmethod
from dataclasses import asdict

from .models import GuestPass, Notification, Reservation


class _SqliteBase:
    def __init__(self, db):
        self.db = db


class ReservationRepository(ABC):
    @abstractmethod
    def save(self, reservation: Reservation) -> Reservation: ...
    @abstractmethod
    def get(self, reservation_id: str) -> Reservation | None: ...
    @abstractmethod
    def by_space(self, space_id: str) -> list[Reservation]: ...
    @abstractmethod
    def by_user(self, user_id: str) -> list[Reservation]: ...


class SqliteReservationRepository(_SqliteBase, ReservationRepository):
    def save(self, r):
        d = asdict(r)
        with self.db:
            self.db.execute(
                """INSERT INTO reservations VALUES(:reservation_id,:space_id,:user_id,:vehicle_plate,
                   :start_time,:end_time,:status) ON CONFLICT(reservation_id) DO UPDATE SET
                   status=excluded.status, start_time=excluded.start_time, end_time=excluded.end_time""", d)
        return r

    def _many(self, where, value):
        rows = self.db.execute(f"SELECT * FROM reservations WHERE {where} ORDER BY start_time", (value,))
        return [Reservation(**dict(row)) for row in rows]

    def get(self, reservation_id):
        return next(iter(self._many("reservation_id=?", reservation_id)), None)

    def by_space(self, space_id):
        return self._many("space_id=?", space_id)

    def by_user(self, user_id):
        return self._many("user_id=?", user_id)


class GuestPassRepository(ABC):
    @abstractmethod
    def save(self, guest_pass: GuestPass) -> GuestPass: ...
    @abstractmethod
    def get(self, pass_id: str) -> GuestPass | None: ...
    @abstractmethod
    def by_host(self, host_id: str) -> list[GuestPass]: ...
    @abstractmethod
    def by_qr(self, qr_code: str) -> GuestPass | None: ...
    @abstractmethod
    def by_plate(self, plate: str) -> list[GuestPass]: ...


class SqliteGuestPassRepository(_SqliteBase, GuestPassRepository):
    def save(self, p):
        with self.db:
            self.db.execute(
                """INSERT INTO guest_passes VALUES(:pass_id,:host_id,:visitor_name,:visitor_plate,
                   :start_date,:end_date,:qr_code,:status) ON CONFLICT(pass_id) DO UPDATE SET
                   end_date=excluded.end_date, status=excluded.status""", asdict(p))
        return p

    def _many(self, where, value):
        rows = self.db.execute(f"SELECT * FROM guest_passes WHERE {where} ORDER BY start_date", (value,))
        return [GuestPass(**dict(row)) for row in rows]

    def get(self, pass_id):
        return next(iter(self._many("pass_id=?", pass_id)), None)

    def by_host(self, host_id):
        return self._many("host_id=?", host_id)

    def by_qr(self, qr_code):
        return next(iter(self._many("qr_code=?", qr_code)), None)

    def by_plate(self, plate):
        return self._many("visitor_plate=?", plate)


class NotificationRepository(ABC):
    @abstractmethod
    def save(self, n: Notification) -> Notification: ...
    @abstractmethod
    def by_user(self, user_id: str) -> list[Notification]: ...


class SqliteNotificationRepository(_SqliteBase, NotificationRepository):
    def save(self, n):
        with self.db:
            self.db.execute(
                """INSERT INTO notifications VALUES(?,?,?,?,?) ON CONFLICT(notification_id)
                   DO UPDATE SET read=excluded.read""",
                (n.notification_id, n.user_id, n.message, n.created_at, int(n.read)))
        return n

    def by_user(self, user_id):
        rows = self.db.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at, rowid",
                               (user_id,))
        return [Notification(**{**dict(r), "read": bool(r["read"])}) for r in rows]


class GateLogRepository:
    """Append-only access log (FR12)."""

    def __init__(self, db):
        self.db = db

    def add(self, at, plate, confidence, method, allowed, message):
        with self.db:
            self.db.execute("INSERT INTO gate_log(at,plate,confidence,method,allowed,message) VALUES(?,?,?,?,?,?)",
                            (at, plate, confidence, method, int(allowed), message))

    def all(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM gate_log ORDER BY log_id")]
