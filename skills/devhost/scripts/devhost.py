"""Serve local applications at https://<name>.localhost through Caddy.

Commands:
    devhost.py start --cwd DIR [--name NAME] [--instance INSTANCE] [--config CONFIG]
    devhost.py stop HOST
    devhost.py list
    devhost.py check
    devhost.py setup

``start`` reads DIR/.claude/launch.json, chooses a free port in PORT_RANGE, starts the
command of the configuration with that port and writes one Caddy site file. The host is
``<instance>.<name>.localhost``, or ``<name>.localhost`` with no instance. The port of the
configuration is replaced in the arguments by the chosen port, and ``PORT`` is set in the
environment. Then Caddy reloads. The result is one JSON line with the URL.

State: STATE_DIR/instances.json (host: port, pid, cwd, log), STATE_DIR/sites/<host>.caddy,
STATE_DIR/logs/<host>.log. The main Caddyfile of Homebrew (``<brew prefix>/etc/Caddyfile``)
imports STATE_DIR/sites/*.caddy. ``setup`` adds that import line.
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

STATE_DIR = Path.home() / ".local" / "state" / "devhost"
SITES_DIR = STATE_DIR / "sites"
LOGS_DIR = STATE_DIR / "logs"
INSTANCES = STATE_DIR / "instances.json"
IMPORT_LINE = f"import {SITES_DIR}/*.caddy"
PORT_RANGE = range(8100, 8200)
START_TIMEOUT = 90  # seconds until the port must listen
SITE = "{host} {{\n\ttls internal\n\treverse_proxy 127.0.0.1:{port}\n}}\n"


def caddyfile():
    """The Caddyfile of the Homebrew service of Caddy."""
    prefix = subprocess.run(["brew", "--prefix"], capture_output=True, text=True, check=True)
    return Path(prefix.stdout.strip()) / "etc" / "Caddyfile"


def say(data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")


def read_instances():
    return json.loads(INSTANCES.read_text()) if INSTANCES.exists() else {}


def write_instances(instances):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    INSTANCES.write_text(json.dumps(instances, indent=1, ensure_ascii=False))


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def listening(port):
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def free_port(instances):
    used = {entry["port"] for entry in instances.values()}
    for port in PORT_RANGE:
        if port not in used and not listening(port):
            return port
    raise RuntimeError(f"No free port in {PORT_RANGE.start}-{PORT_RANGE.stop - 1}.")


def label(text):
    """A DNS label: lower case, letters, digits and hyphens."""
    result = "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
    if not result:
        raise ValueError(f"{text!r} gives an empty host name.")
    return result


def caddy_reload():
    """Reload Caddy with the main Caddyfile. Returns an error text, or None."""
    path = caddyfile()
    if not path.exists():
        return f"{path} does not exist: run the setup of the skill."
    done = subprocess.run(["caddy", "reload", "--config", str(path)],
                          capture_output=True, text=True, check=False)
    return done.stderr.strip()[-500:] if done.returncode else None


def configuration(cwd, name):
    launch = Path(cwd) / ".claude" / "launch.json"
    if not launch.exists():
        raise LookupError(f"{launch} does not exist.")
    configurations = json.loads(launch.read_text())["configurations"]
    if name is None:
        return configurations[0]
    for entry in configurations:
        if entry["name"] == name:
            return entry
    raise LookupError(f"No configuration {name!r} in {launch}.")


def start(args):
    cwd = str(Path(args.cwd).resolve())
    config = configuration(cwd, args.config)
    name = label(args.name or Path(cwd).name)
    host = f"{label(args.instance)}.{name}.localhost" if args.instance else f"{name}.localhost"
    url = f"https://{host}{config.get('path', '/')}"
    instances = read_instances()
    current = instances.get(host)
    if current and alive(current["pid"]):
        say({"url": url, "host": host, "port": current["port"], "pid": current["pid"],
             "log": current["log"], "already_running": True})
        return 0
    port = free_port(instances)
    command = [config["runtimeExecutable"],
               *(str(port) if str(arg) == str(config.get("port")) else arg
                 for arg in config.get("runtimeArgs", []))]
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log = LOGS_DIR / f"{host}.log"
    with log.open("w") as output:
        process = subprocess.Popen(command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                   env={**os.environ, "PORT": str(port)},
                                   start_new_session=True)
    deadline = time.monotonic() + START_TIMEOUT
    while not listening(port):
        if process.poll() is not None or time.monotonic() > deadline:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
            say({"error": "The application did not start.", "log": str(log),
                 "tail": log.read_text()[-1500:]})
            return 1
        time.sleep(0.5)
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    (SITES_DIR / f"{host}.caddy").write_text(SITE.format(host=host, port=port))
    instances[host] = {"port": port, "pid": process.pid, "cwd": cwd, "log": str(log),
                       "command": command}
    write_instances(instances)
    say({"url": url, "host": host, "port": port, "pid": process.pid, "log": str(log),
         "caddy_error": caddy_reload()})
    return 0


def stop(args):
    instances = read_instances()
    entry = instances.pop(args.host, None)
    if entry is None:
        say({"error": f"No instance {args.host!r}.", "hosts": sorted(instances)})
        return 1
    if alive(entry["pid"]):
        os.killpg(entry["pid"], signal.SIGTERM)
    (SITES_DIR / f"{args.host}.caddy").unlink(missing_ok=True)
    write_instances(instances)
    say({"stopped": args.host, "caddy_error": caddy_reload()})
    return 0


def list_instances(args):
    say([{"host": host, "url": f"https://{host}/", "port": entry["port"], "pid": entry["pid"],
          "alive": alive(entry["pid"]), "cwd": entry["cwd"]}
         for host, entry in read_instances().items()])
    return 0


def check(args):
    """The state of the setup: Caddy installed, the Caddyfile and its import line."""
    caddy = subprocess.run(["which", "caddy"], capture_output=True, text=True, check=False)
    path = caddyfile()
    say({"caddy": caddy.stdout.strip() or None, "caddyfile": str(path),
         "caddyfile_exists": path.exists(),
         "import_line": path.exists() and IMPORT_LINE in path.read_text(),
         "expected_import": IMPORT_LINE, "admin_api": listening(2019)})
    return 0


def setup(args):
    """Add the import line to the Caddyfile, or create the Caddyfile with it."""
    path = caddyfile()
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    text = path.read_text() if path.exists() else ""
    if IMPORT_LINE in text:
        say({"caddyfile": str(path), "changed": False})
        return 0
    comment = "# Local sites of devhost: one file per host, written by devhost.py.\n"
    path.write_text(text + ("\n" if text and not text.endswith("\n") else "") + comment
                    + IMPORT_LINE + "\n")
    say({"caddyfile": str(path), "changed": True, "caddy_error": caddy_reload()})
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="devhost")
    commands = parser.add_subparsers(dest="command", required=True)
    start_parser = commands.add_parser("start")
    start_parser.add_argument("--cwd", default=".")
    start_parser.add_argument("--name")
    start_parser.add_argument("--instance")
    start_parser.add_argument("--config")
    stop_parser = commands.add_parser("stop")
    stop_parser.add_argument("host")
    commands.add_parser("list")
    commands.add_parser("check")
    commands.add_parser("setup")
    args = parser.parse_args(argv)
    return {"start": start, "stop": stop, "list": list_instances, "check": check,
            "setup": setup}[
        args.command](args)


if __name__ == "__main__":
    sys.exit(main())
