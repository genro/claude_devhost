# devhost

Serve local development servers at `https://<name>.localhost`, driven from Claude Code.

Say "start it" in a project and Claude gives you a link such as
`https://myapp.localhost/app/`. You never choose or remember a port. Several
instances of the same project get their own host: `https://v1.myapp.localhost/`.

## How it works

- The start command of a project is in its `.claude/launch.json`: `runtimeExecutable`,
  `runtimeArgs`, `port` and `path` (the page to open).
- `devhost.py start` chooses a free port in 8100-8199. It replaces the port of
  `launch.json` in the arguments, sets `PORT` and starts the command.
- When the port listens, it writes one Caddy site file for the host and reloads Caddy.
  Caddy serves the host with a certificate of its local CA (`tls internal`).
- macOS resolves every `*.localhost` name to localhost. No DNS setup is necessary.
- A start of a host that is already running returns the running one.

Requirements: macOS, Homebrew, Python 3.

## Install

```bash
claude plugin marketplace add genro/claude_devhost
```

```bash
claude plugin install devhost@devhost
```

Then ask Claude: "set up devhost". Claude installs Caddy, adds the import line to the
Caddyfile of Homebrew and starts the Caddy service. It asks before each step. At the end
you run `caddy trust` in a terminal: macOS asks for your password.

## Use from Claude

- "start it" / "avvialo" — start the project of the working directory.
- "start it as v1" — start an instance at `v1.<name>.localhost`.
- "stop it" / "fermalo"
- "what is running" / "cosa gira"

## Use from the terminal

The commands are in `skills/devhost/scripts/devhost.py`:

```
devhost.py start --cwd DIR [--name NAME] [--instance INSTANCE] [--config CONFIG]
devhost.py stop HOST
devhost.py list
devhost.py check
devhost.py setup
```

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
- `~/.local/state/devhost/`: `instances.json`, `sites/<host>.caddy`, `logs/<host>.log`.

## License

Apache-2.0
