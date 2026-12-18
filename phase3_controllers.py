"""Phase 3 controllers: thin view calls for reservations, guest passes, notifications, reports, QR gate."""


class ReservationController:
    def __init__(self, service, view):
        self.service, self.view = service, view

    def reserve(self):
        space = self.view.ask("Space ID")
        vehicle_id = int(self.view.ask("Verified Vehicle ID"))
        start = self.view.ask("Start (YYYY-MM-DD HH:MM)")
        end = self.view.ask("End (YYYY-MM-DD HH:MM)")
        r = self.service.reserve(space, vehicle_id, start, end)
        self.view.show(f"Reservation {r.reservation_id}: {r.space_id}, {r.start_time} to {r.end_time}.")

    def list_mine(self):
        self.view.heading("My reservations")
        self.view.table(["ID", "Space", "Plate", "Start", "End", "Status"],
                        [(r.reservation_id, r.space_id, r.vehicle_plate, r.start_time, r.end_time, r.status)
                         for r in self.service.mine()])

    def cancel(self):
        self.list_mine()
        r = self.service.cancel(self.view.ask("Reservation ID to cancel"))
        self.view.show(f"Reservation {r.reservation_id} canceled.")


class GuestPassController:
    def __init__(self, service, view):
        self.service, self.view = service, view

    def issue(self):
        p = self.service.issue(self.view.ask("Visitor name"), self.view.ask("Visitor plate"),
                               self.view.ask("Start date (YYYY-MM-DD)"), self.view.ask("End date (YYYY-MM-DD)"))
        self.view.show(f"Guest pass {p.pass_id} issued. QR code: {p.qr_code}")

    def list_mine(self):
        self.view.heading("My guest passes")
        self.view.table(["Pass", "Visitor", "Plate", "From", "To", "Status", "QR"],
                        [(p.pass_id, p.visitor_name, p.visitor_plate, p.start_date, p.end_date,
                          p.status, p.qr_code) for p in self.service.mine()])

    def extend(self):
        self.list_mine()
        p = self.service.extend(self.view.ask("Pass ID"), self.view.ask("New end date (YYYY-MM-DD)"))
        self.view.show(f"Guest pass {p.pass_id} now ends {p.end_date}.")

    def cancel(self):
        self.list_mine()
        p = self.service.cancel(self.view.ask("Pass ID to cancel"))
        self.view.show(f"Guest pass {p.pass_id} canceled.")


class NotificationController:
    def __init__(self, service, view):
        self.service, self.view = service, view

    def show(self):
        self.view.heading("My notifications")
        self.view.table(["When", "Message", "Read before"],
                        [(n.created_at, n.message, "yes" if n.read else "NEW") for n in self.service.mine()])


class ReportController:
    def __init__(self, service, view):
        self.service, self.view = service, view

    def show(self):
        report = self.service.activity(self.view.ask("From (YYYY-MM-DD)"), self.view.ask("To (YYYY-MM-DD)"))
        self.view.heading("Activity report")
        for label, value in report.items():
            self.view.show(f"{label}: {value}")


class GateExtrasController:
    def __init__(self, gate, view):
        self.gate, self.view = gate, view

    def _show(self, decision):
        self.view.show(f"[{'ALLOW' if decision.allowed else 'DENY'}] {decision.category}: {decision.message}")

    def check_anpr(self):
        plate = self.view.ask("Plate number read by the camera")
        confidence = float(self.view.ask("ANPR confidence % (0-100)"))
        self._show(self.gate.check_plate_with_confidence(plate, confidence))

    def check_qr(self):
        self._show(self.gate.check_qr(self.view.ask("QR code")))
