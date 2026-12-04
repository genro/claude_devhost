import sys

from conftest import LocalHostDev

from hostdev.cli import run_arguments
from hostdev.runner import Runner

SERVER = ("import http.server, sys, threading, time; port = int(sys.argv[1]); "
          "server = http.server.HTTPServer(('127.0.0.1', port), "
          "http.server.SimpleHTTPRequestHandler); "
          "print(sys.argv[2].format(port=port), flush=True); "
          "threading.Thread(target=server.serve_forever, daemon=True).start(); "
          "time.sleep(float(sys.argv[3])); sys.exit(int(sys.argv[4]))")


class RecordingHostDev(LocalHostDev):
    """A LocalHostDev that keeps the result of each register."""

    def register(self, *args, **kwargs):
        result = super().register(*args, **kwargs)
        self.results = [*getattr(self, "results", []), result]
        return result


def recording(tmp_path):
    return RecordingHostDev(state_dir=tmp_path / "state", caddyfile=tmp_path / "Caddyfile")


def server(port, line, seconds, code=0):
    return [sys.executable, "-c", SERVER, str(port), line, str(seconds), str(code)]


def test_run_takes_the_name_and_the_port_from_the_published_line(tmp_path, capfd):
    hostdev = recording(tmp_path)
    runner = Runner(hostdev, server(8294, "Published my_site on port {port}", 1.5),
                    cwd=str(tmp_path), instance="v1", lan=True)
    assert runner.run() == 0
    assert [(result["host"], result["port"]) for result in hostdev.results] == \
        [("v1.my-site.localhost", 8294)]
    assert hostdev.results[0]["lan_url"] == "https://v1-my-site.local/"
    assert hostdev.read_instances() == {}
    assert not (hostdev.sites_dir / "v1.my-site.localhost.caddy").exists()
    captured = capfd.readouterr()
    assert "Published my_site on port 8294" in captured.out
    assert "hostdev: https://v1.my-site.localhost/ serves port 8294" in captured.err


def test_run_with_a_name_keeps_that_name(tmp_path):
    hostdev = recording(tmp_path)
    runner = Runner(hostdev, server(8295, "Published my_site on port {port}", 1.5),
                    cwd=str(tmp_path), name="other")
    assert runner.run() == 0
    assert hostdev.results[0]["host"] == "other.localhost"


def test_run_finds_the_port_of_a_command_that_writes_no_line(tmp_path):
    hostdev = recording(tmp_path)
    folder = tmp_path / "My App"
    folder.mkdir()
    runner = Runner(hostdev, server(8296, "ready", 2.5), cwd=str(folder), line_grace=0.3)
    assert runner.run() == 0
    assert [(result["host"], result["port"]) for result in hostdev.results] == \
        [("my-app.localhost", 8296)]


def test_run_gives_the_exit_code_of_the_command(tmp_path):
    hostdev = recording(tmp_path)
    assert Runner(hostdev, ["sh", "-c", "echo stop; exit 3"], cwd=str(tmp_path)).run() == 3
    assert not hasattr(hostdev, "results")


def test_run_of_a_command_that_does_not_exist_gives_127(tmp_path, capfd):
    assert Runner(recording(tmp_path), ["hostdev-no-such-command"], cwd=str(tmp_path)).run() == 127
    assert "hostdev-no-such-command" in capfd.readouterr().out


def test_run_stops_the_command_when_the_host_is_in_use(hostdev, project, tmp_path):
    hostdev.start(cwd=str(project))
    runner = Runner(hostdev, server(8297, "Published my-app on port {port}", 30),
                    cwd=str(tmp_path))
    assert runner.run() == 1
    assert runner.host is None


def test_run_arguments_split_the_options_and_the_command():
    args = run_arguments(["--lan", "--name", "x", "gnr", "web", "serve", "x", "-p", "auto"])
    assert (args.lan, args.name, args.port) == (True, "x", None)
    assert args.command == ["gnr", "web", "serve", "x", "-p", "auto"]
    assert run_arguments(["run", "--port", "8000", "--", "list", "--lan"]).command == \
        ["list", "--lan"]
    assert run_arguments(["npm", "run", "dev"]).command == ["npm", "run", "dev"]
