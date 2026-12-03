from hostdev.interactive import Menu


class Terminal:
    """The answers of a user, and the text that the menu shows."""

    def __init__(self, answers):
        self._answers = list(answers)
        self._lines = []

    @property
    def text(self):
        return "\n".join(self._lines)

    def ask(self, prompt):
        self._lines.append(prompt)
        return self._answers.pop(0)

    def show(self, text=""):
        self._lines.append(text)


def menu(hostdev, answers):
    hostdev.add_import_line()
    terminal = Terminal(answers)
    return Menu(hostdev, ask=terminal.ask, show=terminal.show), terminal


def test_screen_lists_the_running_applications(hostdev, project):
    hostdev.start(cwd=str(project))
    screen, terminal = menu(hostdev, [])
    screen.screen(hostdev.list())
    assert "  1  https://my-app.localhost/app/   LAN: no" in terminal.text


def test_lan_and_stop_by_number(hostdev, project):
    hostdev.start(cwd=str(project))
    screen, terminal = menu(hostdev, ["1", "1"])
    screen.lan(hostdev.list())
    assert "https://my-app.local/app/" in terminal.text
    screen.stop(hostdev.list())
    assert hostdev.list() == []


def test_a_wrong_number_changes_nothing(hostdev, project):
    hostdev.start(cwd=str(project))
    screen, terminal = menu(hostdev, ["7"])
    screen.stop(hostdev.list())
    assert "No such number." in terminal.text
    assert len(hostdev.list()) == 1
