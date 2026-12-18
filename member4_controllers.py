"""Member 4: thin controllers for the admin/gate/report features (view calls only, rules live in services)."""
from .services import AppError


class ReviewController:
    """Admin review screens: vehicle verification, appeals, guest lists."""

    def __init__(self, verification, violation_service, dashboard, view):
        self.verification, self.violations, self.dashboard, self.view = verification, violation_service, dashboard, view

    def verify_vehicles(self):
        pending = self.verification.pending()
        self.view.heading("Vehicles waiting for verification")
        self.view.table(["ID", "Owner", "Plate", "Model", "Color"],
                        [(v.vehicle_id, v.owner_id, v.plate, v.model, v.color) for v in pending])
        if not pending:
            return
        vehicle_id = int(self.view.ask("Vehicle ID to review (Enter to cancel)", "0") or 0)
        if not vehicle_id:
            return
        decision = self.view.ask("Verify or reject? (v/r)").lower()
        if decision == "v":
            self.verification.verify(vehicle_id)
            self.view.show(f"Vehicle {vehicle_id} verified.")
        elif decision == "r":
            self.verification.reject(vehicle_id)
            self.view.show(f"Vehicle {vehicle_id} rejected.")
        else:
            raise AppError("Please answer v or r.")

    def show_appeals(self):
        items = self.violations.view_appealed_violations()
        self.view.heading("Violations under appeal")
        self.view.table(["Violation", "User", "Plate", "Reason"],
                        [(v.violation_id, v.user_id, v.vehicle_plate, v.appeal_reason) for v in items])

    def show_guests(self):
        items = self.dashboard.guests_awaiting_space()
        self.view.heading("Approved / checked-in guests")
        self.view.table(["Guest", "Name", "Plate", "Date", "Status", "Space"],
                        [(g.guest_id, g.name, g.vehicle_plate, g.visit_date, g.status.value,
                          g.assigned_space_id or "-") for g in items])


class DashboardController:
    def __init__(self, dashboard, exporter, parking, view):
        self.dashboard, self.exporter, self.parking, self.view = dashboard, exporter, parking, view

    def show_dashboard(self):
        self.view.heading("Admin dashboard")
        for label, value in self.dashboard.summary().items():
            self.view.show(f"{label}: {value}")

    def show_all_spaces(self):
        spaces = self.parking.list_all_spaces()
        self.view.heading("All parking spaces")
        self.view.table(["Space", "Zone", "Status", "Vehicle"],
                        [(s.space_id, s.zone, s.status.value, s.current_vehicle_plate or "-") for s in spaces])

    def export_data(self):
        paths = self.exporter.export_all()
        self.view.show(f"Exported {len(paths)} files to {paths[0].parent}.")


class GateController:
    def __init__(self, gate, view):
        self.gate, self.view = gate, view

    def check_plate(self):
        decision = self.gate.check_plate(self.view.ask("Plate number"))
        verdict = "ALLOW" if decision.allowed else "DENY"
        self.view.show(f"[{verdict}] {decision.category}: {decision.message}")
