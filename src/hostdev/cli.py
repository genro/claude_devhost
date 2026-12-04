"""The command line of hostdev.

    hostdev                          the interactive menu
    hostdev [run] [--name NAME] [--instance INSTANCE] [--lan] [--port PORT] [--open]
            [--] COMMAND [ARG ...]   run COMMAND in the foreground and serve it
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

A first word that is not a command of hostdev starts the ``run`` form. The exit code of
``run`` is the exit code of COMMAND.

Each other command, but the menu and ``publish``, writes one JSON line. The exit code is 1 when
the JSON has an ``error`` key.
"""

import argparse
import json
import sys

from hostdev.core import HostDev
from hostdev.interactive import Menu
from hostdev.mdns import CnamePublisher, local_host_name
from hostdev.runner import Runner

COMMANDS = ("start", "register", "unregister", "stop", "lan", "list", "ca", "check", "setup",
            "publish", "-h", "--help")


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


def run_parser():
    result = argparse.ArgumentParser(
        prog="hostdev [run]", description="Run COMMAND in the foreground and serve it.")
    result.add_argument("--name", help="the name of the host; default: the name that "
                                       "COMMAND writes, or the name of the folder")
    result.add_argument("--instance", help="a label before the name of the host")
    result.add_argument("--lan", action="store_true", help="serve also on the local network")
    result.add_argument("--port", type=int, help="the port of COMMAND; default: the port "
                                                 "that COMMAND writes or listens on")
    result.add_argument("--open", action="store_true", help="open the browser")
    result.add_argument("command", nargs=argparse.REMAINDER, metavar="COMMAND")
    return result


def run_arguments(argv):
    """The options and the command of the ``run`` form."""
    args = run_parser().parse_args(argv[1:] if argv[0] == "run" else argv)
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not args.command:
        run_parser().error("COMMAND is missing.")
    return args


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
    if argv[0] not in COMMANDS:
        args = run_arguments(argv)
        return Runner(HostDev(), args.command, name=args.name, instance=args.instance,
                      lan=args.lan, port=args.port, open_browser=args.open).run()
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser().parse_args(argv[: argv.index("--")] if "--" in argv else argv)
    if args.command == "publish":
        error = CnamePublisher(args.alias, local_host_name()).run()
        sys.stderr.write(f"dns_sd error {error} for {args.alias}\n")
        return 1
    result = run(HostDev(), args, command)
    say(result)
    return 1 if isinstance(result, dict) and "error" in result else 0
