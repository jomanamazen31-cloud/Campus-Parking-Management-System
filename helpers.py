"""Shared test tools: a scripted view (fake keyboard) and a fully wired in-memory application."""
import tempfile
from collections import deque
from pathlib import Path

from scppms.app import build_app
from scppms.views import ConsoleView

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class ScriptedView(ConsoleView):
    """Answers prompts from a queue and records everything shown.

    A queue item can be text, or a function (called when the prompt appears) for values
    that only exist at run time, such as a generated permit ID or a 2FA code.
    A menu answer can be the visible label instead of a number.
    """

    def __init__(self):
        self.inputs, self.output = deque(), []

    def feed(self, *items):
        self.inputs.extend(items)

    def _next(self):
        if not self.inputs:
            raise AssertionError("Script ran out of inputs. Output so far:\n" + "\n".join(self.output[-15:]))
        item = self.inputs.popleft()
        return str(item()) if callable(item) else str(item)

    def show(self, message):
        self.output.append(str(message))

    def ask(self, label, default=""):
        return self._next() or default

    def secret(self, label):
        return self._next()

    def menu(self, options):
        self.output.append("MENU: " + " / ".join(options))
        item = self._next()
        return str(options.index(item) + 1) if item in options else item

    @property
    def text(self):
        return "\n".join(self.output)


class AppCase:
    """Mixin: builds a fresh app per test with a captured 2FA inbox and a real licence-photo file."""

    def make_app(self, db_path=":memory:", folder=None):
        self.tmp = folder or tempfile.mkdtemp()
        self.codes = []
        self.view = ScriptedView()
        self.app = build_app(db_path, str(Path(self.tmp) / "docs"), str(Path(self.tmp) / "export"),
                             view=self.view, send_code=lambda email, code: self.codes.append(code))
        self.addCleanup(self.app.db.close)
        self.photo = Path(self.tmp) / "licence.png"
        self.photo.write_bytes(PNG)
        return self.app

    def last_code(self):
        return self.codes[-1]

    def login_as(self, user_id, password):
        user = self.app.auth.login(user_id, password)
        return user or self.app.auth.verify_code(self.last_code())

    def run_menu(self, *items):
        """Feed the script, then run the real main loop until the final Exit."""
        self.view.feed(*items)
        self.app.controller.run()
