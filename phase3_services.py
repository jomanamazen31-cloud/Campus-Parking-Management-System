"""Phase 3 services: reservations (FR8), guest passes (FR10/11), notifications (FR15), reports (FR16).

Rules come from the Phase 2 Section 7/10 documents:
* a space cannot be reserved twice for overlapping times (NFR5);
* a host has at most 3 active guest passes, each 1-3 days; passes can be extended or canceled by the host;
* reports cover a date range.
"""
import secrets
from datetime import date, datetime
from uuid import uuid4

from .member4_services import _require_role
from .models import FineStatus, GuestPass, Notification, PermitStatus, Reservation, SpaceStatus
from .services import AppError, normalize_plate


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _parse_date(value, label):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise AppError(f"{label} must use YYYY-MM-DD format.") from error


def _parse_time(value, label):
    try:
        return datetime.fromisoformat(value.replace(" ", "T")).isoformat(timespec="minutes")
    except (TypeError, ValueError) as error:
        raise AppError(f"{label} must look like 2026-12-25 14:30.") from error


class NotificationService:
    """FR15. Other services call notify(); users read their own messages."""

    def __init__(self, notifications, auth):
        self.notifications, self.auth = notifications, auth

    def notify(self, user_id, message):
        return self.notifications.save(Notification(f"NTF-{uuid4().hex[:8].upper()}", user_id, message, _now()))

    def mine(self, mark_read=True):
        user = self.auth.require_user()
        items = self.notifications.by_user(user.user_id)
        if mark_read:
            for n in items:
                if not n.read:
                    self.notifications.save(Notification(n.notification_id, n.user_id, n.message, n.created_at, True))
        return items


class ReservationService:
    def __init__(self, reservations, spaces, vehicles, permit_service, auth, notifier=None):
        self.reservations, self.spaces, self.vehicles = reservations, spaces, vehicles
        self.permit_service, self.auth, self.notifier = permit_service, auth, notifier

    def reserve(self, space_id, vehicle_id, start, end) -> Reservation:
        user = self.auth.require_user()
        if not user.can_own_vehicle:
            raise AppError("Only students and staff can reserve a space.")
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        if space.status == SpaceStatus.UNAVAILABLE:
            raise AppError(f"Parking space {space.space_id} is unavailable.")
        if space.zone not in user.allowed_zones() and space.zone != "General":
            raise AppError(f"Your role cannot use the {space.zone} zone.")
        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active or vehicle.owner_id != user.user_id:
            raise AppError("Vehicle not found or it does not belong to you.")
        if not self.permit_service.check_vehicle_permit(vehicle_id):
            raise AppError("Vehicle does not have a valid, approved parking permit.")
        start, end = _parse_time(start, "Start"), _parse_time(end, "End")
        if datetime.fromisoformat(start) < datetime.now().replace(second=0, microsecond=0):
            raise AppError("Start time cannot be in the past.")
        try:
            candidate = Reservation(f"RSV-{uuid4().hex[:8].upper()}", space.space_id, user.user_id,
                                    vehicle.plate, start, end)
        except ValueError as error:
            raise AppError(str(error)) from error
        for other in self.reservations.by_space(space.space_id):
            if other.overlaps(start, end):
                raise AppError(f"Space {space.space_id} is already reserved {other.start_time} to {other.end_time}.")
        self.reservations.save(candidate)
        if self.notifier:
            self.notifier.notify(user.user_id, f"Reservation {candidate.reservation_id} confirmed for "
                                               f"{space.space_id}, {start} to {end}.")
        return candidate

    def mine(self):
        return self.reservations.by_user(self.auth.require_user().user_id)

    def cancel(self, reservation_id):
        user = self.auth.require_user()
        reservation = self.reservations.get(reservation_id.strip().upper())
        if not reservation or (reservation.user_id != user.user_id and user.role != "admin"):
            raise AppError("Reservation not found.")
        try:
            reservation.cancel()
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.reservations.save(reservation)


class GuestPassService:
    """The Host (student/staff) manages visitor passes. Extend/cancel are ordinary operations."""

    def __init__(self, passes, auth, notifier=None):
        self.passes, self.auth, self.notifier = passes, auth, notifier

    def _host(self):
        user = self.auth.require_user()
        if not user.can_own_vehicle:
            raise AppError("Only students and staff (hosts) can issue guest passes.")
        return user

    def _own(self, pass_id):
        host = self._host()
        guest_pass = self.passes.get(pass_id.strip().upper())
        if not guest_pass or guest_pass.host_id != host.user_id:
            raise AppError("Guest pass not found.")
        return guest_pass

    def active_count(self, host_id):
        return sum(1 for p in self.passes.by_host(host_id) if p.is_active())

    def issue(self, visitor_name, visitor_plate, start_date, end_date) -> GuestPass:
        host = self._host()
        if not visitor_name.strip():
            raise AppError("Visitor name is required.")
        plate = normalize_plate(visitor_plate)
        start, end = _parse_date(start_date, "Start date"), _parse_date(end_date, "End date")
        if start < date.today():
            raise AppError("Start date cannot be in the past.")
        if self.active_count(host.user_id) >= GuestPass.MAX_ACTIVE:
            raise AppError(f"You already have {GuestPass.MAX_ACTIVE} active guest passes.")
        try:
            guest_pass = GuestPass(f"GP-{uuid4().hex[:8].upper()}", host.user_id, visitor_name.strip(), plate,
                                   start.isoformat(), end.isoformat(), qr_code=secrets.token_hex(8).upper())
        except ValueError as error:
            raise AppError(str(error)) from error
        self.passes.save(guest_pass)
        if self.notifier:
            self.notifier.notify(host.user_id, f"Guest pass {guest_pass.pass_id} issued for {plate}.")
        return guest_pass

    def mine(self):
        return self.passes.by_host(self._host().user_id)

    def extend(self, pass_id, new_end_date):
        guest_pass = self._own(pass_id)
        _parse_date(new_end_date, "New end date")
        try:
            guest_pass.extend(new_end_date)
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.passes.save(guest_pass)

    def cancel(self, pass_id):
        guest_pass = self._own(pass_id)
        try:
            guest_pass.cancel()
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.passes.save(guest_pass)


class ReportService:
    """FR16: admin reports for a date range (YYYY-MM-DD, inclusive)."""

    def __init__(self, permits, violations, fines, reservations_repo, spaces, auth):
        self.permits, self.violations, self.fines = permits, violations, fines
        self.reservations_repo, self.spaces, self.auth = reservations_repo, spaces, auth

    @staticmethod
    def _range(start, end):
        s, e = _parse_date(start, "From date"), _parse_date(end, "To date")
        if e < s:
            raise AppError("'To' date cannot be before 'From' date.")
        return s.isoformat(), e.isoformat()

    def activity(self, start, end) -> dict:
        _require_role(self.auth, "admin")
        s, e = self._range(start, end)
        inside = lambda d: s <= (d or "")[:10] <= e  # noqa: E731
        permits = [p for p in self.permits.all() if inside(p.created_at)]
        violations = [v for v in self.violations.all() if inside(v.recorded_date)]
        fines = [f for f in self.fines.all() if inside(f.issued_date)]
        reservations = [r for sp in self.spaces.all() for r in self.reservations_repo.by_space(sp.space_id)
                        if inside(r.start_time)]
        return {
            "Period": f"{s} to {e}",
            "Permit requests": len(permits),
            "  Approved": sum(p.status == PermitStatus.APPROVED for p in permits),
            "Violations recorded": len(violations),
            "Fines issued (EGP)": round(sum(f.amount for f in fines), 2),
            "Fines collected (EGP)": round(sum(f.amount for f in fines if f.status == FineStatus.PAID), 2),
            "Reservations": sum(r.status == "Active" for r in reservations),
        }
