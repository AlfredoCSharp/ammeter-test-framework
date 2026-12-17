import socket
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ammeter_framework.testing.emulators import EmulatorManager  # noqa: E402
from ammeter_framework.testing.test_framework import AmmeterTestFramework  # noqa: E402
from tests.hang_guard import hang_guard, pytest_configure  # noqa: E402,F401  (autouse guard + marker)

# Physical bounds derived from each emulator's formula (see README).
PHYSICAL_RANGES = {
    "greenlee": (1.0 / 100.0, 10.0 / 0.1),        # I = V / R
    "entes": (0.01 * 500, 0.1 * 2000),             # I = B * K
    "circutor": (10 * 0.1 * 0.001, 10 * 1.0 * 0.01),  # I = sum(V * dt), 10 samples
}
COMMANDS = {
    "greenlee": b"MEASURE_GREENLEE -get_measurement",
    "entes": b"MEASURE_ENTES -get_data",
    "circutor": b"MEASURE_CIRCUTOR -get_measurement",
}


def raw_request(port: int, payload: bytes, timeout: float = 2.0) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(("localhost", port))
        s.sendall(payload)
        return s.recv(1024)


@pytest.fixture
def emulator_manager():
    with EmulatorManager() as manager:
        yield manager


def ephemeral_overrides(tmp_path, **extra):
    """Config overrides: every emulator on a free port, results in tmp, no plots."""
    overrides = {
        "ammeters": {name: {"port": 0} for name in COMMANDS},
        "result_management": {"results_dir": str(tmp_path / "results")},
        "analysis": {"visualization": {"enabled": False}},
        "testing": {"sampling": {"measurements_count": 10, "sampling_frequency_hz": 50,
                                 "total_duration_seconds": None}},
    }
    from ammeter_framework.utils.config import deep_merge
    return deep_merge(overrides, extra)


@pytest.fixture
def framework(tmp_path):
    with AmmeterTestFramework(str(ROOT / "config" / "config.yaml"), ephemeral_overrides(tmp_path)) as fw:
        yield fw


@pytest.fixture
def silent_server():
    """A TCP server that accepts connections but never answers (a hung device)."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("localhost", 0))
    srv.listen()
    conns = []
    stop = threading.Event()

    def accept_loop():
        srv.settimeout(0.1)
        while not stop.is_set():
            try:
                conns.append(srv.accept()[0])
            except OSError:
                continue

    threading.Thread(target=accept_loop, daemon=True).start()
    yield srv.getsockname()[1]
    stop.set()
    for c in conns:
        c.close()
    srv.close()


LAYERS = {"unit", "integration", "e2e"}


def pytest_collection_modifyitems(items):
    """Every test must say which layer it belongs to, so `-m unit` etc. never miss a test."""
    missing = [i.nodeid for i in items if not LAYERS & {m.name for m in i.iter_markers()}]
    if missing:
        raise pytest.UsageError("Tests without a layer marker (unit/integration/e2e): " + ", ".join(missing))
