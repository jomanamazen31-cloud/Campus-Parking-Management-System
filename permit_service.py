"""Member 2: parking permit business rules (MVC service layer)."""
from datetime import date, timedelta
from uuid import uuid4

from .models import Permit, PermitStatus
from .services import AppError


class PermitService:
    """Coordinates permit rules; depends on repository abstractions, not SQLite."""

    def __init__(self, permits, users, vehicles, auth, notifier=None):
        self.notifier = notifier
        self.permits = permits
        self.users = users
        self.vehicles = vehicles
        self.auth = auth

    def _current_user(self):
        return self.auth.require_user()

    def _require_admin(self):
        user = self._current_user()
        if user.role != "admin":
            raise AppError("Administrators only.")
        return user

    @staticmethod
    def _parse_date(value, field_name):
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError) as error:
            raise AppError(f"{field_name} must use YYYY-MM-DD format.") from error

    def request_permit(self, vehicle_id: int, start_date: str, end_date: str) -> Permit:
        user = self._current_user()
        if not user.can_own_vehicle:
            raise AppError("Only students and staff can request parking permits.")
        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active or vehicle.owner_id != user.user_id:
            raise AppError("Vehicle not found or it does not belong to you.")
        if vehicle.status != "Verified":
            raise AppError("Vehicle must be verified by an administrator before requesting a permit.")

        start = self._parse_date(start_date, "Start date")
        end = self._parse_date(end_date, "End date")
        today = date.today()
        if start < today:
            raise AppError("Permit start date cannot be in the past.")
        if end < start:
            raise AppError("End date cannot be before start date.")

        existing = self.permits.by_user(user.user_id)
        for old in existing:
            if old.vehicle_id == vehicle_id and old.status in (PermitStatus.PENDING, PermitStatus.APPROVED):
                if old.status == PermitStatus.PENDING or date.fromisoformat(old.end_date) >= today:
                    raise AppError("This vehicle already has a pending or active permit.")

        permit = Permit(
            permit_id=f"PER-{uuid4().hex[:10].upper()}",
            user_id=user.user_id,
            vehicle_id=vehicle_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            status=PermitStatus.PENDING,
            created_at=date.today().isoformat(),
        )
        return self.permits.save(permit)

    def view_my_permits(self) -> list[Permit]:
        user = self._current_user()
        if not user.can_own_vehicle:
            raise AppError("Only students and staff can view personal parking permits.")
        self.expire_permits()
        return self.permits.by_user(user.user_id)

    def view_pending_requests(self) -> list[Permit]:
        self._require_admin()
        return self.permits.by_status(PermitStatus.PENDING)

    def approve_permit(self, permit_id: str) -> Permit:
        admin = self._require_admin()
        permit = self.permits.get(permit_id)
        if not permit:
            raise AppError("Permit request not found.")
        try:
            permit.approve(admin.user_id)
        except ValueError as error:
            raise AppError(str(error)) from error
        if self.notifier:
            self.notifier.notify(permit.user_id, f"Your permit {permit.permit_id} was approved.")
        return self.permits.save(permit)

    def reject_permit(self, permit_id: str) -> Permit:
        admin = self._require_admin()
        permit = self.permits.get(permit_id)
        if not permit:
            raise AppError("Permit request not found.")
        try:
            permit.reject(admin.user_id)
        except ValueError as error:
            raise AppError(str(error)) from error
        if self.notifier:
            self.notifier.notify(permit.user_id, f"Your permit {permit.permit_id} was rejected.")
        return self.permits.save(permit)

    def check_permit_validity(self, permit_id: str) -> bool:
        # Gate/Member 3 integration: checks both permit state/date and vehicle state.
        permit = self.permits.get(permit_id)
        if not permit:
            return False
        vehicle = self.vehicles.get(permit.vehicle_id)
        if not vehicle or not vehicle.active or vehicle.status != "Verified":
            return False
        if permit.expire():
            self.permits.save(permit)
        return permit.is_valid()

    def check_vehicle_permit(self, vehicle_id: int) -> bool:
        """Convenience method for the gate: True if this vehicle has a currently valid permit."""
        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active or vehicle.status != "Verified":
            return False
        for permit in self.permits.all():
            if permit.vehicle_id == vehicle_id and self.check_permit_validity(permit.permit_id):
                return True
        return False

    def renew_permit(self, permit_id: str, new_end_date: str) -> Permit:
        user = self._current_user()
        permit = self.permits.get(permit_id)
        if not permit:
            raise AppError("Permit not found.")
        if user.role != "admin" and permit.user_id != user.user_id:
            raise AppError("You cannot renew another user's permit.")
        try:
            permit.renew(new_end_date)
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.permits.save(permit)

    def expire_permits(self) -> int:
        """Mark all approved permits whose end date has passed as Expired."""
        today = date.today()
        changed = 0
        for permit in self.permits.all():
            if permit.expire(today):
                self.permits.save(permit)
                changed += 1
        return changed
