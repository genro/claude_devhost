# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.0] - 2026-12-04

### Added

- `hostdev COMMAND` runs a command in the foreground and serves it. The form
  `hostdev run -- COMMAND` does the same. The options are `--name`, `--instance`, `--lan`,
  `--port` and `--open`.
- hostdev reads the name and the port from a line `Published <name> on port <port>` in the
  output of the command. Without that line, it uses the name of the folder and the TCP
  port that the command listens on.

## [0.3.0] - 2026-12-03

### Added

- `register` serves an application that another process started, on the port of that
  process. `unregister` removes the host and does not stop the application. The two are
  commands and methods of `HostDev`.

## [0.2.1] - 2026-12-03

### Fixed

- `start` gives an error when the application stops in the 3 seconds after its port
  listens. Before, it gave the link and Caddy answered 502.

### Changed

- A `start` that succeeds takes 3 seconds more.

## [0.2.0] - 2026-12-03

### Changed

- **Breaking:** the name is `hostdev`, no longer `devhost`: the command, the plugin and the
  skill. Install the plugin again as `hostdev@hostdev`.
- **Breaking:** the state folder is `~/.local/state/hostdev/`. Stop each application with
  the old version before the upgrade, then run `hostdev setup`: it adds the new import
  line to the Caddyfile. Remove the old import line of `devhost` by hand.
- **Breaking:** the script `skills/devhost/scripts/devhost.py` is removed. The launcher of
  the plugin is `skills/hostdev/scripts/hostdev.py`.
- `setup` does each pending step: it installs Caddy, adds the import line and starts the
  Caddy service.
- `check` gives the `pending` steps in place of one flag for each step.
- `list` gives `lan_url` and `log` for each host, and the `url` has the path of the page.

### Added

- `hostdev` is a Python package with the `hostdev` command.
- `start --lan` and `lan HOST on|off`: a second name `<name>.local` for the devices of the
  local network, published through mDNS.
- `ca`: send the root certificate of the local CA of Caddy to an iPhone with AirDrop.
- `start --port PORT -- COMMAND`: start a command with no `launch.json`.
- `hostdev` with no argument: an interactive menu.

## [0.1.0]

### Added

- `start`, `stop`, `list`, `check` and `setup` for local servers at
  `https://<name>.localhost` through Caddy.
