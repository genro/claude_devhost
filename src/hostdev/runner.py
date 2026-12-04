"""Run one command in the foreground and serve it through Caddy.

``Runner.run`` starts the command in a pseudo-terminal. The command keeps a terminal:
its colours, its line by line output and Ctrl-C stay as they are. The runner copies the
output to the terminal and reads it.

The runner does not change the command and knows nothing about it. It gets the name
and the port from the output of the command, from one line with this text::

    Published <name> on port <port>

A command that does not write that line gets the name from ``name`` or from the folder,
and the port from the TCP ports that its processes listen on (``lsof``).

The runner registers the host when the port listens, and unregisters it when the
command stops.
"""

import fcntl
import os
import pty
import re
import select
import signal
import subprocess
import sys
import termios
import time
import tty
import webbrowser
from pathlib import Path

from hostdev.core import listening

PUBLISHED = re.compile(rb"Published (\S+) on port (\d+)")
LINE_GRACE = 2  # seconds that the runner waits for the Published line after a port listens
POLL = 0.5  # seconds between two checks of the port
TAIL = 200  # bytes of output kept between two reads, for a line split in two reads
STDIN, STDOUT = 0, 1  # the file descriptors of the terminal of hostdev
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class Runner:
    """One command in the foreground, served by one HostDev."""

    def __init__(self, hostdev, command, cwd=".", name=None, instance=None, lan=False,
                 port=None, open_browser=False, line_grace=LINE_GRACE):
        self._hostdev = hostdev
        self._command = list(command)
        self._cwd = str(Path(cwd).resolve())
        self._name = name
        self._instance = instance
        self._lan = lan
        self._open_browser = open_browser
        self._line_grace = line_grace
        self._found = (None, port) if port else None  # (name, port) to register
        self._pid = None
        self._master = None
        self._tail = b""
        self._port_seen_at = None
        self._host = None
        self._failed = False

    @property
    def hostdev(self):
        return self._hostdev

    @property
    def command(self):
        return self._command

    @property
    def cwd(self):
        return self._cwd

    @property
    def name(self):
        return self._name

    @property
    def instance(self):
        return self._instance

    @property
    def lan(self):
        return self._lan

    @property
    def open_browser(self):
        return self._open_browser

    @property
    def line_grace(self):
        return self._line_grace

    @property
    def pid(self):
        return self._pid

    @property
    def master(self):
        return self._master

    @property
    def host(self):
        """The registered host, or None."""
        return self._host

    @property
    def found(self):
        """The name and the port to register, or None. The name can be None."""
        return self._found

    @property
    def failed(self):
        return self._failed

    # -------------------------------------------------------------- terminal

    def say(self, text):
        sys.stderr.write(f"hostdev: {text}\r\n")
        sys.stderr.flush()

    def copy_window_size(self, *_):
        if os.isatty(STDOUT):
            size = fcntl.ioctl(STDOUT, termios.TIOCGWINSZ, b"\0" * 8)
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, size)

    def forward(self, signum, _frame):
        """Send to the processes of the command a signal that hostdev got."""
        os.killpg(self.pid, signum)

    def exec_command(self):
        """In the child process: become the command."""
        os.chdir(self.cwd)
        try:
            os.execvp(self.command[0], self.command)
        except OSError as error:
            os.write(2, f"hostdev: {self.command[0]}: {error.strerror}\n".encode())
            os._exit(127)

    # ---------------------------------------------------------------- output

    def scan(self, data):
        """Find the Published line in the output."""
        text = self._tail + data
        match = PUBLISHED.search(text)
        if match and self.found is None:
            self._found = (match.group(1).decode(), int(match.group(2)))
        self._tail = text[-TAIL:]

    def listening_port(self):
        """A TCP port that the processes of the command listen on, or None.

        The port of the first process of the command comes first.
        """
        done = subprocess.run(["lsof", "-a", "-nP", "-iTCP", "-sTCP:LISTEN", "-g", str(self.pid),
                               "-Fpn"], capture_output=True, text=True, check=False)
        ports = []
        owner = None
        for line in done.stdout.splitlines():
            if line.startswith("p"):
                owner = int(line[1:])
            elif line.startswith("n"):
                ports.append((owner != self.pid, int(line.rsplit(":", 1)[1])))
        return min(ports)[1] if ports else None

    def find(self):
        """Without the Published line: take the port that the command listens on."""
        port = self.listening_port()
        if port is None:
            return
        if self._port_seen_at is None:
            self._port_seen_at = time.monotonic()
        elif time.monotonic() - self._port_seen_at >= self.line_grace:
            self._found = (None, port)

    def register(self):
        line_name, port = self.found
        result = self.hostdev.register(port, self.pid, cwd=self.cwd, name=self.name or line_name,
                                       instance=self.instance, lan=self.lan)
        if "error" in result:
            self.say(result["error"])
            self._failed = True
            os.killpg(self.pid, signal.SIGTERM)
            return
        self._host = result["host"]
        self.say(f"{result['url']} serves port {port}")
        if result["lan_url"]:
            self.say(f"{result['lan_url']} on the local network")
        if result["caddy_error"]:
            self.say(f"Caddy did not reload: {result['caddy_error']}")
        if self.open_browser:
            webbrowser.open(result["url"])

    def publish_when_ready(self):
        if self.found is None:
            self.find()
        if self.found is not None and listening(self.found[1]):
            self.register()

    def copy(self):
        """Copy the output of the command to the terminal until the command stops."""
        stdin = STDIN if os.isatty(STDIN) else None
        while True:
            sources = [self.master] if stdin is None else [self.master, stdin]
            ready = select.select(sources, [], [], POLL)[0]
            if self.master in ready:
                try:
                    data = os.read(self.master, 4096)
                except OSError:  # Linux gives EIO when the command closes the terminal
                    data = b""
                if not data:
                    return
                os.write(STDOUT, data)
                self.scan(data)
            if stdin in ready:
                typed = os.read(stdin, 4096)
                if typed:
                    os.write(self.master, typed)
                else:
                    stdin = None
            if self.host is None and not self.failed:
                self.publish_when_ready()

    # ------------------------------------------------------------------- run

    def run(self):
        """Run the command. Returns its exit code, or 1 when the host is in use."""
        self._pid, self._master = pty.fork()
        if self.pid == 0:
            self.exec_command()
        previous = {signum: signal.signal(signum, self.forward) for signum in SIGNALS}
        previous[signal.SIGWINCH] = signal.signal(signal.SIGWINCH, self.copy_window_size)
        self.copy_window_size()
        terminal = None
        if os.isatty(STDIN):
            terminal = termios.tcgetattr(STDIN)
            tty.setraw(STDIN)
        try:
            self.copy()
        finally:
            if terminal is not None:
                termios.tcsetattr(STDIN, termios.TCSAFLUSH, terminal)
            status = os.waitpid(self.pid, 0)[1]
            for signum, handler in previous.items():
                signal.signal(signum, handler)
            os.close(self.master)
            if self.host is not None:
                self.hostdev.unregister(self.host)
        if self.failed:
            return 1
        code = os.waitstatus_to_exitcode(status)
        return code if code >= 0 else 128 - code  # a signal N gives 128 + N, as in a shell
