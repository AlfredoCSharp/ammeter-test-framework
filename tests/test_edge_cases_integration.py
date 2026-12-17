"""
Edge cases with real sockets (integration layer): abrupt device behaviour,
concurrency, an all-failed session, a fourth ammeter added without touching the
framework, the shipped fault profile, and plot/report files.
"""
import socket
import threading

import pytest

from ammeter_framework.reporting import plots
from ammeter_framework.testing import emulators
from ammeter_framework.testing.ammeter_client import (
    AmmeterClient,
    AmmeterConnectionError,
    AmmeterSpec,
    InvalidResponseError,
    MeasurementError,
)
from ammeter_framework.testing.results import ResultStore
from ammeter_framework.testing.test_framework import AmmeterTestFramework
from ammeter_framework.utils.config import load_config
from Ammeters.base_ammeter import AmmeterEmulatorBase
from tests.conftest import COMMANDS, ROOT, ephemeral_overrides

pytestmark = pytest.mark.integration

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ------------------------------------------------------------ rude devices
@pytest.fixture
def rude_server():
    """Factory for a one-behaviour TCP device: accepts, then misbehaves in the given way."""
    started = []

    def make(behaviour):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("localhost", 0))
        srv.listen()
        srv.settimeout(0.1)
        stop = threading.Event()

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = srv.accept()
                except OSError:
                    continue
                try:
                    behaviour(conn)
                except OSError:
                    pass

        threading.Thread(target=serve, daemon=True).start()
        started.append((srv, stop))
        return srv.getsockname()[1]

    yield make
    for srv, stop in started:
        stop.set()
        srv.close()


def _reset(conn):
    conn.recv(1024)
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
    conn.close()  # RST instead of FIN


def _reply(payload):
    def behaviour(conn):
        conn.recv(1024)
        conn.sendall(payload)
        conn.close()
    return behaviour


def _client(port):
    return AmmeterClient(AmmeterSpec("dut", port, b"CMD"), timeout_s=1.0, retries=0)


def test_device_that_resets_the_connection_gives_a_typed_error_not_a_hang(rude_server):
    port = rude_server(_reset)
    with pytest.raises((AmmeterConnectionError, InvalidResponseError)):  # platform decides which one
        _client(port).measure()


def test_device_that_accepts_and_closes_without_a_reply(rude_server):
    port = rude_server(lambda conn: (conn.recv(1024), conn.close()))
    with pytest.raises(InvalidResponseError, match="empty"):
        _client(port).measure()


@pytest.mark.parametrize("payload", [b"1.5abc", b"1,5", b"--1", b"1.5\n2.5", b"ERROR: unknown command", b"\xff\xfe"],
                         ids=["trailing-text", "decimal-comma", "double-minus", "two-values", "error-text", "bad-bytes"])
def test_device_that_sends_a_malformed_number(rude_server, payload):
    with pytest.raises(InvalidResponseError):
        _client(rude_server(_reply(payload))).measure()


def test_device_that_sends_a_negative_number_is_accepted_by_the_client(rude_server):
    """The client only checks 'is a finite number'; judging the value is the analysis's job."""
    assert _client(rude_server(_reply(b"-2.5"))).measure() == -2.5


# ------------------------------------------------------------ concurrency
def test_many_parallel_clients_on_one_emulator_all_get_valid_readings(emulator_manager):
    port = emulator_manager.start("greenlee", 0)
    problems, lock = [], threading.Lock()

    def worker():
        client = AmmeterClient(AmmeterSpec("greenlee", port, COMMANDS["greenlee"]), timeout_s=5.0, retries=0)
        for _ in range(5):
            try:
                assert client.measure() > 0
            except (MeasurementError, AssertionError) as exc:
                with lock:
                    problems.append(repr(exc))

    threads = [threading.Thread(target=worker) for _ in range(12)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert not any(t.is_alive() for t in threads)
    assert problems == []


def test_all_three_ammeters_sampled_at_the_same_time(framework):
    """Three run_test calls in parallel threads: all pass, ids differ, the archive stays consistent."""
    records, errors = {}, []

    def worker(name):
        try:
            records[name] = framework.run_test(name)
        except Exception as exc:  # noqa: BLE001 - the test reports whatever went wrong
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(n,)) for n in COMMANDS]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert errors == [] and set(records) == set(COMMANDS)
    assert all(r["verdict"]["status"] == "PASS" for r in records.values())
    assert len({r["run_id"] for r in records.values()}) == 3
    assert len(framework.store.list_runs()) == 3  # three intact index lines, none lost or merged


@pytest.mark.regression
def test_regression_parallel_writers_do_not_lose_index_lines(tmp_path):
    """Found by this test: 20 threads saving at once lost 1-3 index.jsonl lines (no lock around the append)."""
    store = ResultStore(tmp_path)

    def save(i):
        store.save_run({"run_id": f"20260101T0000{i:02d}_greenlee_{i:08x}", "ammeter": "greenlee",
                        "started_at": "x", "tags": [], "samples": [],
                        "analysis": {"measurement": {"count": 1, "mean": float(i)}, "reliability": {"success_rate": 1.0}}})

    threads = [threading.Thread(target=save, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert len(store.list_runs()) == 20
    assert all(store.load_run(r["run_id"])["analysis"]["measurement"]["mean"] == int(r["run_id"][-8:], 16)
               for r in store.list_runs())


# ----------------------------------------------- degenerate sessions
@pytest.mark.parametrize("count", [1, 2])
def test_tiny_runs_complete_report_and_archive(framework, count):
    record = framework.run_test("entes", measurements_count=count)
    assert record["verdict"]["status"] == "PASS"
    assert record["analysis"]["measurement"]["count"] == count
    assert record["analysis"]["consistency"]["drift_detected"] is None  # too few samples to judge
    assert "Drift: not enough samples to judge" in open(record["directory"] + "/report.md", encoding="utf-8").read()


def test_session_where_every_request_fails(tmp_path):
    """All three meters dead: FAIL verdicts, an archived comparison, a readable report, no exception."""
    overrides = ephemeral_overrides(
        tmp_path, testing={"request": {"retries": 0, "timeout_seconds": 0.2}},
        error_simulation={"enabled": True, "seed": 1, "drop_probability": 1.0})
    overrides["analysis"]["visualization"]["enabled"] = True
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        summary = fw.run_all()
    assert set(summary["verdicts"].values()) == {"FAIL"}
    assert all(r["analysis"]["measurement"] == {"count": 0} for r in summary["records"].values())
    assert all(row["score"] == 0.0 for row in summary["comparison"]["table"])
    text = (tmp_path / "results" / "comparisons").glob("*/report.md").__next__().read_text(encoding="utf-8")
    assert "No valid measurements." in text and "Cross-ammeter comparison" in text
    # no readings: no per-run plots and no box plot, but the dashboard still shows the 0 % reliability
    assert {p.name for p in (tmp_path / "results").rglob("*.png")} == {"dashboard.png"}


@pytest.mark.slow
def test_high_frequency_run_records_every_sample_and_its_lateness(tmp_path):
    overrides = ephemeral_overrides(tmp_path, testing={"sampling": {"measurements_count": 200,
                                                                    "sampling_frequency_hz": 2000}})
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        record = fw.run_test("greenlee")
    t = record["analysis"]["timing"]
    assert record["analysis"]["reliability"]["succeeded"] == 200
    assert t["achieved_frequency_hz"] > 0 and t["max_lateness_s"] >= 0  # may fall short of 2 kHz: it must say so


# --------------------------------------------------- a fourth ammeter
class FlukeAmmeter(AmmeterEmulatorBase):
    @property
    def get_current_command(self) -> bytes:
        return b"MEASURE_FLUKE -get_current"

    def measure_current(self) -> float:
        return 1.5


def test_fourth_ammeter_needs_one_class_one_registration_and_one_config_block(tmp_path, monkeypatch):
    """README 'Adding a fourth ammeter': the framework itself is not modified."""
    monkeypatch.setitem(emulators.EMULATOR_CLASSES, "fluke", FlukeAmmeter)
    overrides = ephemeral_overrides(tmp_path, ammeters={
        "fluke": {"port": 0, "command": "MEASURE_FLUKE -get_current", "expected_range_a": [1.0, 2.0]}})
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        assert "fluke" in fw.ammeter_types
        record = fw.run_test("fluke")
        assert record["verdict"]["status"] == "PASS" and record["analysis"]["measurement"]["mean"] == 1.5
        summary = fw.run_all()
    assert len(summary["verdicts"]) == 4 and len(summary["comparison"]["pairwise"]) == 6


# --------------------------------------- shipped fault-injection profile
def test_shipped_error_simulation_config_is_valid_and_drives_a_run(tmp_path):
    shipped = load_config(ROOT / "config" / "error_simulation.yaml")
    assert shipped["error_simulation"]["enabled"] is True
    assert shipped["testing"]["request"]["retries"] == 0 and shipped["analysis"]["acceptance"]["min_success_rate"] == 0.9

    overrides = ephemeral_overrides(tmp_path)  # ports 0, temp results; a short run of the shipped profile
    overrides["testing"]["sampling"].update(measurements_count=30, sampling_frequency_hz=100)
    with AmmeterTestFramework(str(ROOT / "config" / "error_simulation.yaml"), overrides) as fw:
        record = fw.run_test("greenlee")
    profile = record["metadata"]["error_simulation"]["profile"]
    assert profile["spike_factor"] == 25.0 and profile["drop_probability"] == 0.05
    assert record["verdict"]["status"] in {"PASS", "FAIL"} and record["analysis"]["reliability"]["requested"] == 30


# ------------------------------------------------- plots and report files
@pytest.fixture
def matplotlib_available():
    pytest.importorskip("matplotlib")


def test_plots_are_real_png_files(tmp_path, matplotlib_available):
    overrides = ephemeral_overrides(tmp_path)
    overrides["analysis"]["visualization"]["enabled"] = True
    with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
        summary = fw.run_all()
    pngs = list((tmp_path / "results").rglob("*.png"))
    assert {p.name for p in pngs} == {"time_series.png", "histogram.png", "timing.png",
                                      "comparison.png", "dashboard.png"}
    assert len(pngs) == 3 * 3 + 2  # three per run, two for the comparison
    assert all(p.read_bytes()[:8] == PNG_SIGNATURE and p.stat().st_size > 1000 for p in pngs)
    assert (summary["directory"] and (tmp_path / "results" / "comparisons")).exists()


def test_time_series_plot_handles_failed_samples(tmp_path, matplotlib_available):
    record = {"ammeter": "dut", "analysis": {"measurement": {"mean": 1.0, "std_dev": 0.1, "median": 1.0}},
              "samples": [{"actual_s": 0.0, "value_a": 1.0}, {"actual_s": 0.1, "value_a": None},
                          {"actual_s": 0.2, "value_a": 1.1}]}
    written = plots.plot_run(record, tmp_path, ["time_series", "histogram"])
    assert [p.name for p in written] == ["time_series.png", "histogram.png"]


def test_plots_skip_when_there_is_nothing_to_draw(tmp_path):
    record = {"ammeter": "dut", "analysis": {"measurement": {}}, "samples": [{"actual_s": 0, "value_a": None}]}
    assert plots.plot_run(record, tmp_path, ["time_series"]) == []
    assert plots.plot_comparison({"a": [], "b": []}, tmp_path) == []


def test_missing_matplotlib_warns_and_the_run_still_works(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(plots, "HAVE_MATPLOTLIB", False)
    overrides = ephemeral_overrides(tmp_path)
    overrides["analysis"]["visualization"]["enabled"] = True
    with caplog.at_level("WARNING"):
        with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
            record = fw.run_test("circutor")
    assert record["verdict"]["status"] == "PASS"
    assert any("matplotlib not installed" in r.message for r in caplog.records)
    assert not list((tmp_path / "results").rglob("*.png"))
    assert (tmp_path / "results" / "runs" / record["run_id"] / "report.md").exists()


def test_report_md_content_after_a_real_run(framework):
    record = framework.run_test("greenlee")
    text = open(record["directory"] + "/report.md", encoding="utf-8").read()
    assert record["run_id"] in text and "greenlee" in text and "10/10 succeeded" in text
    assert "mean [A]" in text and "Drift:" in text


# -------------------------------------------- emulator lifecycle and reuse
def test_starting_the_same_emulator_twice_returns_the_same_port(emulator_manager):
    first = emulator_manager.start("entes", 0)
    assert emulator_manager.start("entes", 0) == first and len(emulator_manager.emulators) == 1


def test_framework_reuses_an_emulator_that_is_already_listening(emulator_manager, tmp_path, caplog):
    """If something already listens on the configured port, the framework uses it and warns (by design)."""
    external_port = emulator_manager.start("greenlee", 0)
    overrides = ephemeral_overrides(tmp_path, ammeters={"greenlee": {"port": external_port}})
    with caplog.at_level("WARNING"):
        with AmmeterTestFramework(str(ROOT / "config/config.yaml"), overrides) as fw:
            record = fw.run_test("greenlee")
            assert fw.emulators.emulators == {}  # it did not start a second one
    assert record["verdict"]["status"] == "PASS" and record["metadata"]["port"] == external_port
    assert any("already listening" in r.message for r in caplog.records)


def test_legacy_client_returns_none_on_an_empty_reply(rude_server, capsys):
    from Ammeters.client import request_current_from_ammeter
    port = rude_server(lambda conn: (conn.recv(1024), conn.close()))
    assert request_current_from_ammeter(port, b"x", timeout=1.0) is None
    assert "No data received" in capsys.readouterr().out
