"""
Result analysis. Uses only the standard library (`statistics`, `math`, `random`).

- measurement statistics: mean, median, std dev, min, max, CV, 95% CI, outliers
- timing statistics: achieved rate, jitter, latency
- consistency: robust drift estimates (Theil-Sen slope, median half-shift)
  and a permutation test that says whether the drift is significant
- cross-ammeter comparison: precision ranking, reliability score, accuracy
  vs. an optional reference current, pairwise Welch t / Cohen's d
"""
import math
import random
import statistics
from itertools import pairwise
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .sampler import SamplingResult

# Two-sided 95% Student-t critical values for small samples (df -> t).
_T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
        9: 2.262, 10: 2.228, 12: 2.179, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042,
        40: 2.021, 60: 2.000, 120: 1.980}


def t_critical_95(df: int) -> float:
    if df <= 0:
        return float("nan")
    for key in sorted(_T95):
        if df <= key:
            return _T95[key]
    return 1.960


def describe(values: Sequence[float], outlier_z: float = 3.0,
             expected_range: Optional[Tuple[float, float]] = None) -> Dict[str, Optional[float]]:
    """Core statistics of a series of current readings (amperes)."""
    n = len(values)
    if n == 0:
        return {"count": 0}
    mean = statistics.fmean(values)
    std = statistics.stdev(values) if n > 1 else 0.0
    sem = std / math.sqrt(n) if n > 1 else None
    half_ci = t_critical_95(n - 1) * sem if sem is not None else None
    outliers = [i for i, v in enumerate(values) if std > 0 and abs(v - mean) / std > outlier_z]
    stats: Dict[str, Optional[float]] = {
        "count": n,
        "mean": mean,
        "median": statistics.median(values),
        "std_dev": std,
        "min": min(values),
        "max": max(values),
        "range": max(values) - min(values),
        "cv": std / mean if mean else None,      # coefficient of variation (relative precision)
        "sem": sem,
        "ci95_low": mean - half_ci if half_ci is not None else None,
        "ci95_high": mean + half_ci if half_ci is not None else None,
        "outlier_count": len(outliers),
    }
    if expected_range is not None:
        lo, hi = expected_range
        stats["out_of_range_count"] = sum(1 for v in values if not lo <= v <= hi)
    return stats


def timing_stats(result: SamplingResult) -> Dict[str, Optional[float]]:
    samples = result.samples
    if not samples:
        return {}
    lateness = [s.actual_s - s.scheduled_s for s in samples]
    latency = [s.latency_s for s in samples]
    starts = [s.actual_s for s in samples]
    intervals = [b - a for a, b in pairwise(starts)]
    achieved_hz = (len(starts) - 1) / (starts[-1] - starts[0]) if len(starts) > 1 and starts[-1] > starts[0] else None
    return {
        "planned_frequency_hz": result.plan.frequency_hz,
        "achieved_frequency_hz": achieved_hz,
        "planned_duration_s": result.plan.duration_s,
        "elapsed_s": result.elapsed_s,
        "mean_interval_s": statistics.fmean(intervals) if intervals else None,
        "interval_jitter_s": statistics.stdev(intervals) if len(intervals) > 1 else 0.0,
        "max_lateness_s": max(lateness),
        "mean_latency_s": statistics.fmean(latency),
        "max_latency_s": max(latency),
    }


def theil_sen_slope(values: Sequence[float], max_points: int = 1500) -> float:
    """
    Robust trend: the median of the slopes between every pair of points.
    Unlike least squares, a few extreme readings cannot tilt the line.
    Long series are thinned evenly to keep the O(n^2) pair count bounded.
    """
    n = len(values)
    step = max(1, math.ceil(n / max_points))
    idx = range(0, n, step)
    pts = [(i, values[i]) for i in idx]
    slopes = [(y2 - y1) / (x2 - x1) for k, (x1, y1) in enumerate(pts) for (x2, y2) in pts[k + 1:]]
    return statistics.median(slopes)


def consistency(values: Sequence[float]) -> Dict[str, Optional[float]]:
    """
    Drift over the run, using robust (median-based) statistics so that a few
    outliers - common on long-tailed meters like Greenlee - are not mistaken
    for drift:
      trend_slope_a_per_sample  Theil-Sen slope of value vs. sample index
      trend_over_run_ratio      that slope over the whole run, relative to the median
      half_shift_ratio          (median of 2nd half - median of 1st half) / overall median
    """
    n = len(values)
    if n < 4:
        return {"trend_slope_a_per_sample": None, "trend_over_run_ratio": None,
                "half_shift_ratio": None, "drift_p_value": None, "drift_detected": None}
    slope = theil_sen_slope(values)
    median_all = statistics.median(values)
    p_value = drift_p_value(values)
    return {
        "trend_slope_a_per_sample": slope,
        "trend_over_run_ratio": slope * (n - 1) / median_all if median_all else None,
        "half_shift_ratio": _half_shift(values) / median_all if median_all else None,
        # A shift is only called drift if chance alone rarely produces one that large.
        "drift_p_value": p_value,
        "drift_detected": p_value < DRIFT_ALPHA,
    }


DRIFT_ALPHA = 0.05


def _half_shift(values: Sequence[float]) -> float:
    half = len(values) // 2
    return statistics.median(values[half:]) - statistics.median(values[:half])


def drift_p_value(values: Sequence[float], permutations: int = 999, seed: int = 12345) -> float:
    """
    Permutation test for drift. If the readings have no time order (no drift),
    shuffling them changes nothing, so the observed half-to-half median shift
    should look like a typical shuffled one. The p-value is the share of
    shuffles whose |shift| is at least as large as the observed one.
    Seeded, so the same data always gives the same p-value.
    """
    observed = abs(_half_shift(values))
    rng = random.Random(seed)
    pool = list(values)
    at_least_as_extreme = 0
    for _ in range(permutations):
        rng.shuffle(pool)
        if abs(_half_shift(pool)) >= observed:
            at_least_as_extreme += 1
    return (at_least_as_extreme + 1) / (permutations + 1)


def analyze(result: SamplingResult, outlier_z: float = 3.0,
            expected_range: Optional[Tuple[float, float]] = None,
            reference_a: Optional[float] = None) -> Dict[str, dict]:
    values = result.values
    total = len(result.samples)
    analysis: Dict[str, dict] = {
        "measurement": describe(values, outlier_z, expected_range),
        "timing": timing_stats(result),
        "consistency": consistency(values),
        "reliability": {
            "requested": total,
            "succeeded": len(values),
            "failed": total - len(values),
            "success_rate": len(values) / total if total else 0.0,
            "error_types": _count_error_types(e.error for e in result.errors),
        },
    }
    if reference_a is not None and values:
        analysis["accuracy"] = accuracy_vs_reference(values, reference_a)
    return analysis


def accuracy_vs_reference(values: Sequence[float], reference_a: float) -> Dict[str, float]:
    mean = statistics.fmean(values)
    errors = [v - reference_a for v in values]
    return {
        "reference_a": reference_a,
        "bias_a": mean - reference_a,
        "relative_bias": (mean - reference_a) / reference_a if reference_a else float("nan"),
        "rmse_a": math.sqrt(statistics.fmean([e * e for e in errors])),
        "mae_a": statistics.fmean([abs(e) for e in errors]),
    }


def _count_error_types(errors: Iterable[Optional[str]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for err in errors:
        if err:
            kind = err.split(":", 1)[0]
            counts[kind] = counts.get(kind, 0) + 1
    return counts


# ----------------------------------------------------------------- comparison
def welch_t(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    if len(a) < 2 or len(b) < 2:
        return None
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    if va + vb == 0:
        return None
    return (statistics.fmean(a) - statistics.fmean(b)) / math.sqrt(va + vb)


def cohens_d(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    if len(a) < 2 or len(b) < 2:
        return None
    pooled = math.sqrt(((len(a) - 1) * statistics.variance(a) + (len(b) - 1) * statistics.variance(b))
                       / (len(a) + len(b) - 2))
    return (statistics.fmean(a) - statistics.fmean(b)) / pooled if pooled else None


def reliability_score(analysis: Dict[str, dict]) -> float:
    """
    0..100, higher is better. Combines:
      50% precision      -> 1 / (1 + CV)              (lower relative spread)
      30% availability   -> success rate
      20% data validity  -> share of values inside the expected range
    Weights are a documented, adjustable choice - not a physical law.
    """
    m, r = analysis["measurement"], analysis["reliability"]
    if not m.get("count"):
        return 0.0
    cv = m.get("cv") or 0.0
    precision = 1.0 / (1.0 + abs(cv))
    validity = 1.0 - (m.get("out_of_range_count", 0) / m["count"])
    return round(100 * (0.5 * precision + 0.3 * r["success_rate"] + 0.2 * validity), 2)


def compare(runs: Dict[str, Tuple[Sequence[float], Dict[str, dict]]]) -> Dict[str, object]:
    """
    `runs` maps ammeter name -> (values, analysis).
    Returns a ranking by reliability score, a precision ranking by CV,
    an accuracy ranking (if a reference was given) and pairwise statistics.
    """
    rows: List[Dict[str, Any]] = []
    for name, (_values, analysis) in runs.items():
        m = analysis["measurement"]
        rows.append({
            "ammeter": name,
            "mean_a": m.get("mean"),
            "std_dev_a": m.get("std_dev"),
            "cv": m.get("cv"),
            "success_rate": analysis["reliability"]["success_rate"],
            "jitter_s": analysis["timing"].get("interval_jitter_s"),
            "score": reliability_score(analysis),
            # accuracy = closeness to the true value: RMSE captures bias AND scatter
            "relative_rmse": (analysis["accuracy"]["rmse_a"] / abs(analysis["accuracy"]["reference_a"])
                              if "accuracy" in analysis and analysis["accuracy"]["reference_a"] else None),
        })
    by_score = sorted(rows, key=lambda r: r["score"], reverse=True)
    by_precision = sorted((r for r in rows if r["cv"] is not None), key=lambda r: r["cv"])
    by_accuracy = sorted((r for r in rows if r["relative_rmse"] is not None),
                         key=lambda r: r["relative_rmse"])

    names = list(runs)
    pairwise = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            va, vb = runs[a][0], runs[b][0]
            mean_b = statistics.fmean(vb) if vb else None
            pairwise.append({
                "pair": f"{a} vs {b}",
                "mean_ratio": statistics.fmean(va) / mean_b if va and mean_b else None,
                "welch_t": welch_t(va, vb),
                "cohens_d": cohens_d(va, vb),
                # |t| > ~2 => the means differ by more than measurement noise explains
                "means_agree_95": (abs(t) < 2.0) if (t := welch_t(va, vb)) is not None else None,
            })
    return {
        "table": rows,
        "most_reliable": by_score[0]["ammeter"] if by_score else None,
        "most_precise": by_precision[0]["ammeter"] if by_precision else None,
        "most_accurate": by_accuracy[0]["ammeter"] if by_accuracy else None,
        "ranking_by_score": [r["ammeter"] for r in by_score],
        "pairwise": pairwise,
    }
