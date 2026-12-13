"""
Visualization. matplotlib is optional: if it is not installed, plotting is
skipped with a warning and everything else still works.
"""
import logging
from pathlib import Path
from typing import Dict, List, Sequence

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


def plot_run(record: dict, out_dir: Path, plot_types: Sequence[str]) -> List[Path]:
    """Per-run plots: time series (with mean and ±1σ band) and histogram."""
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
        ax.hist(v, bins=min(20, max(5, len(v) // 3)), color="C0", alpha=0.8, edgecolor="white")
        ax.axvline(m["mean"], color="C1", ls="--", label="mean")
        ax.axvline(m["median"], color="C2", ls=":", label="median")
        ax.set(title=f"{name} - distribution", xlabel="current [A]", ylabel="count")
        ax.legend(fontsize=8)
        written.append(_save(fig, out_dir / "histogram.png"))
    return written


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
