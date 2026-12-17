"""Human-readable text reports (console and report.md)."""
from typing import Any, Dict, Iterable, List, Optional


def _fmt(value: Any, digits: int = 5) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}g}"
    return str(value)


def table(rows: List[Dict[str, Any]], columns: Optional[Iterable[str]] = None) -> str:
    """Markdown table (also readable in a terminal)."""
    if not rows:
        return "(no data)"
    cols = list(columns or rows[0].keys())
    cells = [[_fmt(r.get(c)) for c in cols] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]

    def line(vals):
        return "| " + " | ".join(v.ljust(w) for v, w in zip(vals, widths, strict=True)) + " |"

    return "\n".join([line(cols), "|" + "|".join("-" * (w + 2) for w in widths) + "|", *map(line, cells)])


def run_summary(record: Dict[str, Any]) -> str:
    a = record["analysis"]
    m, t, r, c = a["measurement"], a["timing"], a["reliability"], a["consistency"]
    lines = [
        f"### {record['ammeter']}  (run {record['run_id']})",
        "",
        f"- Samples: {r['succeeded']}/{r['requested']} succeeded "
        f"(success rate {r['success_rate']:.1%})" + (f", errors: {r['error_types']}" if r["error_types"] else ""),
        f"- Sampling: planned {_fmt(t.get('planned_frequency_hz'))} Hz over "
        f"{_fmt(t.get('planned_duration_s'))} s, achieved {_fmt(t.get('achieved_frequency_hz'))} Hz, "
        f"elapsed {_fmt(t.get('elapsed_s'))} s, interval jitter {_fmt(t.get('interval_jitter_s'))} s",
        "",
    ]
    if m.get("count"):
        lines.append(table([{
            "mean [A]": m["mean"], "median [A]": m["median"], "std dev [A]": m["std_dev"],
            "min [A]": m["min"], "max [A]": m["max"], "CV": m["cv"],
            "95% CI": f"{_fmt(m['ci95_low'])} .. {_fmt(m['ci95_high'])}" if m.get("ci95_low") is not None else None,
            "outliers": m["outlier_count"], "out of range": m.get("out_of_range_count"),
        }]))
        if c.get("drift_detected") is None:
            lines += ["", "- Drift: not enough samples to judge"]
        else:
            verdict = "**drift detected**" if c["drift_detected"] else "no significant drift"
            over_run = c.get("trend_over_run_ratio")
            lines += ["", f"- Drift: {verdict} (permutation test p = {c['drift_p_value']:.3f}); "
                          f"half-to-half median shift {c['half_shift_ratio']:+.1%}, "
                          f"Theil-Sen slope {_fmt(c['trend_slope_a_per_sample'])} A/sample"
                          + (f" ({over_run:+.1%} of median over the run)" if over_run is not None else "")]
    else:
        lines.append("No valid measurements.")
    if "accuracy" in a:
        acc = a["accuracy"]
        lines.append(f"- Accuracy vs {acc['reference_a']} A reference: bias {_fmt(acc['bias_a'])} A "
                     f"({acc['relative_bias']:.2%}), RMSE {_fmt(acc['rmse_a'])} A")
    return "\n".join(lines)


def comparison_summary(comparison: Dict[str, Any]) -> str:
    cmp_ = comparison["comparison"]
    lines = [
        "## Cross-ammeter comparison",
        "",
        table(cmp_["table"], ["ammeter", "mean_a", "std_dev_a", "cv", "success_rate", "jitter_s", "score"]),
        "",
        f"- Most reliable (score): **{cmp_['most_reliable']}**  - ranking: {', '.join(cmp_['ranking_by_score'])}",
        f"- Most precise (lowest CV): **{cmp_['most_precise']}**",
    ]
    if cmp_.get("most_accurate"):
        lines.append(f"- Most accurate (vs reference): **{cmp_['most_accurate']}**")
    lines += ["", table(cmp_["pairwise"])]
    return "\n".join(lines)
