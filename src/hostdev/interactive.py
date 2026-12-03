"""The interactive menu of hostdev: ``hostdev`` with no argument."""

import os
import shlex
from pathlib import Path

ACTIONS = """
  [s] start the project of this folder
  [l] put on the LAN, or remove from it (number)
  [x] stop (number)
  [c] send the CA to the iPhone (AirDrop)
  [q] quit"""
SETUP_STEPS = {
    "install_caddy": "Install Caddy with Homebrew (brew install caddy)",
    "import_line": "Add the import line of hostdev to the Caddyfile of Homebrew",
    "start_service": "Start the Caddy service (brew services start caddy)",
}


class Menu:
    """A menu on the terminal. ``ask`` reads one line, ``show`` writes one text."""

    def __init__(self, hostdev, ask=input, show=print):
        self._hostdev = hostdev
        self._ask = ask
        self._show = show

    @property
    def hostdev(self):
        return self._hostdev

    def ask(self, prompt):
        return self._ask(prompt).strip()

    def show(self, text=""):
        self._show(text)

    def confirm(self, question):
        return self.ask(f"{question} [y/N] ").lower() == "y"

    def run(self):
        """Show the menu until the user quits. Returns the exit code."""
        self.setup()
        actions = {"s": self.start, "l": self.lan, "x": self.stop, "c": self.ca}
        while True:
            rows = self.hostdev.list()
            self.screen(rows)
            try:
                choice = self.ask("> ").lower()
            except EOFError:
                return 0
            if choice == "q":
                return 0
            if choice in actions:
                actions[choice](rows)

    def setup(self):
        """Ask before each pending setup step, then do it."""
        for step in self.hostdev.pending_steps():
            if not self.confirm(SETUP_STEPS[step] + "?"):
                self.show("Setup is not complete: the links do not work.")
                return
            self.hostdev.setup_step(step)
        self.hostdev.caddy_reload()

    def screen(self, rows):
        self.show()
        self.show("hostdev")
        self.show()
        if not rows:
            self.show("  No application is running.")
        for number, row in enumerate(rows, 1):
            state = "" if row["alive"] else "  (not running)"
            self.show(f"  {number}  {row['url']}   LAN: {row['lan_url'] or 'no'}{state}")
        self.show(ACTIONS)

    def pick(self, rows):
        """The row of the number that the user gives, or None."""
        answer = self.ask("Number: ")
        if answer.isdigit() and 1 <= int(answer) <= len(rows):
            return rows[int(answer) - 1]
        self.show("No such number.")
        return None

    def report(self, result):
        """Show the result of one operation."""
        if "error" in result:
            self.show(result["error"])
            self.show(result.get("tail", ""))
            return
        self.show(result["url"])
        if result["lan_url"]:
            self.show(result["lan_url"])
        if result["caddy_error"]:
            self.show(f"Caddy: {result['caddy_error']}")

    def start(self, rows):
        cwd = os.getcwd()
        if not self.hostdev.launch_path(cwd).exists():
            self.show("This folder has no .claude/launch.json. Give the start command.")
            command = shlex.split(self.ask("Command, with its port (app --port 8000): "))
            port = int(self.ask("Port in the command: "))
            path = self.ask("Page to open [/]: ") or "/"
            self.hostdev.write_launch(cwd, Path(cwd).name, command, port, path)
        instance = self.ask("Instance (empty for none): ") or None
        lan = self.confirm("Put it on the LAN?")
        self.show("Starting...")
        self.report({"caddy_error": None,
                     **self.hostdev.start(cwd=cwd, instance=instance, lan=lan)})

    def lan(self, rows):
        row = self.pick(rows)
        if row:
            self.report(self.hostdev.lan(row["host"], row["lan_url"] is None))

    def stop(self, rows):
        row = self.pick(rows)
        if row:
            self.hostdev.stop(row["host"])
            self.show(f"Stopped {row['host']}.")

    def ca(self, rows):
        self.show("The AirDrop panel opens on the Mac.")
        result = self.hostdev.ca()
        if "error" in result:
            self.show(result["error"])
            return
        for step in result["steps"]:
            self.show(f"  - {step}")
