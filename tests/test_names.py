import pytest

from hostdev.core import command_line, host_name, label, lan_name
from hostdev.mdns import wire


def test_label_keeps_letters_digits_and_hyphens():
    assert label("My App_2") == "my-app-2"


def test_label_rejects_a_text_with_no_letter_or_digit():
    with pytest.raises(ValueError):
        label("___")


def test_host_name_without_instance():
    assert host_name("My App") == "my-app.localhost"


def test_host_name_with_instance():
    assert host_name("myapp", "V1") == "v1.myapp.localhost"


def test_lan_name_has_one_label():
    assert lan_name("myapp.localhost") == "myapp.local"
    assert lan_name("v1.myapp.localhost") == "v1-myapp.local"


def test_command_line_replaces_only_the_port_argument():
    launch = {"runtimeExecutable": "env", "runtimeArgs": ["A=8000x", "app", "--port", "8000"],
              "port": 8000}
    assert command_line(launch, 8123) == ["env", "A=8000x", "app", "--port", "8123"]


def test_wire_format_of_a_name():
    assert wire("my-mac.local") == b"\x06my-mac\x05local\x00"
