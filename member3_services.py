"""Member 3: Parking Space, Guest, and Violation/Fine business rules (MVC service layer)."""
from datetime import date, datetime
from uuid import uuid4

from .models import (
    Booking,
    BookingStatus,
    Fine,
    FineStatus,
    Guest,
    GuestRequestStatus,
    ParkingSpace,
    SpaceStatus,
    Violation,
    ViolationStatus,
)
from .services import AppError


class ParkingService:
    """Manages parking spaces and vehicle assignments (depends on repository abstractions)."""

    def __init__(self, spaces, bookings, vehicles, permit_service, auth):
        self.spaces = spaces
        self.bookings = bookings
        self.vehicles = vehicles
        self.permit_service = permit_service
        self.auth = auth

    def _require_admin(self):
        user = self.auth.require_user()
        if user.role != "admin":
            raise AppError("Administrators only.")
        return user

    def _require_officer_or_admin(self):
        user = self.auth.require_user()
        if user.role not in ("admin", "security"):
            raise AppError("Administrators or security officers only.")
        return user

    def add_space(self, space_id: str, zone: str = "General") -> ParkingSpace:
        self._require_admin()
        space_id = space_id.strip().upper()
        if not space_id:
            raise AppError("Space ID cannot be empty.")
        if self.spaces.get(space_id):
            raise AppError(f"Parking space {space_id} already exists.")
        return self.spaces.save(ParkingSpace(space_id=space_id, zone=zone.strip() or "General"))

    def display_available_spaces(self) -> list[ParkingSpace]:
        return self.spaces.available()

    def list_all_spaces(self) -> list[ParkingSpace]:
        return self.spaces.all()

    def check_availability(self, space_id: str) -> bool:
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        return space.is_available()

    def assign_space_to_vehicle(self, space_id: str, vehicle_id: int) -> Booking:
        """Assign an available space to a vehicle that holds a valid permit."""
        user = self.auth.require_user()
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        if not space.is_available():
            raise AppError(f"Parking space {space.space_id} is currently {space.status.value}.")

        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active:
            raise AppError("Registered active vehicle not found.")
        if user.role not in ("admin", "security") and vehicle.owner_id != user.user_id:
            raise AppError("You can only assign a space to your own vehicle.")

        if not self.permit_service.check_vehicle_permit(vehicle_id):
            raise AppError("Vehicle does not have a valid, approved parking permit.")

        space.occupy(vehicle.plate)
        self.spaces.save(space)
        booking = Booking(
            booking_id=f"BKG-{uuid4().hex[:8].upper()}",
            space_id=space.space_id,
            vehicle_plate=vehicle.plate,
            user_id=vehicle.owner_id,
            start_time=datetime.now().isoformat(timespec="seconds"),
            status=BookingStatus.ACTIVE,
        )
        return self.bookings.save(booking)

    def update_space_status(self, space_id: str, status: SpaceStatus | str) -> ParkingSpace:
        self._require_admin()
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        try:
            new_status = status if isinstance(status, SpaceStatus) else SpaceStatus(status)
        except ValueError as error:
            raise AppError("Status must be Available, Occupied, or Unavailable.") from error
        space.set_status(new_status)
        return self.spaces.save(space)

    def release_space(self, space_id: str) -> ParkingSpace:
        self._require_officer_or_admin()
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        if not space.release():
            raise AppError(f"Parking space {space.space_id} is not currently occupied.")
        self.spaces.save(space)
        active = self.bookings.active_by_space(space.space_id)
        if active:
            active.complete(datetime.now().isoformat(timespec="seconds"))
            self.bookings.save(active)
        return space


class GuestService:
    """Manages guest registration and visitor parking requests (normal use case)."""

    def __init__(self, guests, spaces, bookings, auth):
        self.guests = guests
        self.spaces = spaces
        self.bookings = bookings
        self.auth = auth

    def _require_admin(self):
        user = self.auth.require_user()
        if user.role != "admin":
            raise AppError("Administrators only.")
        return user

    def register_guest_request(
        self,
        name: str,
        email: str,
        phone: str,
        vehicle_plate: str,
        vehicle_model: str = "",
        visit_date: str = "",
        purpose: str = "",
    ) -> Guest:
        if not all([name.strip(), email.strip(), phone.strip(), vehicle_plate.strip()]):
            raise AppError("Name, email, phone, and vehicle plate are required.")
        visit_date = visit_date.strip() or date.today().isoformat()
        try:
            date.fromisoformat(visit_date)
        except ValueError as error:
            raise AppError("Visit date must use YYYY-MM-DD format.") from error

        guest = Guest(
            guest_id=f"GST-{uuid4().hex[:8].upper()}",
            name=name.strip(),
            email=email.strip(),
            phone=phone.strip(),
            vehicle_plate=vehicle_plate.strip().upper(),
            vehicle_model=vehicle_model.strip(),
            visit_date=visit_date,
            purpose=purpose.strip(),
            status=GuestRequestStatus.PENDING,
        )
        return self.guests.save(guest)

    def view_pending_requests(self) -> list[Guest]:
        self._require_admin()
        return self.guests.by_status(GuestRequestStatus.PENDING)

    def approve_guest_request(self, guest_id: str) -> Guest:
        admin = self._require_admin()
        guest = self.guests.get(guest_id.strip().upper())
        if not guest:
            raise AppError("Guest request not found.")
        try:
            guest.approve(admin.user_id)
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.guests.save(guest)

    def reject_guest_request(self, guest_id: str) -> Guest:
        admin = self._require_admin()
        guest = self.guests.get(guest_id.strip().upper())
        if not guest:
            raise AppError("Guest request not found.")
        try:
            guest.reject(admin.user_id)
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.guests.save(guest)

    def assign_space_to_guest(self, guest_id: str, space_id: str) -> Booking:
        self._require_admin()
        guest = self.guests.get(guest_id.strip().upper())
        if not guest:
            raise AppError("Guest request not found.")
        if guest.status != GuestRequestStatus.APPROVED:
            raise AppError("Guest request must be approved before assigning a parking space.")
        space = self.spaces.get(space_id.strip().upper())
        if not space:
            raise AppError(f"Parking space {space_id} not found.")
        if not space.is_available():
            raise AppError(f"Parking space {space.space_id} is not available.")

        space.occupy(guest.vehicle_plate)
        self.spaces.save(space)
        guest.check_in(space.space_id)
        self.guests.save(guest)

        booking = Booking(
            booking_id=f"BKG-{uuid4().hex[:8].upper()}",
            space_id=space.space_id,
            vehicle_plate=guest.vehicle_plate,
            guest_id=guest.guest_id,
            start_time=datetime.now().isoformat(timespec="seconds"),
            status=BookingStatus.ACTIVE,
        )
        return self.bookings.save(booking)

    def check_out_guest(self, guest_id: str) -> Guest:
        user = self.auth.require_user()
        if user.role not in ("admin", "security"):
            raise AppError("Administrators or security officers only.")
        guest = self.guests.get(guest_id.strip().upper())
        if not guest:
            raise AppError("Guest not found.")
        space_id = guest.assigned_space_id
        try:
            guest.check_out()
        except ValueError as error:
            raise AppError(str(error)) from error
        self.guests.save(guest)
        if space_id:
            space = self.spaces.get(space_id)
            if space and space.status == SpaceStatus.OCCUPIED:
                space.release()
                self.spaces.save(space)
            active = self.bookings.active_by_space(space_id)
            if active:
                active.complete(datetime.now().isoformat(timespec="seconds"))
                self.bookings.save(active)
        return guest


class ViolationService:
    """Manages parking violations, fines, appeals, and payments."""

    APPEAL_WINDOW_DAYS = 7      # Phase 2 business rule: appeals within 7 days of the violation

    def __init__(self, violations, fines, users, vehicles, auth, notifier=None):
        self.notifier = notifier
        self.violations = violations
        self.fines = fines
        self.users = users
        self.vehicles = vehicles
        self.auth = auth

    def _require_officer_or_admin(self):
        user = self.auth.require_user()
        if user.role not in ("admin", "security"):
            raise AppError("Administrators or security officers only.")
        return user

    def _require_admin(self):
        user = self.auth.require_user()
        if user.role != "admin":
            raise AppError("Administrators only.")
        return user

    def record_violation(self, user_id: str, vehicle_plate: str, description: str, fine_amount: float) -> tuple[Violation, Fine]:
        officer = self._require_officer_or_admin()
        if not self.users.get(user_id):
            raise AppError("Target user not found.")
        if not description.strip():
            raise AppError("Violation description cannot be empty.")
        if fine_amount < 0:
            raise AppError("Fine amount cannot be negative.")

        today_str = date.today().isoformat()
        violation = Violation(
            violation_id=f"VIO-{uuid4().hex[:8].upper()}",
            user_id=user_id,
            vehicle_plate=vehicle_plate.strip().upper(),
            description=description.strip(),
            recorded_by=officer.user_id,
            recorded_date=today_str,
            status=ViolationStatus.RECORDED,
        )
        self.violations.save(violation)

        fine = Fine(
            fine_id=f"FIN-{uuid4().hex[:8].upper()}",
            violation_id=violation.violation_id,
            user_id=user_id,
            amount=float(fine_amount),
            status=FineStatus.UNPAID,
            issued_date=today_str,
        )
        self.fines.save(fine)
        if self.notifier:
            self.notifier.notify(user_id, f"Violation {violation.violation_id} recorded; fine {fine.amount:g} EGP.")
        return violation, fine

    def view_my_violations(self) -> list[Violation]:
        user = self.auth.require_user()
        return self.violations.by_user(user.user_id)

    def view_my_fines(self) -> list[Fine]:
        user = self.auth.require_user()
        return self.fines.by_user(user.user_id)

    def appeal_violation(self, violation_id: str, reason: str) -> Violation:
        user = self.auth.require_user()
        violation = self.violations.get(violation_id.strip().upper())
        if not violation:
            raise AppError("Violation not found.")
        if violation.user_id != user.user_id:
            raise AppError("You can only appeal your own violations.")
        age = (date.today() - date.fromisoformat(violation.recorded_date)).days
        if age > self.APPEAL_WINDOW_DAYS:
            raise AppError(f"The {self.APPEAL_WINDOW_DAYS}-day appeal period has passed.")
        try:
            violation.appeal(reason)
        except ValueError as error:
            raise AppError(str(error)) from error
        return self.violations.save(violation)

    def view_appealed_violations(self) -> list[Violation]:
        self._require_admin()
        return self.violations.by_status(ViolationStatus.APPEALED)

    def review_appeal(self, violation_id: str, approve: bool) -> Violation:
        admin = self._require_admin()
        violation = self.violations.get(violation_id.strip().upper())
        if not violation:
            raise AppError("Violation not found.")
        try:
            if approve:
                violation.approve_appeal(admin.user_id)
                fine = self.fines.by_violation(violation.violation_id)
                if fine and fine.status == FineStatus.UNPAID:
                    fine.waive()
                    self.fines.save(fine)
            else:
                violation.reject_appeal(admin.user_id)
        except ValueError as error:
            raise AppError(str(error)) from error
        if self.notifier:
            self.notifier.notify(violation.user_id,
                                 f"Your appeal for {violation.violation_id}: {violation.status.value}.")
        return self.violations.save(violation)

    def pay_fine(self, fine_id: str) -> Fine:
        user = self.auth.require_user()
        fine = self.fines.get(fine_id.strip().upper())
        if not fine:
            raise AppError("Fine not found.")
        if user.role != "admin" and fine.user_id != user.user_id:
            raise AppError("You can only pay your own fines.")
        try:
            fine.pay(date.today().isoformat())
        except ValueError as error:
            raise AppError(str(error)) from error
        self.fines.save(fine)
        violation = self.violations.get(fine.violation_id)
        if violation:
            violation.resolve()
            self.violations.save(violation)
        return fine
