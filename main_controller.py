"""Member 4: MainController - the only place that connects menus (View) to controllers.

* It asks the menu of the current role what to show (polymorphism).
* It maps each action key to one controller method (no business rules here).
* Business rules stay in the services; data stays in the models/repositories.
"""
from .services import AppError
from .views import AdminMenu, MainMenu, Menu, SecurityMenu, UserMenu


class MainController:
    def __init__(self, view, auth, app, permits, parking, guests, violations, review, dashboard, gate, extras=None, menus=None):
        self.view, self.auth = view, auth
        self.app, self.permits, self.parking, self.guests = app, permits, parking, guests
        self.violations, self.review, self.dashboard, self.gate = violations, review, dashboard, gate
        self.extras = extras or {}       # Phase 3 controllers: reservations, passes, notifications, reports, gate2
        # One entry per role: a new role = a new Menu class + one line here (Open/Closed).
        self.menus = menus or {None: MainMenu(), "student": UserMenu(), "staff": UserMenu(),
                               "admin": AdminMenu(), "security": SecurityMenu()}
        self.handlers = self._build_handlers()

    # ---------------------------------------------------------------- wiring
    def _build_handlers(self):
        handlers = {
            # account
            "login": self.app.login, "register": self.app.register, "logout": self._logout,
            "profile": self.app.update_profile, "password": self.app.change_password,
            "unlock": self.app.unlock,
            # vehicles (Member 1)
            "add_vehicle": self.app.add_vehicle, "my_vehicles": self.app.list_vehicles,
            "edit_vehicle": self.app.edit_vehicle, "remove_vehicle": self.app.remove_vehicle,
            "verify_vehicles": self.review.verify_vehicles,
            # permits (Member 2)
            "request_permit": self._request_permit, "my_permits": self.permits.view_my_permits,
            "renew_permit": self._renew_permit, "pending_permits": self.permits.view_pending_requests,
            "approve_permit": self._approve_permit, "reject_permit": self._reject_permit,
            # parking spaces (Member 3)
            "view_spaces": self.parking.display_available_spaces, "check_space": self.parking.check_availability,
            "park_vehicle": self._park_vehicle, "all_spaces": self.dashboard.show_all_spaces,
            "add_space": self.parking.add_space, "update_space": self.parking.update_status,
            "release_space": self.parking.release_space,
            # guests (Member 3)
            "guest_register": self.guests.register_guest, "guests_pending": self.guests.view_pending_requests,
            "guest_approve": self._guest_approve, "guest_reject": self._guest_reject,
            "guest_list": self.review.show_guests, "guest_assign": self._guest_assign,
            "guest_checkout": self.guests.check_out,
            # violations and fines (Member 3)
            "record_violation": self.violations.record_violation,
            "my_violations": self.violations.view_my_violations, "my_fines": self.violations.view_my_fines,
            "appeal": self._appeal, "pay_fine": self._pay_fine, "review_appeals": self._review_appeals,
            # dashboard, gate, data (Member 4)
            "dashboard": self.dashboard.show_dashboard, "gate_check": self.gate.check_plate,
            "export_data": self.dashboard.export_data,
        }
        return {**handlers, **self._phase3_handlers()}

    def _phase3_handlers(self):
        x = self.extras
        if not x:
            return {}
        return {
            "reserve": self._reserve, "my_reservations": x["reservations"].list_mine,
            "cancel_reservation": x["reservations"].cancel,
            "issue_pass": x["passes"].issue, "my_passes": x["passes"].list_mine,
            "extend_pass": x["passes"].extend, "cancel_pass": x["passes"].cancel,
            "notifications": x["notifications"].show, "report": x["reports"].show,
            "gate_anpr": x["gate"].check_anpr, "gate_qr": x["gate"].check_qr,
        }

    def _reserve(self):
        self.app.list_vehicles()
        self.parking.display_available_spaces()
        self.extras["reservations"].reserve()

    # ------------------------------------------------- small multi-step flows
    def _logout(self):
        self.auth.logout()
        self.view.show("Logged out.")

    def _request_permit(self):
        self.app.list_vehicles()
        self.permits.request_permit()

    def _renew_permit(self):
        if self.auth.require_user().role != "admin":
            self.permits.view_my_permits()
        self.permits.renew_permit()

    def _approve_permit(self):
        self.permits.view_pending_requests()
        self.permits.approve_permit()

    def _reject_permit(self):
        self.permits.view_pending_requests()
        self.permits.reject_permit()

    def _park_vehicle(self):
        self.app.list_vehicles()
        self.parking.display_available_spaces()
        self.parking.assign_space()

    def _guest_approve(self):
        self.guests.view_pending_requests()
        self.guests.approve_guest()

    def _guest_reject(self):
        self.guests.view_pending_requests()
        self.guests.reject_guest()

    def _guest_assign(self):
        self.review.show_guests()
        self.parking.display_available_spaces()
        self.guests.assign_space()

    def _appeal(self):
        self.violations.view_my_violations()
        self.violations.appeal_violation()

    def _pay_fine(self):
        self.violations.view_my_fines()
        self.violations.pay_fine()

    def _review_appeals(self):
        self.review.show_appeals()
        self.violations.review_appeal()

    # ------------------------------------------------------------ main loop
    def root_menu(self) -> Menu:
        user = self.auth.current_user
        return self.menus[user.role if user else None]

    def run(self):
        while True:
            target = self.root_menu().choose(self.view)
            if target == "exit":
                self.view.show("Goodbye.")
                return
            self._dispatch(target)

    def _dispatch(self, target):
        if target is None:
            self.view.show("Invalid choice.")
        elif isinstance(target, Menu):
            self._submenu(target)
        else:
            self._execute(target)

    def _submenu(self, menu):
        while True:
            target = menu.choose(self.view)
            if target == "back":
                return
            self._dispatch(target)

    NO_RETRY = {"logout"}

    def _execute(self, key):
        """Run an action. On a mistake, show the error and offer to try again (instructor note 3)."""
        while True:
            try:
                self.handlers[key]()
                return
            except AppError as error:
                self.view.show(f"Error: {error}")
            except ValueError:
                self.view.show("Error: please enter a valid number.")
            if key in self.NO_RETRY or not self._wants_retry():
                return

    def _wants_retry(self):
        return self.view.ask("Try again? (y/n)", "n").strip().lower() in ("y", "yes")
