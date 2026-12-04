---
name: hostdev
description: Start a local development server and give its HTTPS link at <name>.localhost, with no port to remember, and a second link for the phones and computers of the local network (<name>.local). Use it when the user says "start it", "serve it", "give me the link", "stop it", "what is running", "open it on my phone", "put it on the LAN", or in Italian "avvialo", "avvia", "fammi il link", "dove lo apro", "fermalo", "ferma", "cosa gira", "aprilo sul telefono", "mettilo in rete", for any project, also with several instances (v1.myapp.localhost).
---

# hostdev — local servers at https://<name>.localhost and on the LAN

The launcher is `scripts/hostdev.py`, relative to the base directory of this skill. Run it
with `python3`. Below, `HOSTDEV` is `python3 <full path of scripts/hostdev.py>`. When the
`hostdev` command is installed, `hostdev` gives the same result.

Caddy is the HTTPS proxy. Each application gets a free port in 8100-8199 and the host
`<name>.localhost`, or `<instance>.<name>.localhost`. macOS resolves every `*.localhost`
name to localhost with no DNS setup. Each command writes one JSON line.

## Start ("start it", "avvialo")

1. Find the project folder: the working directory, or the folder the user names.
2. Check that `<folder>/.claude/launch.json` exists. When it does not exist, ask the user
   for the start command, the port in the command and the path to open. Write the file:
   ```json
   {
     "version": "0.0.1",
     "configurations": [
       {"name": "<name>", "runtimeExecutable": "<program>",
        "runtimeArgs": ["<arg>", "..."], "port": <port in the args>, "path": "/<page>/"}
     ]
   }
   ```
   The command replaces the argument equal to `port` with the chosen port. It also sets
   `PORT`. `path` is the page in the link; `/` when the application answers at the root.
   An application that needs environment variables starts with `env` as
   `runtimeExecutable`: `["MY_FLAG=YES", "op", "run", "--env-file", "keys.env", "--", ...]`.
3. The name is the folder name. Ask for a name only when the user wants another one. Ask
   for an instance only when the user says it (v1, a branch, a worktree): the instance is
   the first label of the host.
4. Run:
   ```bash
   HOSTDEV start --cwd <folder> [--name <name>] [--instance <instance>] [--config <configuration>] [--lan]
   ```
   Run it in the background when the start can take more than 2 minutes.
5. Read the JSON line. Give the user the `url` as a link, and the `lan_url` when it is not
   null. When `already_running` is true, say that it was already running. When `error` is
   present, show `tail` and the `log` path. When `caddy_error` is not null, the application
   runs on its port but the link does not work: show the error and run the setup check
   below.

A start with no `launch.json` is also possible. Give the command after `--` and its port:

```bash
HOSTDEV start --cwd <folder> --port 8000 --path /app/ -- uvicorn app:application --port 8000
```

## LAN ("open it on my phone", "mettilo in rete")

Add `--lan` to `start` only when the user asks for the phone or the local network. Each
device of the same network can then open the application.

- `HOSTDEV lan <host> on` puts a running host on the LAN. `HOSTDEV lan <host> off` removes it.
- The LAN name has one label: `v1.myapp.localhost` gives `https://v1-myapp.local/`.
- The name follows the Mac when the network changes. No address is in the record.

A phone accepts the certificate after one setup, once for each Mac:

1. Run `HOSTDEV ca` in the background. It opens the AirDrop panel on the Mac with the root
   certificate of the local CA of Caddy. The user selects the iPhone in the panel.
2. Give the user the `steps` of the JSON line. The user does them on the iPhone.

## Foreground form (for the user's terminal)

`hostdev [--name NAME] [--instance INSTANCE] [--lan] [--open] COMMAND` runs COMMAND in the
foreground of a terminal and serves it until COMMAND stops. It writes no JSON line. Give
this form to a user who wants the server in their own terminal. Use `start` when you start
the server yourself.

## Stop ("stop it", "fermalo")

Run `HOSTDEV list`, find the host, then `HOSTDEV stop <host>`. With more than one candidate,
ask which one.

## List ("what is running", "cosa gira")

`HOSTDEV list` gives host, url, lan_url, port, pid, alive and cwd.

## Setup (once per Mac)

`HOSTDEV check` gives the `pending` steps: `install_caddy`, `import_line`, `start_service`.
Each step changes the system. Tell the user the pending steps and ask before you continue.

1. `HOSTDEV setup` does each pending step: it installs Caddy with Homebrew, adds the import
   line to the Caddyfile of Homebrew and starts the Caddy service. It keeps the lines that
   are already in the Caddyfile.
2. Start one application: the first site makes the local CA of Caddy.
3. The user runs `caddy trust` in a terminal: it installs the local CA in the Keychain and
   macOS asks for the password.

## Rules

- Never start a second copy of a host that is alive: the command returns the running one.
- Never write secrets in `launch.json`: use 1Password references with `op run`.
- The state is in `~/.local/state/hostdev/` (instances.json, sites/, logs/). Do not edit
  it by hand. Use `stop`.
- hostdev runs on macOS only.
