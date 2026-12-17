"""Protocol and value-range tests of the provided emulators (the devices under test)."""
import pytest

from ammeter_framework.testing.emulators import EmulatorStartupError
from Ammeters.base_ammeter import UNKNOWN_COMMAND_RESPONSE
from tests.conftest import COMMANDS, PHYSICAL_RANGES, raw_request

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("name", list(COMMANDS))
def test_emulator_returns_number_within_physical_range(emulator_manager, name):
    port = emulator_manager.start(name, 0)
    lo, hi = PHYSICAL_RANGES[name]
    for _ in range(30):
        value = float(raw_request(port, COMMANDS[name]).decode())
        assert lo <= value <= hi, f"{name}: {value} A outside [{lo}, {hi}]"


@pytest.mark.parametrize("name", list(COMMANDS))
def test_emulator_values_vary_between_requests(emulator_manager, name):
    port = emulator_manager.start(name, 0)
    values = {raw_request(port, COMMANDS[name]) for _ in range(5)}
    assert len(values) > 1


@pytest.mark.parametrize("payload", [b"MEASURE_GREENLEE", b"hello", b"MEASURE_ENTES -get_data"])
def test_unknown_command_gets_error_reply_not_a_hang(emulator_manager, payload):
    port = emulator_manager.start("greenlee", 0)
    assert raw_request(port, payload, timeout=2.0) == UNKNOWN_COMMAND_RESPONSE


def test_server_survives_client_that_disconnects_without_sending(emulator_manager):
    import socket
    port = emulator_manager.start("entes", 0)
    with socket.socket() as s:  # connect and leave immediately
        s.connect(("localhost", port))
    assert float(raw_request(port, COMMANDS["entes"]))


def test_trailing_newline_in_command_is_accepted(emulator_manager):
    port = emulator_manager.start("circutor", 0)
    assert float(raw_request(port, COMMANDS["circutor"] + b"\n"))


def test_port_already_in_use_is_reported_clearly(emulator_manager):
    port = emulator_manager.start("greenlee", 0)
    from ammeter_framework.testing.emulators import EmulatorManager
    with EmulatorManager() as other, pytest.raises(EmulatorStartupError, match="already in use"):
        other.start("entes", port)


def test_unregistered_emulator_name(emulator_manager):
    with pytest.raises(EmulatorStartupError, match="No emulator registered"):
        emulator_manager.start("fluke", 0)
