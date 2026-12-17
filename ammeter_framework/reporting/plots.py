"""
Visualization. matplotlib is optional: if it is not installed, plotting is
skipped with a warning and everything else still works.
"""
import logging
import math
import statistics
from itertools import pairwise
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

try:
    import matplotlib
    matplotlib.use("Agg")  # headless, works on any OS / CI
    import matplotlib.pyplot as plt
    HAVE_MATPLOTLIB = True
except ImportError:  # pragma: no cover - depends on environment
    HAVE_MATPLOTLIB = False


def _unavailable() -> bool:
    if not HAVE_MATPLOTLIB:
        logger.warning("matplotlib not installed - skipping plots (pip install matplotlib)")
        return True
    return False


LOG_BINS_RATIO = 20.0   # max/min above this: the histogram uses log-spaced bins


def plot_run(record: dict, out_dir: Path, plot_types: Sequence[str], outlier_z: float = 3.0) -> List[Path]:
    """
    Per-run plots:
      time_series  readings, mean and ±1σ band, outliers, rolling median, drift trend, failed samples
      histogram    distribution (log-spaced bins for heavily skewed data)
      timing       sampling interval and request latency over the run
    """
    if _unavailable():
        return []
    samples = [s for s in record["samples"] if s["value_a"] is not None]
    failed = [s for s in record["samples"] if s["value_a"] is None]
    if not samples:
        return []
    t = [s["actual_s"] for s in samples]
    v = [s["value_a"] for s in samples]
    m = record["analysis"]["measurement"]
    name = record["ammeter"]
    written: List[Path] = []

    if "time_series" in plot_types:
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.plot(t, v, marker="o", ms=3, lw=1, label="current")
        ax.axhline(m["mean"], color="C1", ls="--", lw=1, label=f"mean {m['mean']:.4g} A")
        ax.axhspan(m["mean"] - m["std_dev"], m["mean"] + m["std_dev"], color="C1", alpha=0.12, label="±1σ")
        out_idx = outlier_indices(v, outlier_z)
        if out_idx:
            ax.plot([t[i] for i in out_idx], [v[i] for i in out_idx], "o", mfc="none", mec="red",
                    ms=9, mew=1.5, ls="none", label=f"outliers |z|>{outlier_z:g} ({len(out_idx)})")
        window = _rolling_window(len(v))
        if window:
            ax.plot(t, rolling_median(v, window), color="C2", lw=2, alpha=0.8,
                    label=f"rolling median ({window})")
        slope = (record["analysis"].get("consistency") or {}).get("trend_slope_a_per_sample")
        if slope is not None and len(v) > 1:
            trend = trend_line(v, slope)
            drift = (record["analysis"].get("consistency") or {}).get("drift_detected")
            ax.plot(t, trend, color="purple", lw=1.5, ls="-.",
                    label="trend (Theil-Sen)" + (" - DRIFT" if drift else ""))
        for s in failed:
            ax.axvline(s["actual_s"], color="red", alpha=0.4, lw=1)
        if failed:
            ax.plot([], [], color="red", alpha=0.4, label=f"failed samples ({len(failed)})")
        ax.set(title=f"{name} - current over time", xlabel="time since start [s]", ylabel="current [A]")
        ax.grid(alpha=0.3)
        ax.legend(loc="best", fontsize=8)
        written.append(_save(fig, out_dir / "time_series.png"))

    if "histogram" in plot_types:
        fig, ax = plt.subplots(figsize=(6, 4))
        n_bins = min(20, max(5, len(v) // 3))
        edges = histogram_edges(v, n_bins)
        ax.hist(v, bins=edges, color="C0", alpha=0.8, edgecolor="white")
        log_x = isinstance(edges, list)
        if log_x:
            ax.set_xscale("log")
        ax.axvline(m["mean"], color="C1", ls="--", label="mean")
        ax.axvline(m["median"], color="C2", ls=":", label="median")
        ax.set(title=f"{name} - distribution" + (" (log bins)" if log_x else ""),
               xlabel="current [A]" + (" (log scale)" if log_x else ""), ylabel="count")
        ax.legend(fontsize=8)
        written.append(_save(fig, out_dir / "histogram.png"))

    if "timing" in plot_types:
        fig_path = _plot_timing(record, samples, out_dir)
        if fig_path:
            written.append(fig_path)
    return written


def _plot_timing(record: dict, samples: List[dict], out_dir: Path) -> Optional[Path]:
    """Interval between consecutive samples (vs the planned period) and request latency."""
    if len(samples) < 2:
        return None
    times = [s["actual_s"] for s in samples]
    intervals = [b - a for a, b in pairwise(times)]
    timing = record["analysis"].get("timing") or {}
    freq = timing.get("planned_frequency_hz")
    period = 1.0 / freq if freq else statistics.median(intervals)
    latencies = [s.get("latency_s") for s in samples]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    ax1.plot(times[1:], [x * 1000 for x in intervals], marker="o", ms=3, lw=1)
    ax1.axhline(period * 1000, color="C3", ls="--", lw=1, label=f"planned period {period * 1000:.1f} ms")
    ax1.set(title=f"{record['ammeter']} - sampling timing", ylabel="interval [ms]")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    if any(x is not None for x in latencies):
        pts = [(t_, x * 1000) for t_, x in zip(times, latencies, strict=True) if x is not None]
        ax2.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", ms=3, lw=1, color="C4")
    ax2.set(xlabel="time since start [s]", ylabel="latency [ms]")
    ax2.grid(alpha=0.3)
    return _save(fig, out_dir / "timing.png")


# ------------------------------------------------------------ pure helpers
def outlier_indices(values: Sequence[float], z: float = 3.0) -> List[int]:
    """Indices whose |z-score| exceeds z (same rule as analysis.describe)."""
    if len(values) < 2:
        return []
    mean = statistics.fmean(values)
    std = statistics.stdev(values)
    return [i for i, x in enumerate(values) if std > 0 and abs(x - mean) / std > z]


def _rolling_window(n: int) -> int:
    """Odd window of about n/10 samples; 0 when the series is too short to smooth."""
    if n < 9:
        return 0
    w = max(3, n // 10)
    return w if w % 2 else w + 1


def rolling_median(values: Sequence[float], window: int) -> List[float]:
    """Centered rolling median (window shrinks at the edges). Robust to spikes."""
    half = window // 2
    return [statistics.median(values[max(0, i - half): i + half + 1]) for i in range(len(values))]


def trend_line(values: Sequence[float], slope_per_sample: float) -> List[float]:
    """Line with the Theil-Sen slope; intercept = median of (value - slope*index)."""
    intercept = statistics.median(x - slope_per_sample * i for i, x in enumerate(values))
    return [intercept + slope_per_sample * i for i in range(len(values))]


def histogram_edges(values: Sequence[float], n_bins):
    """
    Bin edges for the histogram. Returns the int n_bins (linear bins) normally;
    a list of log-spaced edges when all values are positive and span more than
    LOG_BINS_RATIO (a long-tailed meter would otherwise fill a single bar).
    """
    lo, hi = min(values), max(values)
    if lo > 0 and hi / lo > LOG_BINS_RATIO:
        a, b = math.log10(lo), math.log10(hi)
        return [10 ** (a + (b - a) * i / n_bins) for i in range(n_bins + 1)]
    return n_bins


def plot_comparison(values: Dict[str, Sequence[float]], out_dir: Path) -> List[Path]:
    """
    Cross-ammeter comparison. The meters' ranges differ by ~4 orders of
    magnitude, so the box plot uses a log axis and a second panel shows each
    series normalised by its own mean (shape/precision, independent of scale).
    """
    if _unavailable():
        return []
    names = [n for n in values if values[n]]
    if not names:
        return []
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    _boxplot(ax1, [values[n] for n in names], names)
    ax1.set_yscale("log")
    ax1.set(title="Absolute readings (log scale)", ylabel="current [A]")
    ax1.grid(alpha=0.3, which="both")

    normalised = []
    for n in names:
        mean = sum(values[n]) / len(values[n])
        normalised.append([x / mean for x in values[n]] if mean else values[n])
    _boxplot(ax2, normalised, names)
    ax2.axhline(1.0, color="grey", lw=1, ls="--")
    ax2.set(title="Relative spread (value / own mean)", ylabel="ratio")
    ax2.grid(alpha=0.3)
    fig.suptitle("Ammeter comparison")
    return [_save(fig, out_dir / "comparison.png")]


def plot_dashboard(records: Dict[str, dict], comparison: Dict[str, Any], out_dir: Path) -> List[Path]:
    """
    Cross-ammeter dashboard: ECDF overlay and normalised time series (both
    scale-free, so meters with very different ranges can share an axis) and a
    bar chart of reliability score and success rate.
    """
    if _unavailable():
        return []
    series = {}
    for name, rec in records.items():
        pts = [(s["actual_s"], s["value_a"]) for s in rec.get("samples", []) if s["value_a"] is not None]
        if pts and statistics.fmean(p[1] for p in pts):
            series[name] = pts
    table = comparison.get("table") or []
    if not series and not table:
        return []
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(16, 4.5))
    for i, (name, pts) in enumerate(series.items()):
        mean = statistics.fmean(p[1] for p in pts)
        norm = [p[1] / mean for p in pts]
        xs = sorted(norm)
        ax1.step(xs, [(k + 1) / len(xs) for k in range(len(xs))], where="post", color=f"C{i}", label=name)
        ax2.plot([p[0] for p in pts], norm, lw=1, alpha=0.85, color=f"C{i}", label=name)
    ax1.set(title="ECDF of value / own mean", xlabel="ratio", ylabel="cumulative fraction")
    ax2.axhline(1.0, color="grey", lw=1, ls="--")
    ax2.set(title="Normalised readings over time", xlabel="time since start [s]", ylabel="ratio")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        if series:
            ax.legend(fontsize=8)

    if table:
        names = [r["ammeter"] for r in table]
        score = [r.get("score") or 0 for r in table]
        success = [(r.get("success_rate") or 0) * 100 for r in table]
        x = range(len(names))
        w = 0.38
        b1 = ax3.bar([i - w / 2 for i in x], score, w, label="reliability score", color="C0")
        b2 = ax3.bar([i + w / 2 for i in x], success, w, label="success rate [%]", color="C2")
        ax3.bar_label(b1, fmt="%.0f", fontsize=8)
        ax3.bar_label(b2, fmt="%.0f", fontsize=8)
        ax3.set_xticks(list(x))
        ax3.set_xticklabels(names)
        ax3.set_ylim(0, 112)
        best = comparison.get("most_reliable")
        ax3.set(title="Reliability" + (f" (best: {best})" if best else ""), ylabel="0 - 100")
        ax3.legend(fontsize=8, loc="lower right")
    ax3.grid(alpha=0.3, axis="y")
    fig.suptitle("Ammeter comparison dashboard")
    return [_save(fig, out_dir / "dashboard.png")]


def _boxplot(ax, data, names) -> None:
    try:
        ax.boxplot(data, tick_labels=names, showmeans=True)   # matplotlib >= 3.9
    except TypeError:
        ax.boxplot(data, labels=names, showmeans=True)        # older matplotlib


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path
