"""Fixtures: a HostDev on a temporary state folder, with Caddy and mDNS replaced.

Caddy and the mDNS responder are external services of the Mac. The tests replace only the
two methods that call them. Each application of the tests is a real process.
"""

import subprocess
import sys

import pytest

from hostdev.core import HostDev


class LocalHostDev(HostDev):
    """A HostDev that does not reload Caddy and does not publish on the real LAN."""

    def caddy_reload(self):
        return None

    def publish(self, host):
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        return process.pid


@pytest.fixture
def hostdev(tmp_path):
    caddyfile = tmp_path / "Caddyfile"
    instance = LocalHostDev(state_dir=tmp_path / "state", caddyfile=caddyfile, settle_time=0.3)
    yield instance
    for host in list(instance.read_instances()):
        instance.stop(host)


@pytest.fixture
def project(tmp_path, hostdev):
    """A project folder whose launch.json starts a real HTTP server."""
    folder = tmp_path / "My App"
    folder.mkdir()
    hostdev.write_launch(str(folder), "myapp",
                         [sys.executable, "-m", "http.server", "8000", "--bind", "127.0.0.1"],
                         8000, "/app/")
    return folder
