# hostdev

Serve local development servers at `https://<name>.localhost`, and on the local network at
`https://<name>.local`.

Start a project and get a link such as `https://myapp.localhost/app/`. You never choose or
remember a port. Several instances of the same project get their own host:
`https://v1.myapp.localhost/`. With `--lan`, a phone on the same Wi-Fi opens
`https://myapp.local/app/`.

hostdev is a command for the terminal and a plugin for Claude Code.

Requirements: macOS, Homebrew, Python 3.9 or later.

## How it works

- The start command of a project is in its `.claude/launch.json`: `runtimeExecutable`,
  `runtimeArgs`, `port` and `path` (the page to open). You can also give the command on
  the command line.
- `hostdev start` chooses a free port in 8100-8199. It replaces the port of the command
  with the chosen port, sets `PORT` and starts the command.
- When the port listens, it writes one Caddy site file for the host and reloads Caddy.
  Caddy serves the host with a certificate of its local CA (`tls internal`).
- macOS resolves every `*.localhost` name to localhost. No DNS setup is necessary.
- A start of a host that is already running returns the running one.

### On the local network

- With `--lan`, the host gets a second name, `<name>.local`. An instance joins the name
  with a hyphen: `v1-myapp.local`.
- One process for each host publishes the name through mDNS (Bonjour), as an alias of the
  name of the Mac. The record holds no address: the name follows the Mac when the network
  changes.
- Each device of the same network can open the application. Use `--lan` only on a network
  that you trust.
- A phone accepts the certificate after you install the local CA of Caddy on it, once for
  each Mac. `hostdev ca` sends the certificate with AirDrop.

## Install

As a command:

```bash
uv tool install hostdev
```

`pipx install hostdev` gives the same result.

As a Claude Code plugin:

```bash
claude plugin marketplace add genro/hostdev
```

```bash
claude plugin install hostdev@hostdev
```

The plugin needs no other installation: it runs the package from its own folder.

## Setup, once for each Mac

```bash
hostdev setup
```

`setup` installs Caddy with Homebrew, adds one import line to the Caddyfile of Homebrew
and starts the Caddy service. Then start one application and run:

```bash
caddy trust
```

`caddy trust` installs the local CA in the Keychain. macOS asks for your password.

## Use from the terminal

`hostdev` with no argument opens a menu: start the project of the folder, put a host on
the LAN, stop a host, send the CA to the iPhone. On a new Mac the menu asks before each
setup step.

### Run a command in the foreground

Write `hostdev` before the command of your server:

```bash
hostdev --lan uvicorn app:application
```

- The server runs in your terminal: its output and Ctrl-C stay as they are.
- hostdev does not change the command and knows nothing about it.
- The host goes away when the server stops.

hostdev finds the name and the port in this order:

1. `--name` and `--port`, when you give them.
2. A line `Published <name> on port <port>` in the output of the server.
3. The name of the folder, and the TCP port that the server listens on.

The options go before the command: `--name NAME`, `--instance INSTANCE`, `--lan`,
`--port PORT`, `--open`. Use `hostdev run -- COMMAND` when the command has the name of a
command of hostdev.

A server can write the `Published` line to give its own name. `gnr web serve` of GenroPy
writes it:

```bash
hostdev --lan gnr web serve myinstance -p auto
```

### The other commands


```
hostdev [run] [--name NAME] [--instance INSTANCE] [--lan] [--port PORT] [--open] COMMAND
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
```

Each command, but `run`, writes one JSON line. An example with no `launch.json`:

```bash
hostdev start --lan --port 8000 -- uvicorn app:application --port 8000
```

`register` serves an application that you started yourself, on its port. `unregister`
removes the host and does not stop the application. A program can do the same with
`HostDev().register(port, pid, ...)` and `HostDev().unregister(host)`.

## Use from Claude

- "start it" / "avvialo" — start the project of the working directory.
- "start it as v1" — start an instance at `v1.<name>.localhost`.
- "open it on my phone" / "aprilo sul telefono" — put it on the LAN.
- "stop it" / "fermalo"
- "what is running" / "cosa gira"

## The iPhone, once for each Mac

1. Run `hostdev ca`. The AirDrop panel opens on the Mac. Select the iPhone.
2. On the iPhone: Settings > Profile Downloaded > Install.
3. On the iPhone: Settings > General > About > Certificate Trust Settings. Enable
   "Caddy Local Authority".

After that, each `https://<name>.local` host of that Mac is valid on the iPhone.

## Example launch.json

```json
{
  "version": "0.0.1",
  "configurations": [
    {
      "name": "myapp",
      "runtimeExecutable": "env",
      "runtimeArgs": ["DEBUG=1", "op", "run", "--env-file", "keys.env", "--",
                      ".venv/bin/python", "-m", "myapp", "--port", "8000"],
      "port": 8000,
      "path": "/app/"
    }
  ]
}
```

## Files written on your Mac

- `<brew prefix>/etc/Caddyfile`: one import line.
- `~/.local/state/hostdev/`: `instances.json`, `sites/<host>.caddy`, `logs/<host>.log`.
- `<project>/.claude/launch.json`: only when the menu asks you for the start command.

## Development

```bash
uv run --group dev pytest
```

The tests start real processes. They do not reload Caddy and do not publish names on the
network.

## License

Apache-2.0
