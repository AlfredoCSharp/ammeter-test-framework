"""
Edge and boundary cases that need no network (unit layer): empty, tiny and
degenerate inputs, statistics with known answers, verdict rules one by one,
report text, and the result archive under failure.
"""
import json
import math

import pytest

from ammeter_framework.reporting import report
from ammeter_framework.testing import analysis, results
from ammeter_framework.testing.results import ResultStore
from ammeter_framework.testing.sampler import Sample, Sampler, SamplingPlan, SamplingResult

pytestmark = pytest.mark.unit


def make_result(values, fail=0, period=0.1, latency=0.001, jitter=None):
    """A SamplingResult with samples on a perfect (or jittered) schedule."""
    jitter = jitter or {}
    samples = [Sample(i, i * period, i * period + jitter.get(i, 0.0), latency, v)
               for i, v in enumerate(values)]
    n = len(values)
    samples += [Sample(n + j, (n + j) * period, (n + j) * period, latency, None, "AmmeterTimeoutError: x")
                for j in range(fail)]
    plan = SamplingPlan.resolve(count=max(1, len(samples)), frequency_hz=1 / period)
    return SamplingResult(plan, samples, elapsed_s=len(samples) * period)


# ------------------------------------------------------------- timing_stats
def test_timing_stats_known_values():
    result = make_result([1.0] * 5, period=0.1, latency=0.002)
    t = analysis.timing_stats(result)
    assert t["planned_frequency_hz"] == pytest.approx(10)
    assert t["achieved_frequency_hz"] == pytest.approx(10)
    assert t["mean_interval_s"] == pytest.approx(0.1)
    assert t["interval_jitter_s"] == pytest.approx(0.0, abs=1e-12)
    assert t["max_lateness_s"] == pytest.approx(0.0, abs=1e-12)
    assert t["mean_latency_s"] == pytest.approx(0.002) and t["max_latency_s"] == pytest.approx(0.002)


def test_timing_stats_reports_lateness_and_jitter():
    t = analysis.timing_stats(make_result([1.0] * 5, jitter={2: 0.03}))
    assert t["max_lateness_s"] == pytest.approx(0.03)
    assert t["interval_jitter_s"] > 0.01  # one late sample makes intervals uneven


def test_timing_stats_empty_and_single_sample():
    assert analysis.timing_stats(SamplingResult(SamplingPlan.resolve(count=1, frequency_hz=1), [], 0.0)) == {}
    one = analysis.timing_stats(make_result([1.0]))
    assert one["achieved_frequency_hz"] is None and one["mean_interval_s"] is None
    assert one["interval_jitter_s"] == 0.0


# ------------------------------------------------- welch_t / cohens_d / compare
def test_welch_t_and_cohens_d_known_values():
    a, b = [1.0, 2.0, 3.0], [2.0, 3.0, 4.0]  # same variance (1), means differ by 1
    assert analysis.welch_t(a, b) == pytest.approx(-1 / math.sqrt(2 / 3))
    assert analysis.cohens_d(a, b) == pytest.approx(-1.0)
    assert analysis.welch_t(b, a) == pytest.approx(-analysis.welch_t(a, b))  # sign flips with the order
    assert analysis.cohens_d(b, a) == pytest.approx(1.0)


@pytest.mark.parametrize("a, b", [([1.0], [1.0, 2.0]), ([], [1.0, 2.0]), ([1.0, 2.0], [3.0]),
                                  ([5.0, 5.0], [5.0, 5.0]), ([5.0, 5.0], [7.0, 7.0])],
                         ids=["one-value", "empty", "other-one-value", "no-variance-equal", "no-variance-differ"])
def test_welch_t_and_cohens_d_are_none_when_undefined(a, b):
    """Too few values or zero variance: no division by zero, just None."""
    assert analysis.welch_t(a, b) is None
    assert analysis.cohens_d(a, b) is None


def test_compare_single_meter_has_no_pairs():
    values = [1.0, 1.1, 0.9, 1.0]
    cmp_ = analysis.compare({"only": (values, analysis.analyze(make_result(values)))})
    assert cmp_["pairwise"] == [] and cmp_["most_reliable"] == "only" and cmp_["most_precise"] == "only"
    assert cmp_["most_accurate"] is None  # no reference given


def test_compare_nothing():
    cmp_ = analysis.compare({})
    assert cmp_["table"] == [] and cmp_["most_reliable"] is None and cmp_["ranking_by_score"] == []


def test_compare_ranks_a_meter_with_no_valid_readings_last():
    good = [10.0, 10.1, 9.9, 10.0]
    runs = {"dead": ([], analysis.analyze(make_result([], fail=4))),
            "good": (good, analysis.analyze(make_result(good)))}
    cmp_ = analysis.compare(runs)
    assert cmp_["ranking_by_score"] == ["good", "dead"]
    assert cmp_["table"][0]["score"] == 0.0
    pair = cmp_["pairwise"][0]
    assert pair["welch_t"] is None and pair["mean_ratio"] is None and pair["means_agree_95"] is None


def test_compare_flags_meters_that_measure_different_things():
    a = [1.0, 1.1, 0.9, 1.0, 1.05]
    b = [100.0, 101.0, 99.0, 100.0, 100.5]
    cmp_ = analysis.compare({"a": (a, analysis.analyze(make_result(a))), "b": (b, analysis.analyze(make_result(b)))})
    assert cmp_["pairwise"][0]["means_agree_95"] is False
    assert cmp_["pairwise"][0]["mean_ratio"] == pytest.approx(0.01, rel=0.05)


# ----------------------------------------------------- describe / analyze edges
def test_describe_constant_series_has_no_outliers_and_zero_spread():
    d = analysis.describe([5.0] * 10, expected_range=(1, 10))
    assert d["std_dev"] == 0.0 and d["cv"] == 0.0 and d["outlier_count"] == 0
    assert d["ci95_low"] == d["ci95_high"] == 5.0 and d["out_of_range_count"] == 0


def test_describe_zero_mean_has_no_cv():
    d = analysis.describe([-1.0, 1.0])
    assert d["mean"] == 0.0 and d["cv"] is None  # CV is undefined at mean 0, not a ZeroDivisionError


def test_negative_current_is_flagged_out_of_range():
    d = analysis.describe([1.0, -1.0, 1.0], expected_range=(0.5, 2.0))
    assert d["out_of_range_count"] == 1


def test_range_check_is_inclusive():
    assert analysis.describe([0.5, 2.0], expected_range=(0.5, 2.0))["out_of_range_count"] == 0


def test_accuracy_with_zero_reference_has_nan_relative_bias():
    acc = analysis.accuracy_vs_reference([1.0, 2.0], reference_a=0.0)
    assert math.isnan(acc["relative_bias"]) and acc["bias_a"] == pytest.approx(1.5)


def test_analyze_without_valid_values():
    a = analysis.analyze(make_result([], fail=3), reference_a=10.0)
    assert a["measurement"] == {"count": 0}
    assert a["reliability"]["success_rate"] == 0.0 and a["reliability"]["failed"] == 3
    assert "accuracy" not in a  # nothing to compare with the reference
    assert a["consistency"]["drift_detected"] is None


@pytest.mark.parametrize("n", [1, 2, 3])
def test_consistency_needs_at_least_four_samples(n):
    c = analysis.consistency([1.0] * n)
    assert c["drift_detected"] is None and c["trend_slope_a_per_sample"] is None


def test_consistency_four_samples_is_the_smallest_judged_run():
    assert analysis.consistency([1.0, 1.0, 1.0, 1.0])["drift_detected"] is False


def test_consistency_with_zero_median_has_no_ratios():
    c = analysis.consistency([0.0, 0.0, 0.0, 0.0, 1.0, 0.0])
    assert c["trend_over_run_ratio"] is None and c["half_shift_ratio"] is None


# ------------------------------------------------------------------- sampler
def test_single_sample_plan_and_run():
    plan = SamplingPlan.resolve(count=1, frequency_hz=10)
    clock = type("C", (), {"now": 0.0})()
    result = Sampler(lambda: 2.5, lambda: clock.now, lambda s: setattr(clock, "now", clock.now + s)).run(plan)
    assert result.values == [2.5] and result.samples[0].scheduled_s == 0.0


def test_duration_shorter_than_one_period_still_takes_one_sample():
    assert SamplingPlan.resolve(duration_s=0.04, frequency_hz=10).count == 1


def test_very_high_frequency_schedule_is_exact_with_fake_clock():
    now = [0.0]
    plan = SamplingPlan.resolve(count=1000, frequency_hz=1_000_000)
    result = Sampler(lambda: 1.0, lambda: now[0], lambda s: now.__setitem__(0, now[0] + s)).run(plan)
    assert len(result.values) == 1000
    assert [s.scheduled_s for s in result.samples[:3]] == pytest.approx([0.0, 1e-6, 2e-6])


def test_all_samples_failing_is_recorded_not_raised():
    from ammeter_framework.testing.ammeter_client import InvalidResponseError

    def broken():
        raise InvalidResponseError("empty")

    now = [0.0]
    result = Sampler(broken, lambda: now[0], lambda s: now.__setitem__(0, now[0] + s)).run(
        SamplingPlan.resolve(count=5, frequency_hz=10))
    assert result.values == [] and len(result.errors) == 5


# ------------------------------------------------------------ report content
def _record(values, fail=0, reference=None):
    result = make_result(values, fail=fail)
    return {"run_id": "RID", "ammeter": "dut", "analysis": analysis.analyze(result, reference_a=reference),
            "samples": [s.to_dict() for s in result.samples]}


def test_run_summary_content():
    text = report.run_summary(_record([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], fail=1, reference=3.0))
    assert "### dut  (run RID)" in text
    assert "6/7 succeeded" in text and "AmmeterTimeoutError" in text
    assert "mean [A]" in text and "std dev [A]" in text and "95% CI" in text
    assert "Accuracy vs 3.0 A reference" in text and "Drift:" in text


def test_run_summary_with_no_valid_measurements():
    text = report.run_summary(_record([], fail=3))
    assert "No valid measurements." in text and "0/3 succeeded" in text and "mean [A]" not in text


def test_run_summary_with_too_few_samples_for_drift():
    assert "not enough samples to judge" in report.run_summary(_record([1.0, 2.0]))


def test_comparison_summary_lists_every_meter_and_pair():
    a, b = [1.0, 1.1, 0.9, 1.0], [5.0, 5.2, 4.8, 5.0]
    cmp_ = analysis.compare({"a": (a, analysis.analyze(make_result(a))), "b": (b, analysis.analyze(make_result(b)))})
    text = report.comparison_summary({"comparison": cmp_})
    assert "## Cross-ammeter comparison" in text and "a vs b" in text
    assert "Most reliable" in text and "Most accurate" not in text  # no reference, no accuracy line


def test_table_shows_missing_values_as_dash_and_empty_as_no_data():
    assert "| - | 1.5 |" in report.table([{"x": None, "y": 1.5}])
    assert report.table([]) == "(no data)"


# --------------------------------------------------------------- result store
def _rec(run_id, ammeter="greenlee", mean=1.0):
    return {"run_id": run_id, "ammeter": ammeter, "started_at": "2026-01-01", "tags": [],
            "analysis": {"measurement": {"count": 1, "mean": mean}, "reliability": {"success_rate": 1.0}},
            "samples": []}


def test_empty_store_lists_nothing_and_load_fails_clearly(tmp_path):
    store = ResultStore(tmp_path / "never-created")
    assert store.list_runs() == []
    with pytest.raises(FileNotFoundError, match="No unique run"):
        store.load_run("anything")


def test_list_runs_newest_first_and_limit(tmp_path):
    store = ResultStore(tmp_path)
    for stamp in ("20260101T000001", "20260101T000003", "20260101T000002"):
        store.save_run(_rec(f"{stamp}_greenlee_aaaaaaaa"))
    ids = [r["run_id"] for r in store.list_runs()]
    assert ids == sorted(ids, reverse=True)
    assert [r["run_id"] for r in store.list_runs(limit=1)] == ids[:1]


def test_ambiguous_suffix_is_refused(tmp_path):
    store = ResultStore(tmp_path)
    store.save_run(_rec("20260101T000001_greenlee_deadbeef"))
    store.save_run(_rec("20260101T000002_entes_deadbeef"))
    with pytest.raises(FileNotFoundError, match="No unique run"):
        store.load_run("deadbeef")


def test_compare_runs_unknown_id_fails_clearly(tmp_path):
    store = ResultStore(tmp_path)
    store.save_run(_rec("20260101T000001_greenlee_aaaaaaaa"))
    with pytest.raises(FileNotFoundError):
        store.compare_runs(["20260101T000001_greenlee_aaaaaaaa", "missing"])


def test_failed_write_leaves_previous_result_intact(tmp_path, monkeypatch):
    """Atomic write: if the final rename fails (disk full, crash), the old file is still complete JSON."""
    store = ResultStore(tmp_path)
    store.save_run(_rec("20260101T000001_greenlee_aaaaaaaa", mean=1.0))

    def explode(src, dst):
        raise OSError("simulated crash before rename")

    monkeypatch.setattr(results.os, "replace", explode)
    with pytest.raises(OSError):
        store.save_run(_rec("20260101T000001_greenlee_aaaaaaaa", mean=999.0))
    monkeypatch.undo()

    assert store.load_run("20260101T000001_greenlee_aaaaaaaa")["analysis"]["measurement"]["mean"] == 1.0
    assert len(store.list_runs()) == 1  # no index line for the run that never finished


def test_failed_first_write_leaves_no_result_and_no_index_line(tmp_path, monkeypatch):
    store = ResultStore(tmp_path)
    monkeypatch.setattr(results.os, "replace", lambda s, d: (_ for _ in ()).throw(OSError("crash")))
    with pytest.raises(OSError):
        store.save_run(_rec("20260101T000001_greenlee_bbbbbbbb"))
    monkeypatch.undo()
    assert store.list_runs() == []
    assert not (tmp_path / "runs" / "20260101T000001_greenlee_bbbbbbbb" / "result.json").exists()


def test_result_json_is_valid_json_with_non_finite_numbers(tmp_path):
    """NaN (for example a relative bias with reference 0) must not make the archive unreadable by json."""
    store = ResultStore(tmp_path)
    rec = _rec("20260101T000001_greenlee_cccccccc")
    rec["analysis"]["accuracy"] = analysis.accuracy_vs_reference([1.0, 2.0], reference_a=0.0)
    store.save_run(rec)
    loaded = store.load_run("cccccccc")
    assert math.isnan(loaded["analysis"]["accuracy"]["relative_bias"])
    json.loads((tmp_path / "runs" / rec["run_id"] / "result.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------ verdict rules
def _analysis(success_rate=1.0, out_of_range=0, count=10):
    return {"measurement": {"count": count, "out_of_range_count": out_of_range},
            "reliability": {"success_rate": success_rate}}


def test_verdict_passes_a_clean_run(framework):
    assert framework._verdict(_analysis()) == {"status": "PASS", "reasons": []}


def test_verdict_fails_on_success_rate_alone(framework):
    v = framework._verdict(_analysis(success_rate=0.9))
    assert v["status"] == "FAIL" and len(v["reasons"]) == 1 and "success rate 90.0%" in v["reasons"][0]


def test_verdict_fails_on_out_of_range_alone(framework):
    v = framework._verdict(_analysis(out_of_range=1))
    assert v["status"] == "FAIL" and len(v["reasons"]) == 1 and "outside the expected range" in v["reasons"][0]


def test_verdict_fails_when_nothing_was_measured(framework):
    v = framework._verdict({"measurement": {"count": 0}, "reliability": {"success_rate": 1.0}})
    assert v == {"status": "FAIL", "reasons": ["no valid measurements"]}


def test_verdict_lists_every_broken_rule(framework):
    v = framework._verdict(_analysis(success_rate=0.5, out_of_range=3))
    assert v["status"] == "FAIL" and len(v["reasons"]) == 2


def test_verdict_follows_the_configured_acceptance_criteria(framework):
    framework.config["analysis"]["acceptance"].update(min_success_rate=0.5, max_out_of_range=2)
    assert framework._verdict(_analysis(success_rate=0.5, out_of_range=2))["status"] == "PASS"
    assert framework._verdict(_analysis(success_rate=0.49))["status"] == "FAIL"
    assert framework._verdict(_analysis(out_of_range=3))["status"] == "FAIL"


# ------------------------------------------------------- config / logger edges
def test_config_file_must_be_a_mapping(tmp_path):
    from ammeter_framework.utils.config import ConfigError, load_config
    bad = tmp_path / "list.yaml"
    bad.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="must be a mapping"):
        load_config(bad)


def test_config_without_any_ammeter_is_rejected():
    from ammeter_framework.utils.config import ConfigError, load_config
    with pytest.raises(ConfigError, match="at least one ammeter"):
        load_config(None, {"ammeters": None})


def test_logger_writes_every_level_to_the_file(tmp_path):
    from pathlib import Path

    from ammeter_framework.utils.logger import TestLogger
    log = TestLogger("levels", log_dir=str(tmp_path))
    log.debug("d-msg")
    log.info("i-msg")
    log.warning("w-msg")
    log.error("e-msg")
    log.close()
    text = Path(log.log_file).read_text(encoding="utf-8")
    for level, msg in (("DEBUG", "d-msg"), ("INFO", "i-msg"), ("WARNING", "w-msg"), ("ERROR", "e-msg")):
        assert level in text and msg in text


# ------------------------------------------------ per-ammeter acceptance criteria
def test_per_ammeter_acceptance_overrides_only_that_ammeter(framework):
    framework.config["analysis"]["acceptance"].update(min_success_rate=1.0, max_out_of_range=0)
    framework.config["ammeters"]["greenlee"]["acceptance"] = {"min_success_rate": 0.5}
    bad = _analysis(success_rate=0.6)
    assert framework._verdict(bad, "greenlee")["status"] == "PASS"     # relaxed for greenlee
    assert framework._verdict(bad, "entes")["status"] == "FAIL"        # global rule elsewhere
    assert framework._verdict(bad)["status"] == "FAIL"                 # no ammeter: global rule


def test_per_ammeter_acceptance_merges_key_by_key(framework):
    framework.config["analysis"]["acceptance"].update(min_success_rate=1.0, max_out_of_range=2)
    framework.config["ammeters"]["greenlee"]["acceptance"] = {"min_success_rate": 0.5}
    assert framework.acceptance_for("greenlee") == {"min_success_rate": 0.5, "max_out_of_range": 2}
    assert framework.acceptance_for("entes") == {"min_success_rate": 1.0, "max_out_of_range": 2}
    assert framework.acceptance_for() == {"min_success_rate": 1.0, "max_out_of_range": 2}


def test_stricter_per_ammeter_rule_can_fail_a_run_the_global_rule_accepts(framework):
    framework.config["analysis"]["acceptance"].update(min_success_rate=0.5, max_out_of_range=5)
    framework.config["ammeters"]["circutor"]["acceptance"] = {"max_out_of_range": 0}
    one_bad = _analysis(out_of_range=1)
    assert framework._verdict(one_bad, "entes")["status"] == "PASS"
    v = framework._verdict(one_bad, "circutor")
    assert v["status"] == "FAIL" and "outside the expected range" in v["reasons"][0]
