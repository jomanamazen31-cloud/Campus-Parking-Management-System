"""Controller layer: connects the view to the services."""
from .services import AppError


class AppController:
    def __init__(self, view, auth, vehicles):
        self.view, self.auth, self.vehicles = view, auth, vehicles

    def run(self):
        while True:
            actions = self._actions()
            choice = self.view.menu([label for label, _ in actions])
            if not (choice.isdecimal() and 1 <= int(choice) <= len(actions)):
                self.view.show("Invalid choice.")
                continue
            action = actions[int(choice) - 1][1]
            if action is None:
                return
            try:
                action()
            except AppError as error:
                self.view.show(f"Error: {error}")
            except ValueError:
                self.view.show("Error: please enter a valid number.")

    def _actions(self):
        user = self.auth.current_user
        if not user:
            return [("Register", self.register), ("Login", self.login), ("Exit", None)]
        actions = [("Update my information", self.update_profile), ("Change password", self.change_password)]
        if user.can_own_vehicle:
            actions += [("Register vehicle", self.add_vehicle), ("View my vehicles", self.list_vehicles),
                        ("Update vehicle", self.edit_vehicle), ("Remove vehicle", self.remove_vehicle)]
        if user.role == "admin":
            actions.append(("Unlock account", self.unlock))
        return actions + [("Logout", self.auth.logout), ("Exit", None)]

    def register(self):
        ask = self.view.ask
        user = self.auth.register(ask("University ID"), ask("Name"), ask("Email"),
                                  self.view.secret("Password"), ask("Phone"))
        self.view.show(f"Registered as {user.role}.")

    def login(self):
        user = self.auth.login(self.view.ask("University ID"), self.view.secret("Password"))
        user = user or self.auth.verify_code(self.view.ask("2FA code"))
        self.view.show(f"Welcome {user.name} ({user.role}).")

    def update_profile(self):
        u = self.auth.require_user()
        ask = self.view.ask
        self.auth.update_profile(ask("Name", u.name), ask("Email", u.email), ask("Phone", u.phone))
        self.view.show("Information updated.")

    def change_password(self):
        self.auth.change_password(self.view.secret("Current password"), self.view.secret("New password"))
        self.view.show("Password changed.")

    def add_vehicle(self):
        ask = self.view.ask
        self.vehicles.register(ask("Plate"), ask("Model"), ask("Color"), ask("Licence photo path"))
        self.view.show("Vehicle saved (Pending Verification).")

    def list_vehicles(self):
        self.view.vehicles(self.vehicles.list_mine())

    def edit_vehicle(self):
        self.list_vehicles()
        vid = int(self.view.ask("Vehicle number"))
        old = next((v for v in self.vehicles.list_mine() if v.vehicle_id == vid), None)
        if not old:
            raise AppError("Vehicle not found.")
        ask = self.view.ask
        self.vehicles.update(vid, ask("Plate", old.plate), ask("Model", old.model), ask("Color", old.color),
                             ask("New licence photo path (Enter to keep)"))
        self.view.show("Vehicle updated.")

    def remove_vehicle(self):
        self.list_vehicles()
        vid = int(self.view.ask("Vehicle number"))
        if self.view.ask("Are you sure? (y/n)").lower() == "y":
            self.vehicles.remove(vid)
            self.view.show("Vehicle removed.")

    def unlock(self):
        self.auth.unlock(self.view.ask("University ID to unlock"))
        self.view.show("Account unlocked.")
