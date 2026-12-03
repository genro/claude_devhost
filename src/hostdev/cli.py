"""The command line of hostdev.

    hostdev                          the interactive menu
    hostdev start [--cwd DIR] [--name NAME] [--instance INSTANCE] [--config CONFIG] [--lan]
    hostdev start [...] --port PORT [--path PATH] -- COMMAND [ARG ...]
    hostdev register --port PORT --pid PID [--cwd DIR] [--name NAME] [--instance INSTANCE]
                     [--lan] [--path PATH]
    hostdev unregister HOST
    hostdev stop HOST
    hostdev lan HOST on|off
    hostdev list
    hostdev ca
    hostdev check
    hostdev setup
    hostdev publish ALIAS            internal: keep ALIAS.local on the LAN

Each command, but the menu and ``publish``, writes one JSON line. The exit code is 1 when
the JSON has an ``error`` key.
"""

import argparse
import json
import sys

from hostdev.core import HostDev
from hostdev.interactive import Menu
from hostdev.mdns import CnamePublisher, local_host_name


def say(data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")


def parser():
    result = argparse.ArgumentParser(prog="hostdev")
    commands = result.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("--cwd", default=".")
    start.add_argument("--name")
    start.add_argument("--instance")
    start.add_argument("--config")
    start.add_argument("--lan", action="store_true")
    start.add_argument("--port", type=int)
    start.add_argument("--path", default="/")
    register = commands.add_parser("register")
    register.add_argument("--port", type=int, required=True)
    register.add_argument("--pid", type=int, required=True)
    register.add_argument("--cwd", default=".")
    register.add_argument("--name")
    register.add_argument("--instance")
    register.add_argument("--lan", action="store_true")
    register.add_argument("--path", default="/")
    for name in ("stop", "unregister"):
        commands.add_parser(name).add_argument("host")
    lan = commands.add_parser("lan")
    lan.add_argument("host")
    lan.add_argument("state", choices=["on", "off"])
    publish = commands.add_parser("publish")
    publish.add_argument("alias")
    for name in ("list", "ca", "check", "setup"):
        commands.add_parser(name)
    return result


def run(hostdev, args, command):
    """The result of one command, as JSON data."""
    if args.command == "start":
        if command and args.port is None:
            return {"error": "A command after `--` needs --port: the port in the command."}
        return hostdev.start(cwd=args.cwd, name=args.name, instance=args.instance,
                             config=args.config, lan=args.lan, command=command,
                             port=args.port, path=args.path)
    if args.command == "register":
        return hostdev.register(args.port, args.pid, cwd=args.cwd, name=args.name,
                                instance=args.instance, lan=args.lan, path=args.path)
    if args.command == "stop":
        return hostdev.stop(args.host)
    if args.command == "unregister":
        return hostdev.unregister(args.host)
    if args.command == "lan":
        return hostdev.lan(args.host, args.state == "on")
    return {"list": hostdev.list, "ca": hostdev.ca, "check": hostdev.check,
            "setup": hostdev.setup}[args.command]()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if sys.platform != "darwin":
        sys.stderr.write("hostdev runs on macOS only.\n")
        return 2
    if not argv:
        return Menu(HostDev()).run()
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser().parse_args(argv[: argv.index("--")] if "--" in argv else argv)
    if args.command == "publish":
        error = CnamePublisher(args.alias, local_host_name()).run()
        sys.stderr.write(f"dns_sd error {error} for {args.alias}\n")
        return 1
    result = run(HostDev(), args, command)
    say(result)
    return 1 if isinstance(result, dict) and "error" in result else 0
