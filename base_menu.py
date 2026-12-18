"""Menu abstraction (Abstraction + Polymorphism): every role supplies its own entries."""
from abc import ABC, abstractmethod


class Menu(ABC):
    """A menu only describes what to show. It never runs business logic.

    An entry is (label, target). The target is either an action key (str) that the
    MainController maps to a controller method, or another Menu (a sub-menu).
    """
    title = ""

    @property
    @abstractmethod
    def entries(self) -> list: ...

    def choose(self, view):
        """Show the menu and return the chosen target, or None for an invalid choice."""
        view.show(f"\n===== {self.title} =====")
        entries = self.entries
        choice = view.menu([label for label, _ in entries])
        if choice.isdecimal() and 1 <= int(choice) <= len(entries):
            return entries[int(choice) - 1][1]
        return None


class SubMenu(Menu):
    """A generic sub-menu that always ends with a Back entry."""

    def __init__(self, title, entries):
        self.title = title
        self._entries = list(entries)

    @property
    def entries(self):
        return self._entries + [("Back", "back")]
