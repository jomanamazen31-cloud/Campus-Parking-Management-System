"""Member 3: thin controllers for Parking Spaces, Guests, and Violations/Fines."""


class ParkingController:
    """View-independent controller for parking space operations."""

    def __init__(self, parking_service, view):
        self.parking = parking_service
        self.view = view

    def add_space(self):
        space_id = self.view.ask("New Space ID (e.g. A-01)")
        zone = self.view.ask("Zone (default: General)") or "General"
        space = self.parking.add_space(space_id, zone)
        self.view.show(f"Parking space {space.space_id} ({space.zone}) created: {space.status.value}.")

    def display_available_spaces(self):
        spaces = self.parking.display_available_spaces()
        if not spaces:
            self.view.show("No available parking spaces right now.")
            return
        for s in spaces:
            self.view.show(f"{s.space_id} | Zone: {s.zone} | Status: {s.status.value}")

    def check_availability(self):
        space_id = self.view.ask("Space ID to check")
        available = self.parking.check_availability(space_id)
        self.view.show(f"Space {space_id.upper()} is {'Available' if available else 'NOT available'}.")

    def assign_space(self):
        space_id = self.view.ask("Space ID")
        vehicle_id = int(self.view.ask("Verified Vehicle ID"))
        booking = self.parking.assign_space_to_vehicle(space_id, vehicle_id)
        self.view.show(
            f"Booking {booking.booking_id} active: {booking.vehicle_plate} assigned to {booking.space_id}."
        )

    def update_status(self):
        space_id = self.view.ask("Space ID")
        status = self.view.ask("New status (Available / Occupied / Unavailable)")
        space = self.parking.update_space_status(space_id, status)
        self.view.show(f"Space {space.space_id} updated to {space.status.value}.")

    def release_space(self):
        space_id = self.view.ask("Space ID to release")
        space = self.parking.release_space(space_id)
        self.view.show(f"Space {space.space_id} released and is now {space.status.value}.")


class GuestController:
    """View-independent controller for guest visitor parking (normal use case)."""

    def __init__(self, guest_service, view):
        self.guests = guest_service
        self.view = view

    def register_guest(self):
        name = self.view.ask("Guest name")
        email = self.view.ask("Guest email")
        phone = self.view.ask("Guest phone")
        plate = self.view.ask("Vehicle plate")
        model = self.view.ask("Vehicle model")
        visit_date = self.view.ask("Visit date (YYYY-MM-DD)")
        purpose = self.view.ask("Purpose of visit")
        guest = self.guests.register_guest_request(name, email, phone, plate, model, visit_date, purpose)
        self.view.show(f"Guest request {guest.guest_id} submitted: {guest.status.value}.")

    def view_pending_requests(self):
        pending = self.guests.view_pending_requests()
        if not pending:
            self.view.show("No pending guest requests.")
            return
        for g in pending:
            self.view.show(f"{g.guest_id} | {g.name} | Plate: {g.vehicle_plate} | Date: {g.visit_date}")

    def approve_guest(self):
        guest_id = self.view.ask("Guest ID to approve")
        g = self.guests.approve_guest_request(guest_id)
        self.view.show(f"Guest request {g.guest_id} approved.")

    def reject_guest(self):
        guest_id = self.view.ask("Guest ID to reject")
        g = self.guests.reject_guest_request(guest_id)
        self.view.show(f"Guest request {g.guest_id} rejected.")

    def assign_space(self):
        guest_id = self.view.ask("Approved Guest ID")
        space_id = self.view.ask("Available Space ID")
        booking = self.guests.assign_space_to_guest(guest_id, space_id)
        self.view.show(f"Guest checked in! Booking {booking.booking_id} at space {booking.space_id}.")

    def check_out(self):
        guest_id = self.view.ask("Guest ID to check out")
        g = self.guests.check_out_guest(guest_id)
        self.view.show(f"Guest {g.guest_id} checked out ({g.status.value}).")


class ViolationController:
    """View-independent controller for violations, appeals, and fines."""

    def __init__(self, violation_service, view):
        self.violations = violation_service
        self.view = view

    def record_violation(self):
        user_id = self.view.ask("User ID")
        plate = self.view.ask("Vehicle plate")
        description = self.view.ask("Violation description")
        amount = float(self.view.ask("Fine amount"))
        v, f = self.violations.record_violation(user_id, plate, description, amount)
        self.view.show(f"Violation {v.violation_id} recorded with fine {f.fine_id} ({f.amount:.2f} EGP).")

    def view_my_violations(self):
        items = self.violations.view_my_violations()
        if not items:
            self.view.show("You have no violations.")
            return
        for v in items:
            self.view.show(f"{v.violation_id} | {v.vehicle_plate} | {v.status.value} | {v.description}")

    def view_my_fines(self):
        items = self.violations.view_my_fines()
        if not items:
            self.view.show("You have no fines.")
            return
        for f in items:
            self.view.show(f"{f.fine_id} | Violation: {f.violation_id} | {f.amount:.2f} EGP | {f.status.value}")

    def appeal_violation(self):
        violation_id = self.view.ask("Violation ID to appeal")
        reason = self.view.ask("Appeal reason")
        v = self.violations.appeal_violation(violation_id, reason)
        self.view.show(f"Appeal submitted for {v.violation_id}: {v.status.value}.")

    def review_appeal(self):
        violation_id = self.view.ask("Violation ID")
        decision = self.view.ask("Approve appeal? (y/n)").strip().lower() == "y"
        v = self.violations.review_appeal(violation_id, decision)
        self.view.show(f"Violation {v.violation_id} updated to {v.status.value}.")

    def pay_fine(self):
        fine_id = self.view.ask("Fine ID to pay")
        f = self.violations.pay_fine(fine_id)
        self.view.show(f"Fine {f.fine_id} paid on {f.paid_date}.")
