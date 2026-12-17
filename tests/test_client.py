import socket

import pytest

from ammeter_framework.testing.ammeter_client import (
    AmmeterClient,
    AmmeterConnectionError,
    AmmeterSpec,
    AmmeterTimeoutError,
    InvalidResponseError,
    MeasurementError,
)
from tests.conftest import COMMANDS


def make_client(port, **kw):
    return AmmeterClient(AmmeterSpec("dut", port, b"CMD"), **kw)


@pytest.mark.parametrize("raw, expected", [(b"1.5", 1.5), (b" 0.25\n", 0.25), (b"1e-3", 0.001)],
                         ids=["plain", "whitespace", "exponent"])
@pytest.mark.unit
def test_parse_valid(raw, expected):
    assert make_client(1).parse_response(raw) == expected


@pytest.mark.parametrize("raw", [b"", b"abc", b"nan", b"inf", b"-inf", b"\x00\xff"],
                         ids=["empty", "text", "nan", "inf", "minus-inf", "binary"])
@pytest.mark.unit
def test_parse_invalid(raw):
    with pytest.raises(InvalidResponseError):
        make_client(1).parse_response(raw)


@pytest.mark.integration
def test_connection_refused():
    with socket.socket() as s:  # grab a free port, then release it so nothing listens there
        s.bind(("localhost", 0))
        port = s.getsockname()[1]
    # Windows reports "refused" only after ~2 s of SYN retries, so the timeout must exceed that
    with pytest.raises(AmmeterConnectionError):
        make_client(port, timeout_s=5.0, retries=0).measure()


@pytest.mark.integration
def test_timeout_on_silent_device(silent_server):
    with pytest.raises(AmmeterTimeoutError):
        make_client(silent_server, timeout_s=0.2, retries=0).measure()


@pytest.mark.unit
def test_retries_then_succeeds(monkeypatch):
    client = make_client(1, retries=2, retry_delay_s=0)
    outcomes = [InvalidResponseError("x"), AmmeterTimeoutError("y"), 3.3]

    def fake():
        o = outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o

    monkeypatch.setattr(client, "_measure_once", fake)
    assert client.measure() == 3.3


@pytest.mark.unit
def test_retries_exhausted_raises_last_error(monkeypatch):
    client = make_client(1, retries=1, retry_delay_s=0)
    calls = []

    def fake():
        calls.append(1)
        raise AmmeterTimeoutError(f"attempt {len(calls)}")

    monkeypatch.setattr(client, "_measure_once", fake)
    with pytest.raises(MeasurementError, match="attempt 2"):
        client.measure()
    assert len(calls) == 2


@pytest.mark.unit
def test_spec_from_config_encodes_command():
    spec = AmmeterSpec.from_config("entes", {"port": 5001, "command": "MEASURE_ENTES -get_data",
                                             "expected_range_a": [5, 200]})
    assert spec.command == COMMANDS["entes"] and spec.expected_range_a == (5.0, 200.0)


@pytest.mark.integration
def test_real_emulator_roundtrip(emulator_manager):
    port = emulator_manager.start("greenlee", 0)
    client = AmmeterClient(AmmeterSpec("greenlee", port, COMMANDS["greenlee"]))
    assert client.measure() > 0
