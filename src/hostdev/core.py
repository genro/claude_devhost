"""Start local applications and serve them through Caddy.

``HostDev.start`` chooses a free port in PORT_RANGE and starts the command of the
application with that port. Then it writes one Caddy site file for the host and reloads
Caddy. The host is ``<instance>.<name>.localhost``, or ``<name>.localhost`` with no
instance.

With ``lan``, the host gets a second name for the devices of the local network:
``<instance>-<name>.local``. One ``hostdev publish`` process for each host keeps that name
on the network (see ``mdns``). The certificate comes from the local CA of Caddy. A phone
accepts it after ``HostDev.ca`` sends the root certificate and the user trusts it.

``HostDev.register`` serves an application that another process started, on the port
of that process. ``HostDev.unregister`` removes the host and does not stop that process.

``runner.Runner`` runs one command in the foreground and registers it.

State: ``<state_dir>/instances.json``, ``<state_dir>/sites/<host>.caddy`` and
``<state_dir>/logs/``. The Caddyfile of Homebrew imports ``<state_dir>/sites/*.caddy``.
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "hostdev"
PORT_RANGE = range(8100, 8200)
START_TIMEOUT = 90  # seconds until the port must listen
SETTLE_TIME = 3  # seconds that the application must stay alive after the port listens
CADDY_ADMIN_PORT = 2019
SITE = "{names} {{\n\ttls internal\n\treverse_proxy 127.0.0.1:{port}\n}}\n"
IMPORT_COMMENT = "# Local sites of hostdev: one file per host, written by hostdev.\n"
AIRDROP_SCRIPT = Path(__file__).with_name("airdrop.swift")
TRUST_COMMAND = "caddy trust"
IPHONE_STEPS = [
    "On the Mac: select the iPhone in the AirDrop panel.",
    "On the iPhone: Settings > Profile Downloaded > Install.",
    "On the iPhone: Settings > General > About > Certificate Trust Settings. "
    "Enable 'Caddy Local Authority'.",
]


def label(text):
    """A DNS label: lower case, letters, digits and hyphens."""
    result = "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
    if not result:
        raise ValueError(f"{text!r} gives an empty host name.")
    return result


def host_name(name, instance=None):
    """``<instance>.<name>.localhost``, or ``<name>.localhost`` with no instance."""
    if instance:
        return f"{label(instance)}.{label(name)}.localhost"
    return f"{label(name)}.localhost"


def lan_name(host):
    """The LAN name of a host: its labels in one label, then ``.local``.

    The LAN name has one label: ``v1.myapp.localhost`` gives ``v1-myapp.local``.
    """
    return host[: -len(".localhost")].replace(".", "-") + ".local"


def command_line(launch, port):
    """The command of a launch configuration, with its port replaced by ``port``."""
    return [launch["runtimeExecutable"],
            *(str(port) if str(arg) == str(launch.get("port")) else arg
              for arg in launch.get("runtimeArgs", []))]


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def listening(port):
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


class HostDev:
    """The local applications of one state folder."""

    def __init__(self, state_dir=None, caddyfile=None, settle_time=SETTLE_TIME):
        self._state_dir = Path(state_dir) if state_dir else DEFAULT_STATE_DIR
        self._caddyfile = Path(caddyfile) if caddyfile else None
        self._settle_time = settle_time

    @property
    def state_dir(self):
        return self._state_dir

    @property
    def settle_time(self):
        return self._settle_time

    @property
    def sites_dir(self):
        return self.state_dir / "sites"

    @property
    def logs_dir(self):
        return self.state_dir / "logs"

    @property
    def instances_path(self):
        return self.state_dir / "instances.json"

    @property
    def import_line(self):
        return f"import {self.sites_dir}/*.caddy"

    @property
    def brew_prefix(self):
        done = subprocess.run(["brew", "--prefix"], capture_output=True, text=True, check=True)
        return Path(done.stdout.strip())

    @property
    def caddyfile(self):
        """The Caddyfile of the Homebrew service of Caddy."""
        return self._caddyfile or self.brew_prefix / "etc" / "Caddyfile"

    @property
    def root_ca(self):
        """The root certificate of the local CA of the Homebrew service of Caddy."""
        return (self.brew_prefix / "var" / "lib" / "caddy" / "pki" / "authorities" / "local"
                / "root.crt")

    # ----------------------------------------------------------------- state

    def read_instances(self):
        if self.instances_path.exists():
            return json.loads(self.instances_path.read_text())
        return {}

    def write_instances(self, instances):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.instances_path.write_text(json.dumps(instances, indent=1, ensure_ascii=False))

    def free_port(self, instances):
        used = {entry["port"] for entry in instances.values()}
        for port in PORT_RANGE:
            if port not in used and not listening(port):
                return port
        raise RuntimeError(f"No free port in {PORT_RANGE.start}-{PORT_RANGE.stop - 1}.")

    def lan_alive(self, entry):
        return entry["lan_pid"] is not None and alive(entry["lan_pid"])

    def describe(self, host, entry):
        """The public data of one instance."""
        lan_url = f"https://{lan_name(host)}{entry['path']}" if self.lan_alive(entry) else None
        return {"host": host, "url": f"https://{host}{entry['path']}", "lan_url": lan_url,
                "port": entry["port"], "pid": entry["pid"], "alive": alive(entry["pid"]),
                "cwd": entry["cwd"], "log": entry["log"]}

    # ------------------------------------------------------- launch.json

    def launch_path(self, cwd):
        return Path(cwd) / ".claude" / "launch.json"

    def configuration(self, cwd, name=None):
        """One configuration of ``<cwd>/.claude/launch.json``: the first one, or by name."""
        launch = self.launch_path(cwd)
        if not launch.exists():
            raise LookupError(f"{launch} does not exist.")
        configurations = json.loads(launch.read_text())["configurations"]
        if name is None:
            return configurations[0]
        for entry in configurations:
            if entry["name"] == name:
                return entry
        raise LookupError(f"No configuration {name!r} in {launch}.")

    def write_launch(self, cwd, name, command, port, path):
        """Create ``<cwd>/.claude/launch.json`` with one configuration."""
        launch = self.launch_path(cwd)
        launch.parent.mkdir(parents=True, exist_ok=True)
        configuration = {"name": name, "runtimeExecutable": command[0],
                         "runtimeArgs": command[1:], "port": port, "path": path}
        launch.write_text(json.dumps({"version": "0.0.1", "configurations": [configuration]},
                                     indent=2) + "\n")
        return launch

    # ----------------------------------------------------------------- Caddy

    def caddy_reload(self):
        """Reload Caddy with the main Caddyfile. Returns an error text, or None."""
        path = self.caddyfile
        if not path.exists():
            return f"{path} does not exist: run `hostdev setup`."
        done = subprocess.run(["caddy", "reload", "--config", str(path)],
                              capture_output=True, text=True, check=False)
        return done.stderr.strip()[-500:] if done.returncode else None

    def site_text(self, host, entry):
        names = host if entry["lan_pid"] is None else f"{host}, {lan_name(host)}"
        return SITE.format(names=names, port=entry["port"])

    def write_site(self, host, entry):
        self.sites_dir.mkdir(parents=True, exist_ok=True)
        (self.sites_dir / f"{host}.caddy").write_text(self.site_text(host, entry))

    # ------------------------------------------------------------------- LAN

    def publish(self, host):
        """Start the process that keeps the LAN name of ``host`` on the network."""
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        package_parent = str(Path(__file__).resolve().parents[1])
        with (self.logs_dir / f"{host}.lan.log").open("w") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "hostdev", "publish", lan_name(host)],
                stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
                env={**os.environ, "PYTHONPATH": package_parent})
        return process.pid

    def lan(self, host, on):
        """Put the LAN name of a running host on the network, or remove it."""
        instances = self.read_instances()
        entry = instances.get(host)
        if entry is None:
            return {"error": f"No instance {host!r}.", "hosts": sorted(instances)}
        if on and not self.lan_alive(entry):
            entry["lan_pid"] = self.publish(host)
        if not on:
            if self.lan_alive(entry):
                os.kill(entry["lan_pid"], signal.SIGTERM)
            entry["lan_pid"] = None
        self.write_site(host, entry)
        self.write_instances(instances)
        return {**self.describe(host, entry), "caddy_error": self.caddy_reload()}

    def ca(self):
        """Open the AirDrop panel with the root certificate of the local CA of Caddy."""
        root_ca = self.root_ca
        if not root_ca.exists():
            return {"error": f"{root_ca} does not exist: start one application first."}
        done = subprocess.run(["swift", str(AIRDROP_SCRIPT), str(root_ca)],
                              capture_output=True, text=True, check=False)
        return {"root_ca": str(root_ca), "shared": done.returncode == 0,
                "airdrop": (done.stdout + done.stderr).strip()[-500:], "steps": IPHONE_STEPS}

    # ---------------------------------------------------------- start / stop

    def started(self, process, port):
        """True when the application listens on ``port`` and still runs after ``settle_time``.

        Some servers open the port first and load the application after. A failure of
        that load stops the process a moment after the port listens.
        """
        deadline = time.monotonic() + START_TIMEOUT
        while not listening(port):
            if process.poll() is not None or time.monotonic() > deadline:
                return False
            time.sleep(0.5)
        settled = time.monotonic() + self.settle_time
        while time.monotonic() < settled:
            if process.poll() is not None:
                return False
            time.sleep(0.1)
        return listening(port)

    def start(self, cwd=".", name=None, instance=None, config=None, lan=False,
              command=None, port=None, path="/"):
        """Start one application. ``command`` with ``port`` replaces launch.json."""
        cwd = str(Path(cwd).resolve())
        if command:
            launch = {"runtimeExecutable": command[0], "runtimeArgs": command[1:],
                      "port": port, "path": path}
        else:
            launch = self.configuration(cwd, config)
        host = host_name(name or Path(cwd).name, instance)
        instances = self.read_instances()
        current = instances.get(host)
        if current and alive(current["pid"]):
            if lan and not self.lan_alive(current):
                return {**self.lan(host, True), "already_running": True}
            return {**self.describe(host, current), "already_running": True}
        chosen = self.free_port(instances)
        argv = command_line(launch, chosen)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        log = self.logs_dir / f"{host}.log"
        with log.open("w") as output:
            process = subprocess.Popen(argv, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                       env={**os.environ, "PORT": str(chosen)},
                                       start_new_session=True)
        if not self.started(process, chosen):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
            return {"error": "The application did not start.", "log": str(log),
                    "tail": log.read_text()[-1500:]}
        entry = {"port": chosen, "pid": process.pid, "cwd": cwd, "log": str(log),
                 "command": argv, "path": launch.get("path", "/"),
                 "lan_pid": self.publish(host) if lan else None}
        self.write_site(host, entry)
        instances[host] = entry
        self.write_instances(instances)
        return {**self.describe(host, entry), "caddy_error": self.caddy_reload()}

    def register(self, port, pid, cwd=".", name=None, instance=None, lan=False, path="/"):
        """Serve an application that the process ``pid`` started on ``port``.

        The entry has no ``command`` and no ``log``: hostdev did not start the process.
        """
        cwd = str(Path(cwd).resolve())
        host = host_name(name or Path(cwd).name, instance)
        instances = self.read_instances()
        current = instances.get(host)
        if current and current["pid"] != pid and alive(current["pid"]):
            return {"error": f"{host!r} is in use.", **self.describe(host, current)}
        if not listening(port):
            return {"error": f"No application listens on port {port}."}
        if current and self.lan_alive(current):
            os.kill(current["lan_pid"], signal.SIGTERM)
        entry = {"port": port, "pid": pid, "cwd": cwd, "log": None, "command": None,
                 "path": path, "lan_pid": self.publish(host) if lan else None}
        self.write_site(host, entry)
        instances[host] = entry
        self.write_instances(instances)
        return {**self.describe(host, entry), "caddy_error": self.caddy_reload()}

    def terminate(self, entry):
        """Stop the application of an entry. A registered process is not a group leader."""
        if not alive(entry["pid"]):
            return
        if entry["command"] is None:
            os.kill(entry["pid"], signal.SIGTERM)
        else:
            os.killpg(entry["pid"], signal.SIGTERM)

    def remove(self, host):
        """Remove a host: its entry, its site file and its LAN name. Returns the entry."""
        instances = self.read_instances()
        entry = instances.pop(host, None)
        if entry is None:
            return None
        if self.lan_alive(entry):
            os.kill(entry["lan_pid"], signal.SIGTERM)
        (self.sites_dir / f"{host}.caddy").unlink(missing_ok=True)
        self.write_instances(instances)
        return entry

    def stop(self, host):
        entry = self.remove(host)
        if entry is None:
            return {"error": f"No instance {host!r}.", "hosts": sorted(self.read_instances())}
        self.terminate(entry)
        return {"stopped": host, "caddy_error": self.caddy_reload()}

    def unregister(self, host):
        """Remove a host. The application continues to run."""
        if self.remove(host) is None:
            return {"error": f"No instance {host!r}.", "hosts": sorted(self.read_instances())}
        return {"unregistered": host, "caddy_error": self.caddy_reload()}

    def list(self):
        return [self.describe(host, entry) for host, entry in self.read_instances().items()]

    # ----------------------------------------------------------------- setup

    def pending_steps(self):
        """The setup steps that are not done, in the order to do them."""
        path = self.caddyfile
        steps = []
        if shutil.which("caddy") is None:
            steps.append("install_caddy")
        if not path.exists() or self.import_line not in path.read_text():
            steps.append("import_line")
        if not listening(CADDY_ADMIN_PORT):
            steps.append("start_service")
        return steps

    def check(self):
        """The state of the setup."""
        return {"caddy": shutil.which("caddy"), "caddyfile": str(self.caddyfile),
                "expected_import": self.import_line, "pending": self.pending_steps(),
                "trust": TRUST_COMMAND}

    def install_caddy(self):
        subprocess.run(["brew", "install", "caddy"], check=True)

    def add_import_line(self):
        """Add the import line to the Caddyfile, or create the Caddyfile with it."""
        path = self.caddyfile
        self.sites_dir.mkdir(parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        separator = "\n" if text and not text.endswith("\n") else ""
        path.write_text(text + separator + IMPORT_COMMENT + self.import_line + "\n")

    def start_service(self):
        subprocess.run(["brew", "services", "start", "caddy"], check=True)

    def setup_step(self, step):
        {"install_caddy": self.install_caddy, "import_line": self.add_import_line,
         "start_service": self.start_service}[step]()

    def setup(self):
        """Do each pending setup step. The user runs ``caddy trust`` after the first start."""
        done = self.pending_steps()
        for step in done:
            self.setup_step(step)
        reload_error = self.caddy_reload() if done and "start_service" not in done else None
        return {"done": done, "caddy_error": reload_error, "trust": TRUST_COMMAND}
