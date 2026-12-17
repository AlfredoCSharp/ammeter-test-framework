"""Visualisation: pure helpers (no matplotlib needed) and the new plot types."""
from itertools import pairwise

import pytest

from ammeter_framework.reporting import plots

pytestmark = pytest.mark.unit


# ------------------------------------------------------------ pure helpers
def test_outlier_indices_flags_the_spike_only():
    values = [1.0] * 30 + [50.0]
    assert plots.outlier_indices(values, 3.0) == [30]


def test_outlier_indices_handles_constant_and_tiny_series():
    assert plots.outlier_indices([2.0] * 10) == []
    assert plots.outlier_indices([1.0]) == []
    assert plots.outlier_indices([]) == []


def test_rolling_median_ignores_a_spike():
    values = [1.0] * 5 + [100.0] + [1.0] * 5
    assert plots.rolling_median(values, 3) == [1.0] * 11


def test_rolling_window_is_odd_and_zero_for_short_series():
    assert plots._rolling_window(5) == 0
    for n in (9, 20, 100, 250):
        w = plots._rolling_window(n)
        assert w % 2 == 1 and w >= 3


def test_trend_line_follows_the_slope():
    values = [10 + 0.5 * i for i in range(20)]
    line = plots.trend_line(values, 0.5)
    assert line == pytest.approx(values)


def test_histogram_edges_linear_for_narrow_data():
    assert plots.histogram_edges([1.0, 2.0, 3.0], 5) == 5


def test_histogram_edges_log_for_skewed_data():
    edges = plots.histogram_edges([0.01, 0.1, 5.0], 10)
    assert isinstance(edges, list) and len(edges) == 11
    assert edges[0] == pytest.approx(0.01) and edges[-1] == pytest.approx(5.0)
    assert all(b > a for a, b in pairwise(edges))


def test_histogram_edges_never_log_with_non_positive_values():
    assert plots.histogram_edges([-1.0, 0.0, 1000.0], 5) == 5


# ------------------------------------------------------------ rendering
@pytest.fixture
def mpl():
    pytest.importorskip("matplotlib")


def _record(n=30, failed_at=(), spike_at=None):
    samples = []
    for i in range(n):
        ok = i not in failed_at
        value = 1.0 + 0.01 * i + (40.0 if i == spike_at else 0.0)
        samples.append({"index": i, "actual_s": i * 0.05, "latency_s": 0.001 if ok else None,
                        "value_a": value if ok else None})
    return {"ammeter": "dut", "samples": samples,
            "analysis": {"measurement": {"mean": 2.0, "std_dev": 1.0, "median": 1.1},
                         "timing": {"planned_frequency_hz": 20.0},
                         "consistency": {"trend_slope_a_per_sample": 0.01, "drift_detected": True}}}


def test_run_plots_include_timing(tmp_path, mpl):
    written = plots.plot_run(_record(spike_at=10), tmp_path, ["time_series", "histogram", "timing"])
    assert [p.name for p in written] == ["time_series.png", "histogram.png", "timing.png"]
    assert all(p.stat().st_size > 1000 for p in written)


def test_run_plots_work_without_optional_analysis_sections(tmp_path, mpl):
    record = _record()
    record["analysis"] = {"measurement": record["analysis"]["measurement"]}   # no timing/consistency
    written = plots.plot_run(record, tmp_path, ["time_series", "timing"])
    assert [p.name for p in written] == ["time_series.png", "timing.png"]


def test_timing_plot_skipped_with_one_sample(tmp_path, mpl):
    assert plots.plot_run(_record(n=1), tmp_path, ["timing"]) == []


def test_run_plots_survive_failed_samples(tmp_path, mpl):
    written = plots.plot_run(_record(failed_at=(3, 4, 5)), tmp_path, ["time_series", "histogram", "timing"])
    assert len(written) == 3


def test_run_plots_survive_constant_series(tmp_path, mpl):
    record = _record()
    for s in record["samples"]:
        s["value_a"] = 5.0
    assert len(plots.plot_run(record, tmp_path, ["time_series", "histogram", "timing"])) == 3


def test_dashboard_is_written(tmp_path, mpl):
    records = {"a": _record(), "b": _record(failed_at=(2,))}
    comparison = {"most_reliable": "a",
                  "table": [{"ammeter": "a", "score": 90.0, "success_rate": 1.0},
                            {"ammeter": "b", "score": 70.0, "success_rate": 0.9667}]}
    written = plots.plot_dashboard(records, comparison, tmp_path)
    assert [p.name for p in written] == ["dashboard.png"]
    assert written[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_dashboard_with_nothing_to_draw(tmp_path, mpl):
    assert plots.plot_dashboard({"a": {"samples": []}}, {"table": []}, tmp_path) == []
