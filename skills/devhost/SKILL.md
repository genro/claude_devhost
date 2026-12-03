---
name: devhost
description: Start a local development server and give its HTTPS link at <name>.localhost, with no port to remember. Use it when the user says "start it", "serve it", "give me the link", "stop it", "what is running", or in Italian "avvialo", "avvia", "fammi il link", "dove lo apro", "fermalo", "ferma", "cosa gira", for any project, also with several instances (v1.myapp.localhost).
---

# devhost — local servers at https://<name>.localhost

The script is `scripts/devhost.py`, relative to the base directory of this skill. Run it
with `python3`. Below, `DEVHOST` is its full path.

Caddy is the HTTPS proxy. Each application gets a free port in 8100-8199 and the host
`<name>.localhost`, or `<instance>.<name>.localhost`. macOS resolves every `*.localhost`
name to localhost with no DNS setup.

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
   The script replaces the argument equal to `port` with the chosen port. It also sets
   `PORT`. `path` is the page in the link; `/` when the application answers at the root.
   An application that needs environment variables starts with `env` as
   `runtimeExecutable`: `["MY_FLAG=YES", "op", "run", "--env-file", "keys.env", "--", ...]`.
3. The name is the folder name. Ask for a name only when the user wants another one. Ask
   for an instance only when the user says it (v1, a branch, a worktree): the instance is
   the first label of the host.
4. Run:
   ```bash
   python3 DEVHOST start --cwd <folder> [--name <name>] [--instance <instance>] [--config <configuration>]
   ```
   Run it in the background when the start can take more than 2 minutes.
5. Read the JSON line. Give the user the `url` as a link. When `already_running` is true,
   say that it was already running. When `error` is present, show `tail` and the `log`
   path. When `caddy_error` is not null, the application runs on its port but the link
   does not work: show the error and run the setup check below.

## Stop ("stop it", "fermalo")

Run `python3 DEVHOST list`, find the host, then `python3 DEVHOST stop <host>`. With more
than one candidate, ask which one.

## List ("what is running", "cosa gira")

`python3 DEVHOST list` gives host, url, port, pid and alive.

## Setup (once per Mac)

`python3 DEVHOST check` shows what is missing. Each step changes the system: ask the user
before each one.

1. `brew install caddy`.
2. `python3 DEVHOST setup`: it adds the import line to the Caddyfile of Homebrew, or
   creates the file. It keeps the lines that are already there.
3. `brew services start caddy`.
4. Start one application: the first site makes the local CA of Caddy.
5. The user runs `caddy trust` in a terminal: it installs the local CA in the Keychain and
   macOS asks for the password.

## Rules

- Never start a second copy of a host that is alive: the script returns the running one.
- Never write secrets in `launch.json`: use 1Password references with `op run`.
- The state is in `~/.local/state/devhost/` (instances.json, sites/, logs/). Do not edit
  it by hand. Use `stop`.
