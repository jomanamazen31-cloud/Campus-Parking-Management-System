"""Menu for administrators (Admin Dashboard)."""
from .base_menu import Menu, SubMenu


class AdminMenu(Menu):
    title = "ADMIN DASHBOARD"

    def __init__(self):
        self._vehicles_permits = SubMenu("Vehicles & permits", [
            ("Verify / reject vehicles", "verify_vehicles"),
            ("View pending permit requests", "pending_permits"),
            ("Approve a permit", "approve_permit"),
            ("Reject a permit", "reject_permit"),
            ("Renew a permit", "renew_permit"),
        ])
        self._spaces = SubMenu("Parking spaces", [
            ("View all spaces", "all_spaces"),
            ("Add a space", "add_space"),
            ("Change space status", "update_space"),
            ("Release a space", "release_space"),
        ])
        self._guests = SubMenu("Guests", [
            ("View pending guest requests", "guests_pending"),
            ("Approve a guest request", "guest_approve"),
            ("Reject a guest request", "guest_reject"),
            ("View approved / checked-in guests", "guest_list"),
            ("Assign a space to a guest (check in)", "guest_assign"),
            ("Guest check-out", "guest_checkout"),
        ])
        self._violations = SubMenu("Violations & fines", [
            ("Record a violation", "record_violation"),
            ("Review appeals", "review_appeals"),
        ])
        self._accounts = SubMenu("Accounts & data", [
            ("Unlock an account", "unlock"),
            ("Export data to JSON", "export_data"),
            ("Activity report (date range)", "report"),
            ("Notifications", "notifications"),
        ])

    @property
    def entries(self):
        return [
            ("Dashboard summary", "dashboard"),
            ("Vehicles & permits", self._vehicles_permits),
            ("Parking spaces", self._spaces),
            ("Guests", self._guests),
            ("Violations & fines", self._violations),
            ("Accounts & data", self._accounts),
            ("Update my information", "profile"),
            ("Change password", "password"),
            ("Logout", "logout"),
            ("Exit", "exit"),
        ]
