"""Member 2: thin controller for permit-related user/admin actions."""
from .services import AppError


class PermitController:
    """View-independent controller methods; Member 4 can call these from the menu."""

    def __init__(self, permit_service, view):
        self.permits = permit_service
        self.view = view

    def request_permit(self):
        vehicle_id = int(self.view.ask("Registered and verified vehicle ID"))
        start = self.view.ask("Start date (YYYY-MM-DD)")
        end = self.view.ask("End date (YYYY-MM-DD)")
        permit = self.permits.request_permit(vehicle_id, start, end)
        self.view.show(f"Permit request {permit.permit_id} submitted: {permit.status.value}.")

    def view_my_permits(self):
        permits = self.permits.view_my_permits()
        if not permits:
            self.view.show("You have no parking permits.")
            return
        for permit in permits:
            self.view.show(
                f"{permit.permit_id} | Vehicle: {permit.vehicle_id} | "
                f"{permit.status.value} | {permit.start_date} to {permit.end_date}"
            )

    def view_pending_requests(self):
        permits = self.permits.view_pending_requests()
        if not permits:
            self.view.show("There are no pending permit requests.")
            return
        for permit in permits:
            self.view.show(
                f"{permit.permit_id} | User: {permit.user_id} | Vehicle: {permit.vehicle_id} | "
                f"{permit.start_date} to {permit.end_date}"
            )

    def approve_permit(self):
        permit_id = self.view.ask("Permit ID to approve")
        permit = self.permits.approve_permit(permit_id)
        self.view.show(f"Permit {permit.permit_id} approved.")

    def reject_permit(self):
        permit_id = self.view.ask("Permit ID to reject")
        permit = self.permits.reject_permit(permit_id)
        self.view.show(f"Permit {permit.permit_id} rejected.")

    def renew_permit(self):
        permit_id = self.view.ask("Permit ID to renew")
        end_date = self.view.ask("New end date (YYYY-MM-DD)")
        permit = self.permits.renew_permit(permit_id, end_date)
        self.view.show(
            f"Permit {permit.permit_id} renewed until {permit.end_date} "
            f"(new period starts {permit.start_date})."
        )
