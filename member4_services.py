"""Member 4: services that close the gaps between Members 1-3 and add the admin/gate/report features.

* VehicleVerificationService - admin verifies/rejects vehicles (Member 2's permit rule needs 'Verified').
* IntegratedVehicleService   - blocks removing a vehicle that still has a pending/active permit.
* GateService                - electronic-gate decision for a plate (registered vehicle or approved guest).
* DashboardService           - admin summary numbers.
* DataExporter               - dumps the database to JSON files (users.json, vehicles.json, ...).
"""
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .models import FineStatus, GuestRequestStatus, PermitStatus, SpaceStatus, ViolationStatus
from .services import AppError, VehicleService, normalize_plate

PENDING_VEHICLE = "Pending Verification"
VERIFIED = "Verified"
REJECTED = "Rejected"


def _require_role(auth, *roles):
    user = auth.require_user()
    if user.role not in roles:
        names = " or ".join(roles)
        raise AppError(f"Only {names} can do this.")
    return user


class VehicleVerificationService:
    """Administrator review of newly registered vehicles (UC: verify vehicle)."""

    def __init__(self, vehicles, auth):
        self.vehicles, self.auth = vehicles, auth

    def pending(self):
        _require_role(self.auth, "admin")
        return self.vehicles.by_status(PENDING_VEHICLE)

    def _pending_vehicle(self, vehicle_id):
        _require_role(self.auth, "admin")
        vehicle = self.vehicles.get(vehicle_id)
        if not vehicle or not vehicle.active:
            raise AppError("Vehicle not found.")
        if vehicle.status != PENDING_VEHICLE:
            raise AppError(f"Vehicle is already {vehicle.status}.")
        return vehicle

    def verify(self, vehicle_id):
        vehicle = self._pending_vehicle(vehicle_id)
        vehicle.status = VERIFIED
        return self.vehicles.save(vehicle)

    def reject(self, vehicle_id):
        vehicle = self._pending_vehicle(vehicle_id)
        vehicle.status = REJECTED
        return self.vehicles.save(vehicle)


class IntegratedVehicleService(VehicleService):
    """VehicleService + the rule Member 1 left for integration (Liskov: used wherever VehicleService is)."""

    def __init__(self, vehicles, documents, auth, permits):
        super().__init__(vehicles, documents, auth)
        self.permits = permits

    def remove(self, vehicle_id):
        vehicle = self._owned(vehicle_id)
        today = date.today()
        for permit in self.permits.by_user(vehicle.owner_id):
            if permit.vehicle_id != vehicle_id:
                continue
            live = permit.status == PermitStatus.PENDING or (
                permit.status == PermitStatus.APPROVED and date.fromisoformat(permit.end_date) >= today)
            if live:
                raise AppError("This vehicle has a pending or active permit. Wait for it to end first.")
        super().remove(vehicle_id)


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    category: str      # "Registered vehicle", "Guest", "Unknown"
    message: str


class GateService:
    """Decides whether a plate may enter (gate hardware itself is out of scope)."""

    MIN_CONFIDENCE = 85.0     # FR12: below this the plate read is not trusted -> QR fallback

    def __init__(self, vehicles, permit_service, guests, auth, passes=None, log=None):
        self.vehicles, self.permit_service, self.guests, self.auth = vehicles, permit_service, guests, auth
        self.passes, self.log = passes, log

    def _record(self, plate, confidence, method, decision):
        if self.log:
            from datetime import datetime
            self.log.add(datetime.now().isoformat(timespec="seconds"), plate, confidence, method,
                         decision.allowed, decision.message)
        return decision

    def check_plate_with_confidence(self, plate, confidence) -> GateDecision:
        """ANPR result: trust it only at >= 85 % confidence, otherwise ask for the QR code."""
        _require_role(self.auth, "admin", "security")
        if confidence < self.MIN_CONFIDENCE:
            return self._record(plate, confidence, "ANPR", GateDecision(
                False, "Unknown", f"Low confidence ({confidence:g}% < {self.MIN_CONFIDENCE:g}%). Scan the QR code."))
        return self._record(plate, confidence, "ANPR", self.check_plate(plate))

    def check_qr(self, qr_code) -> GateDecision:
        """QR fallback for guest passes."""
        _require_role(self.auth, "admin", "security")
        guest_pass = self.passes.by_qr(qr_code.strip().upper()) if self.passes else None
        if guest_pass and guest_pass.valid_today():
            decision = GateDecision(True, "Guest", f"Valid guest pass {guest_pass.pass_id} for {guest_pass.visitor_name}.")
        else:
            decision = GateDecision(False, "Unknown", "QR code is not a valid guest pass for today.")
        return self._record(qr_code, None, "QR", decision)

    @staticmethod
    def _key(plate):
        try:
            return normalize_plate(plate)
        except AppError:
            return plate.replace(" ", "").replace("-", "").upper()

    def check_plate(self, plate) -> GateDecision:
        _require_role(self.auth, "admin", "security")
        key = self._key(plate)
        vehicle = self.vehicles.by_plate(key)
        if vehicle:
            if self.permit_service.check_vehicle_permit(vehicle.vehicle_id):
                return GateDecision(True, "Registered vehicle", "Valid permit - open the gate.")
            return GateDecision(False, "Registered vehicle", "No valid permit (or vehicle not verified).")
        if self.passes and any(p.valid_today() for p in self.passes.by_plate(key)):
            return GateDecision(True, "Guest", "Valid host-issued guest pass for this plate.")
        today = date.today().isoformat()
        for guest in self.guests.all():
            if (self._key(guest.vehicle_plate) == key and guest.visit_date == today
                    and guest.status in (GuestRequestStatus.APPROVED, GuestRequestStatus.CHECKED_IN)):
                return GateDecision(True, "Guest", f"Approved guest visit for {guest.name}.")
        return GateDecision(False, "Unknown", "Plate is not registered and has no approved guest visit today.")


class DashboardService:
    """Read-only numbers for the Admin Dashboard."""

    def __init__(self, spaces, vehicles, permits, guests, violations, fines, auth):
        self.spaces, self.vehicles, self.permits = spaces, vehicles, permits
        self.guests, self.violations, self.fines, self.auth = guests, violations, fines, auth

    def summary(self) -> dict:
        _require_role(self.auth, "admin")
        spaces = self.spaces.all()
        count = lambda status: sum(1 for s in spaces if s.status == status)  # noqa: E731
        fines = self.fines.all()
        unpaid = [f for f in fines if f.status == FineStatus.UNPAID]
        return {
            "Parking spaces (total)": len(spaces),
            "  Available": count(SpaceStatus.AVAILABLE),
            "  Occupied": count(SpaceStatus.OCCUPIED),
            "  Unavailable": count(SpaceStatus.UNAVAILABLE),
            "Vehicles waiting for verification": len(self.vehicles.by_status(PENDING_VEHICLE)),
            "Pending permit requests": len(self.permits.by_status(PermitStatus.PENDING)),
            "Pending guest requests": len(self.guests.by_status(GuestRequestStatus.PENDING)),
            "Guests currently checked in": len(self.guests.by_status(GuestRequestStatus.CHECKED_IN)),
            "Violations under appeal": len(self.violations.by_status(ViolationStatus.APPEALED)),
            "Unpaid fines (count)": len(unpaid),
            "Unpaid fines (EGP)": round(sum(f.amount for f in unpaid), 2),
            "Fines paid (EGP)": round(sum(f.amount for f in fines if f.status == FineStatus.PAID), 2),
        }

    def guests_awaiting_space(self):
        """Approved guests (need a space) plus guests currently parked (need check-out)."""
        _require_role(self.auth, "admin")
        return (self.guests.by_status(GuestRequestStatus.APPROVED)
                + self.guests.by_status(GuestRequestStatus.CHECKED_IN))


class DataExporter:
    """Writes each table to its own JSON file. Secrets (password hashes, licence files) are never exported."""
    TABLES = {"users": "users.json", "vehicles": "vehicles.json", "permits": "permits.json",
              "parking_spaces": "spaces.json", "guests": "guests.json", "bookings": "bookings.json",
              "violations": "violations.json", "fines": "fines.json"}
    SECRET_COLUMNS = {"password_hash", "licence_file"}

    def __init__(self, db, folder, auth):
        self.db, self.folder, self.auth = db, Path(folder), auth

    def export_all(self) -> list[Path]:
        _require_role(self.auth, "admin")
        self.folder.mkdir(parents=True, exist_ok=True)
        written = []
        for table, filename in self.TABLES.items():      # fixed whitelist, never user input
            rows = [{k: v for k, v in dict(r).items() if k not in self.SECRET_COLUMNS}
                    for r in self.db.execute(f"SELECT * FROM {table}")]
            path = self.folder / filename
            path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
            written.append(path)
        return written
