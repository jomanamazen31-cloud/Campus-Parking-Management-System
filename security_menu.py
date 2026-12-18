"""Menu for security officers (gate and enforcement)."""
from .base_menu import Menu


class SecurityMenu(Menu):
    title = "SECURITY OFFICER"

    @property
    def entries(self):
        return [
            ("Gate check (plate number)", "gate_check"),
            ("Gate check (ANPR confidence)", "gate_anpr"),
            ("Gate check (QR code fallback)", "gate_qr"),
            ("Record a violation", "record_violation"),
            ("View all parking spaces", "all_spaces"),
            ("Release a space", "release_space"),
            ("Guest check-out", "guest_checkout"),
            ("Update my information", "profile"),
            ("Change password", "password"),
            ("Logout", "logout"),
            ("Exit", "exit"),
        ]
