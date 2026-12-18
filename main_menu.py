"""Menu shown before login (also covers the guest-visitor use case, which needs no account)."""
from .base_menu import Menu


class MainMenu(Menu):
    title = "CAMPUS PARKING SYSTEM"

    @property
    def entries(self):
        return [
            ("Login", "login"),
            ("Register", "register"),
            ("View available parking spaces", "view_spaces"),
            ("Guest registration (visitor parking request)", "guest_register"),
            ("Exit", "exit"),
        ]
