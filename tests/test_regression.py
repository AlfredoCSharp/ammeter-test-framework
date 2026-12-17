"""
Regression tests: one per bug fixed in the provided code.

Each test guards a row of docs/DESIGN.md section 1 ("Fixes to the provided
code" / "Found while testing"). The docstring says which bug it guards and why
the ORIGINAL code would have failed it. Everything runs on ephemeral ports with
short timeouts.
"""
import importlib
import logging
import re
import socket
import threading
import time
import types
from pathlib import Path

import pytest

import main as main_demo
from ammeter_framework.testing import ammeter_client
from ammeter_framework.testing.ammeter_client import AmmeterClient, AmmeterSpec
from ammeter_framework.testing.emulators import port_is_listening
from ammeter_framework.testing.test_framework import AmmeterTestFramework
from ammeter_framework.utils.config import ConfigError, load_config
from ammeter_framework.utils.logger import TestLogger
from Ammeters.base_ammeter import UNKNOWN_COMMAND_RESPONSE
from Ammeters.Circutor_Ammeter import CircutorAmmeter
from Ammeters.client import request_current_from_ammeter
from Ammeters.Entes_Ammeter import EntesAmmeter
from Ammeters.Greenlee_Ammeter import GreenleeAmmeter
from tests.conftest import COMMANDS, ROOT, ephemeral_overrides, raw_request

EMULATOR_CLASSES = {"greenlee": GreenleeAmmeter, "entes": EntesAmmeter, "circutor": CircutorAmmeter}


# ---------------------------------------------------------------- 1 ports
@pytest.mark.regression
@pytest.mark.unit
def test_regression_main_ports_match_readme():
    """Fix 1: main.py started emulators on 5001-5003; the README/config say 5000-5002."""
    ports = [port for _, port, _ in main_demo.AMMETERS]
    assert ports == [5000, 5001, 5002]
    cfg = load_config(ROOT / "config" / "config.yaml")
    assert ports == [cfg["ammeters"][n]["port"] for n in ("greenlee", "entes", "circutor")]


# ------------------------------------------------------------- 2 commands
@pytest.mark.regression
@pytest.mark.unit
def test_regression_main_sends_full_commands():
    """Fix 2: main.py sent b'MEASURE_GREENLEE' etc.; the emulators only answer the full command."""
    for cls, _, command in main_demo.AMMETERS:
        assert command == cls(0).get_current_command
        assert b"-get_" in command


@pytest.mark.parametrize("name", list(COMMANDS))
@pytest.mark.regression
@pytest.mark.integration
def test_regression_short_command_is_rejected_full_command_works(emulator_manager, name):
    """Fix 2: the short command (as sent by the original main.py) must not yield a reading."""
    port = emulator_manager.start(name, 0)
    short = COMMANDS[name].split()[0]
    assert raw_request(port, short) == UNKNOWN_COMMAND_RESPONSE
    assert float(raw_request(port, COMMANDS[name])) > 0


# ------------------------------------------------------- 3 CIRCUTOR command
@pytest.mark.regression
@pytest.mark.integration
def test_regression_circutor_command_matches_readme(emulator_manager):
    """Fix 3: CIRCUTOR expected '... -get_measurement -current', contradicting the README."""
    assert CircutorAmmeter(0).get_current_command == b"MEASURE_CIRCUTOR -get_measurement"
    port = emulator_manager.start("circutor", 0)
    assert float(raw_request(port, b"MEASURE_CIRCUTOR -get_measurement")) > 0
    assert raw_request(port, b"MEASURE_CIRCUTOR -get_measurement -current") == UNKNOWN_COMMAND_RESPONSE


# --------------------------------------------- 4 unknown command: no hang
@pytest.mark.regression
@pytest.mark.integration
def test_regression_unknown_command_gets_reply_and_client_does_not_hang(emulator_manager):
    """Fix 4: on a bad command the server sent nothing, so a client without timeout blocked forever."""
    port = emulator_manager.start("greenlee", 0)
    started = time.perf_counter()
    reply = raw_request(port, b"MEASURE_GREENLEE", timeout=2.0)  # the original: socket.timeout after 2 s
    assert reply == UNKNOWN_COMMAND_RESPONSE
    assert time.perf_counter() - started < 1.0
    # the legacy-style client returns None for the error text instead of crashing or hanging
    assert request_current_from_ammeter(port, b"typo", timeout=2.0) is None


@pytest.mark.regression
@pytest.mark.integration
def test_regression_clients_time_out_on_silent_device(silent_server):
    """Fix 4: the original client had no timeout and would block forever on a silent device."""
    started = time.perf_counter()
    with pytest.raises(socket.timeout):
        request_current_from_ammeter(silent_server, b"x", timeout=0.2)
    with pytest.raises(ammeter_client.AmmeterTimeoutError):
        AmmeterClient(AmmeterSpec("dut", silent_server, b"x"), timeout_s=0.2, retries=0).measure()
    assert time.perf_counter() - started < 2.0


# ------------------------------------------- 5 one bad client / exception
@pytest.mark.regression
@pytest.mark.integration
def test_regression_server_survives_exception_in_request_handler(emulator_manager):
    """Fix 5: an exception while serving one client killed the server thread; later clients got nothing."""
    port = emulator_manager.start("entes", 0)
    emulator = emulator_manager.emulators["entes"]
    original = emulator.handle_request
    calls = []

    def flaky(data):
        calls.append(data)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return original(data)

    emulator.handle_request = flaky
    with pytest.raises((OSError, ValueError)):  # first client: connection closed with no reply
        float(raw_request(port, COMMANDS["entes"]))
    assert float(raw_request(port, COMMANDS["entes"])) > 0  # server is still alive


@pytest.mark.regression
@pytest.mark.integration
def test_regression_server_survives_connection_reset(emulator_manager):
    """Fix 5: a client that resets the connection must not take the device down."""
    port = emulator_manager.start("greenlee", 0)
    with socket.socket() as s:
        s.connect(("localhost", port))
        s.sendall(COMMANDS["greenlee"])
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")  # RST on close
    assert float(raw_request(port, COMMANDS["greenlee"])) > 0


# ---------------------------------------- 6 lifecycle: ready/stop/port 0
@pytest.mark.regression
@pytest.mark.integration
def test_regression_emulator_signals_ready_without_fixed_sleep():
    """Fix 6: start-up was awaited with time.sleep(5); now a `ready` event fires in milliseconds."""
    started = time.perf_counter()
    emulator = GreenleeAmmeter(0)
    threading.Thread(target=emulator.start_server, daemon=True).start()
    assert emulator.ready.wait(2.0)
    assert time.perf_counter() - started < 1.0
    assert emulator.startup_error is None and emulator.port != 0  # port 0 resolved to a real port
    emulator.stop()


@pytest.mark.regression
@pytest.mark.integration
def test_regression_emulator_can_be_stopped():
    """Fix 6: the original had no way to stop a server; stop() must free the port."""
    emulator = EntesAmmeter(0)
    thread = threading.Thread(target=emulator.start_server, daemon=True)
    thread.start()
    assert emulator.ready.wait(2.0)
    assert port_is_listening("localhost", emulator.port)
    emulator.stop()
    thread.join(2.0)
    assert not thread.is_alive()
    assert not port_is_listening("localhost", emulator.port)


@pytest.mark.regression
@pytest.mark.integration
def test_regression_startup_failure_is_recorded_not_a_silent_hang():
    """Fix 6: a bind failure (port taken) is recorded in startup_error and `ready` is still set."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
        blocker.bind(("localhost", 0))
        blocker.listen()
        taken = blocker.getsockname()[1]
        emulator = CircutorAmmeter(taken)
        with pytest.raises(OSError):  # on Windows this also proves SO_REUSEADDR is not used to "steal" the port
            emulator.start_server()
        assert emulator.ready.is_set()
        assert isinstance(emulator.startup_error, OSError)


# ------------------------------------------------------ 7 legacy client
@pytest.mark.regression
@pytest.mark.integration
def test_regression_legacy_client_returns_value_and_none_on_bad_reply(emulator_manager, capsys):
    """Fix 7: client.py only printed and returned nothing; now it returns float, or None for bad replies."""
    port = emulator_manager.start("greenlee", 0)
    value = request_current_from_ammeter(port, COMMANDS["greenlee"])
    assert isinstance(value, float) and value > 0
    assert request_current_from_ammeter(port, b"garbage") is None  # non-numeric reply, no ValueError
    capsys.readouterr()


# ------------------------------------------------------------- 8 logger
@pytest.mark.regression
@pytest.mark.unit
def test_regression_logger_actually_writes_to_file(tmp_path):
    """Fix 8: TestLogger built a log path but attached no handler, so nothing was ever written."""
    log = TestLogger("regression", log_dir=str(tmp_path))
    log.info("hello from info")  # also hidden by the original WARNING default level
    log.close()
    text = Path(log.log_file).read_text(encoding="utf-8")
    assert "hello from info" in text


# ----------------------------------------------- 9 framework stub / import
@pytest.mark.regression
@pytest.mark.integration
def test_regression_framework_imports_and_run_test_returns_a_result(framework):
    """Fix 9: test_framework.py raised NameError on import (Dict) and run_test was an empty stub."""
    module = importlib.import_module("ammeter_framework.testing.test_framework")
    assert hasattr(module, "AmmeterTestFramework")
    record = framework.run_test("greenlee")
    assert record is not None and record["verdict"]["status"] in {"PASS", "FAIL"}


# ------------------------------------------------------ 10 example script
@pytest.mark.regression
@pytest.mark.integration
def test_regression_example_script_passes_ammeter_type_and_prints_results(tmp_path, monkeypatch, capsys):
    """Fix 10: examples/run_tests.py called run_test() without the ammeter type and printed nothing."""
    from examples import run_tests as example

    class FastFramework(AmmeterTestFramework):
        def __init__(self, path):
            super().__init__(path, ephemeral_overrides(tmp_path))

        def run_test(self, ammeter_type, **kw):
            kw["sampling_frequency_hz"] = 500  # keep the test fast
            return super().run_test(ammeter_type, **kw)

    monkeypatch.setattr(example, "AmmeterTestFramework", FastFramework)
    example.main()
    out = capsys.readouterr().out
    for name in ("greenlee", "entes", "circutor"):
        assert f"Results for {name}: PASS" in out


# ---------------------------------------------------- 11 print -> logging
@pytest.mark.regression
@pytest.mark.integration
def test_regression_emulators_log_instead_of_print(emulator_manager, capsys, caplog):
    """Fix 11: emulators print()ed on every request, flooding stdout; now they use logging (DEBUG)."""
    with caplog.at_level(logging.DEBUG, logger="Ammeters"):  # the CLI test may raise this logger to WARNING
        for name in COMMANDS:
            port = emulator_manager.start(name, 0)
            raw_request(port, COMMANDS[name])
    assert capsys.readouterr().out == ""
    assert any(r.levelno == logging.DEBUG for r in caplog.records)


# ------------------------------------------------------ 12 requirements
@pytest.mark.regression
@pytest.mark.unit
def test_regression_requirements_have_no_unused_heavy_libraries():
    """Fix 12: requirements.txt listed numpy/scipy/pandas/seaborn, none used (spec: minimise dependencies)."""
    names = {re.split(r"[<>=\s#]", line.strip(), maxsplit=1)[0].lower()
             for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.strip().startswith("#")}
    assert "pyyaml" in names
    assert not names & {"numpy", "scipy", "pandas", "seaborn"}


# --------------------------------------------- found while testing: IPv4
@pytest.mark.regression
@pytest.mark.integration
def test_regression_client_opens_ipv4_socket(emulator_manager, monkeypatch):
    """IPv6 delay: create_connection('localhost') tried ::1 first (~2 s per request on Windows); client must use AF_INET."""
    port = emulator_manager.start("greenlee", 0)
    families = []
    real_socket = socket.socket

    def spy(family=socket.AF_INET, *args, **kwargs):
        families.append(family)
        return real_socket(family, *args, **kwargs)

    fake_module = types.SimpleNamespace(socket=spy, timeout=socket.timeout,
                                        AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    monkeypatch.setattr(ammeter_client, "socket", fake_module)
    started = time.perf_counter()
    AmmeterClient(AmmeterSpec("greenlee", port, COMMANDS["greenlee"]), retries=0).measure()
    assert families == [socket.AF_INET]
    assert time.perf_counter() - started < 1.0  # the original needed ~2 s per request on Windows


@pytest.mark.regression
@pytest.mark.integration
def test_regression_achieved_rate_is_not_throttled_by_connect_delay(emulator_manager):
    """IPv6 delay: the first full run achieved 0.5 Hz instead of the planned rate; 20 requests must be fast."""
    port = emulator_manager.start("entes", 0)
    client = AmmeterClient(AmmeterSpec("entes", port, COMMANDS["entes"]), retries=0)
    started = time.perf_counter()
    for _ in range(20):
        client.measure()
    assert time.perf_counter() - started < 2.0  # 20 x 2 s = 40 s on the original


# ------------------------------------------ found while testing: KeyError
@pytest.mark.regression
@pytest.mark.integration
def test_regression_unknown_ammeter_raises_config_error_listing_names(framework):
    """Unknown name raised a raw KeyError; it must be a ConfigError that lists the configured names."""
    with pytest.raises(ConfigError) as exc_info:
        framework.run_test("fluke")
    assert not isinstance(exc_info.value, KeyError)
    for name in COMMANDS:
        assert name in str(exc_info.value)
