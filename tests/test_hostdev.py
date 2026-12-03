import json
import sys

import pytest
from conftest import LocalHostDev

from hostdev.core import PORT_RANGE, alive, listening


def test_configuration_reads_the_first_or_the_named_one(hostdev, project):
    assert hostdev.configuration(str(project))["name"] == "myapp"
    assert hostdev.configuration(str(project), "myapp")["port"] == 8000
    with pytest.raises(LookupError):
        hostdev.configuration(str(project), "other")


def test_configuration_needs_launch_json(hostdev, tmp_path):
    with pytest.raises(LookupError):
        hostdev.configuration(str(tmp_path))


def test_start_serves_the_application_and_writes_the_site(hostdev, project):
    result = hostdev.start(cwd=str(project))
    assert result["url"] == "https://my-app.localhost/app/"
    assert result["lan_url"] is None
    assert result["port"] in PORT_RANGE
    assert listening(result["port"])
    site = (hostdev.sites_dir / "my-app.localhost.caddy").read_text()
    assert site == ("my-app.localhost {\n\ttls internal\n"
                    f"\treverse_proxy 127.0.0.1:{result['port']}\n}}\n")
    assert json.loads(hostdev.instances_path.read_text())["my-app.localhost"]["pid"] == \
        result["pid"]


def test_start_of_a_running_host_returns_the_running_one(hostdev, project):
    first = hostdev.start(cwd=str(project))
    second = hostdev.start(cwd=str(project))
    assert second["already_running"] is True
    assert second["pid"] == first["pid"]


def test_two_instances_get_two_hosts_and_two_ports(hostdev, project):
    first = hostdev.start(cwd=str(project))
    second = hostdev.start(cwd=str(project), instance="v1")
    assert second["host"] == "v1.my-app.localhost"
    assert second["port"] != first["port"]


def test_start_with_a_command_needs_no_launch_json(hostdev, tmp_path, project):
    command = hostdev.configuration(str(project))
    result = hostdev.start(cwd=str(tmp_path), name="direct", port=8000, path="/x/",
                           command=[command["runtimeExecutable"], *command["runtimeArgs"]])
    assert result["url"] == "https://direct.localhost/x/"
    assert listening(result["port"])


def test_start_reports_an_application_that_does_not_start(hostdev, tmp_path):
    result = hostdev.start(cwd=str(tmp_path), name="broken", port=8000,
                           command=["sh", "-c", "echo no server; exit 3"])
    assert result["error"] == "The application did not start."
    assert "no server" in result["tail"]
    assert hostdev.read_instances() == {}


def test_start_reports_an_application_that_stops_after_the_port_listens(tmp_path):
    late = ("import socket, sys, time; s = socket.socket(); "
            "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); "
            "s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(); time.sleep(0.5); "
            "print('late failure'); sys.exit(3)")
    hostdev = LocalHostDev(state_dir=tmp_path / "state", caddyfile=tmp_path / "Caddyfile",
                           settle_time=2)
    result = hostdev.start(cwd=str(tmp_path), name="late", port=8000,
                           command=[sys.executable, "-c", late, "8000"])
    assert result["error"] == "The application did not start."
    assert "late failure" in result["tail"]
    assert hostdev.read_instances() == {}
    assert not (hostdev.sites_dir / "late.localhost.caddy").exists()


def test_start_with_lan_adds_the_lan_name_to_the_site(hostdev, project):
    result = hostdev.start(cwd=str(project), instance="v1", lan=True)
    assert result["lan_url"] == "https://v1-my-app.local/app/"
    site = (hostdev.sites_dir / "v1.my-app.localhost.caddy").read_text()
    assert site.startswith("v1.my-app.localhost, v1-my-app.local {\n")


def test_lan_on_and_off_for_a_running_host(hostdev, project):
    hostdev.start(cwd=str(project))
    on = hostdev.lan("my-app.localhost", True)
    lan_pid = hostdev.read_instances()["my-app.localhost"]["lan_pid"]
    assert on["lan_url"] == "https://my-app.local/app/"
    assert alive(lan_pid)
    off = hostdev.lan("my-app.localhost", False)
    assert off["lan_url"] is None
    assert hostdev.read_instances()["my-app.localhost"]["lan_pid"] is None
    assert (hostdev.sites_dir / "my-app.localhost.caddy").read_text().startswith(
        "my-app.localhost {\n")


def test_lan_of_an_unknown_host_is_an_error(hostdev):
    assert hostdev.lan("nothing.localhost", True)["error"] == "No instance 'nothing.localhost'."


def test_stop_ends_the_application_and_removes_the_site(hostdev, project):
    result = hostdev.start(cwd=str(project), lan=True)
    assert hostdev.stop("my-app.localhost") == {"stopped": "my-app.localhost",
                                                "caddy_error": None}
    assert not (hostdev.sites_dir / "my-app.localhost.caddy").exists()
    assert hostdev.read_instances() == {}
    assert hostdev.list() == []
    assert result["host"] == "my-app.localhost"


def test_stop_of_an_unknown_host_is_an_error(hostdev):
    assert hostdev.stop("nothing.localhost")["error"] == "No instance 'nothing.localhost'."


def test_add_import_line_creates_the_caddyfile(hostdev):
    hostdev.add_import_line()
    assert hostdev.import_line in hostdev.caddyfile.read_text()
    assert "import_line" not in hostdev.pending_steps()


def test_add_import_line_keeps_the_lines_that_are_there(hostdev):
    hostdev.caddyfile.write_text("example.localhost {\n\trespond ok\n}")
    hostdev.add_import_line()
    text = hostdev.caddyfile.read_text()
    assert text.startswith("example.localhost {\n\trespond ok\n}\n")
    assert text.endswith(hostdev.import_line + "\n")
