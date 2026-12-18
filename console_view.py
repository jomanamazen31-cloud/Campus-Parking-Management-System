"""View layer: input/output only."""
from getpass import getpass


class ConsoleView:
    def show(self, message):
        print(message)

    def ask(self, label, default=""):
        hint = f" [{default}]" if default else ""
        return input(f"{label}{hint}: ").strip() or default

    def secret(self, label):
        return getpass(f"{label}: ")

    def menu(self, options):
        self.show("")
        for number, text in enumerate(options, 1):
            self.show(f"{number}. {text}")
        return input("Choose: ").strip()

    def vehicles(self, items):
        if not items:
            self.show("No vehicles yet.")
        for v in items:
            self.show(f"#{v.vehicle_id} | {v.plate} | {v.model} | {v.color} | {v.status}")

    # --- helpers added at integration (Member 4) ---
    def heading(self, text):
        self.show(f"\n--- {text} ---")

    def table(self, headers, rows):
        """Simple aligned table; an empty result prints a short note."""
        rows = [[str(c) for c in r] for r in rows]
        if not rows:
            self.show("(nothing to show)")
            return
        widths = [max(len(str(h)), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
        line = " | ".join(str(h).ljust(w) for h, w in zip(headers, widths))
        self.show(line)
        self.show("-" * len(line))
        for r in rows:
            self.show(" | ".join(c.ljust(w) for c, w in zip(r, widths)))
