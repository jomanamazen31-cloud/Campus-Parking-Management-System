"""Menu for students and staff (vehicle owners)."""
from .base_menu import Menu, SubMenu


class UserMenu(Menu):
    title = "MY PARKING"

    def __init__(self):
        self._vehicles = SubMenu("My vehicles", [
            ("Register vehicle", "add_vehicle"),
            ("View my vehicles", "my_vehicles"),
            ("Update vehicle", "edit_vehicle"),
            ("Remove vehicle", "remove_vehicle"),
        ])
        self._permits = SubMenu("My permits", [
            ("Request parking permit", "request_permit"),
            ("View my permits", "my_permits"),
            ("Renew permit", "renew_permit"),
        ])
        self._parking = SubMenu("Parking", [
            ("View available parking spaces", "view_spaces"),
            ("Check one space", "check_space"),
            ("Park my vehicle (assign a space)", "park_vehicle"),
            ("Reserve a space (date/time)", "reserve"),
            ("View my reservations", "my_reservations"),
            ("Cancel a reservation", "cancel_reservation"),
        ])
        self._guest_passes = SubMenu("My guest passes (host)", [
            ("Issue a guest pass", "issue_pass"),
            ("View my guest passes", "my_passes"),
            ("Extend a guest pass", "extend_pass"),
            ("Cancel a guest pass", "cancel_pass"),
        ])
        self._fines = SubMenu("Violations & fines", [
            ("View my violations", "my_violations"),
            ("View my fines", "my_fines"),
            ("Appeal a violation", "appeal"),
            ("Pay a fine", "pay_fine"),
        ])

    @property
    def entries(self):
        return [
            ("My vehicles", self._vehicles),
            ("My permits", self._permits),
            ("Parking", self._parking),
            ("Guest passes", self._guest_passes),
            ("Violations & fines", self._fines),
            ("Notifications", "notifications"),
            ("Update my information", "profile"),
            ("Change password", "password"),
            ("Logout", "logout"),
            ("Exit", "exit"),
        ]
