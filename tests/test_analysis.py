import statistics

import pytest

from ammeter_framework.testing import analysis
from ammeter_framework.testing.sampler import Sample, SamplingPlan, SamplingResult

VALUES = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]

pytestmark = pytest.mark.unit


def test_describe_matches_reference_statistics():
    d = analysis.describe(VALUES)
    assert d["count"] == 8
    assert d["mean"] == pytest.approx(5.0)
    assert d["median"] == pytest.approx(4.5)
    assert d["std_dev"] == pytest.approx(statistics.stdev(VALUES))
    assert (d["min"], d["max"], d["range"]) == (2.0, 9.0, 7.0)
    assert d["cv"] == pytest.approx(d["std_dev"] / 5.0)
    assert d["ci95_low"] < 5.0 < d["ci95_high"]


def test_describe_edge_cases():
    assert analysis.describe([]) == {"count": 0}
    single = analysis.describe([3.0])
    assert single["std_dev"] == 0.0 and single["ci95_low"] is None


def test_outliers_and_range():
    values = [1.0] * 20 + [50.0]
    d = analysis.describe(values, outlier_z=3.0, expected_range=(0.5, 10.0))
    assert d["outlier_count"] == 1
    assert d["out_of_range_count"] == 1


def test_t_critical():
    assert analysis.t_critical_95(1) == pytest.approx(12.706)
    assert analysis.t_critical_95(11) == pytest.approx(2.179)
    assert analysis.t_critical_95(10_000) == pytest.approx(1.96)


def test_consistency_detects_drift():
    rising = [float(i) for i in range(20)]
    c = analysis.consistency(rising)
    assert c["trend_slope_a_per_sample"] == pytest.approx(1.0)
    assert c["half_shift_ratio"] > 0
    flat = analysis.consistency([5.0] * 20)
    assert flat["trend_slope_a_per_sample"] == pytest.approx(0.0)


def test_consistency_is_not_fooled_by_outliers():
    """A stable signal with a few huge spikes late in the run is not drift."""
    values = [1.0, 1.1, 0.9, 1.0] * 10
    values[30], values[35], values[38] = 50.0, 80.0, 60.0
    c = analysis.consistency(values)
    assert abs(c["half_shift_ratio"]) < 0.05
    assert abs(c["trend_over_run_ratio"]) < 0.05
    # the mean-based version would report a large shift for the same data
    mean_shift = (statistics.fmean(values[20:]) - statistics.fmean(values[:20])) / statistics.fmean(values)
    assert mean_shift > 1.0


def test_drift_significance():
    import random
    rng = random.Random(1)
    noisy_stable = [rng.lognormvariate(0, 1) for _ in range(100)]   # long-tailed, but no drift
    assert analysis.consistency(noisy_stable)["drift_detected"] is False

    step = [rng.gauss(1.0, 0.1) for _ in range(50)] + [rng.gauss(1.5, 0.1) for _ in range(50)]
    c = analysis.consistency(step)
    assert c["drift_detected"] is True and c["drift_p_value"] < 0.01

    assert analysis.drift_p_value(step) == analysis.drift_p_value(step)  # reproducible


def test_theil_sen_on_long_series_is_bounded_and_correct():
    values = [0.5 * i for i in range(5000)]  # thinned internally, slope stays exact
    assert analysis.theil_sen_slope(values) == pytest.approx(0.5)


def test_accuracy_vs_reference():
    acc = analysis.accuracy_vs_reference([9.0, 11.0, 10.5, 9.5], reference_a=10.0)
    assert acc["bias_a"] == pytest.approx(0.0)
    assert acc["rmse_a"] == pytest.approx((0.25 * (1 + 1 + 0.25 + 0.25)) ** 0.5)


def _result(values, fail=0):
    plan = SamplingPlan.resolve(count=len(values) + fail, frequency_hz=10)
    samples = [Sample(i, i * 0.1, i * 0.1, 0.001, v) for i, v in enumerate(values)]
    samples += [Sample(len(values) + j, 0, 0, 0.001, None, "AmmeterTimeoutError: x") for j in range(fail)]
    return SamplingResult(plan, samples, elapsed_s=1.0)


def test_analyze_reliability_section():
    a = analysis.analyze(_result([1.0, 2.0, 3.0], fail=1))
    assert a["reliability"]["success_rate"] == pytest.approx(0.75)
    assert a["reliability"]["error_types"] == {"AmmeterTimeoutError": 1}


def test_compare_ranks_precise_meter_first():
    precise = [10.0, 10.1, 9.9, 10.0, 10.05]
    noisy = [1.0, 30.0, 12.0, 2.0, 5.0]
    runs = {name: (v, analysis.analyze(_result(v), reference_a=10.0))
            for name, v in (("precise", precise), ("noisy", noisy))}
    cmp_ = analysis.compare(runs)
    assert cmp_["most_precise"] == "precise"
    assert cmp_["most_reliable"] == "precise"
    assert cmp_["most_accurate"] == "precise"
    assert cmp_["pairwise"][0]["pair"] == "precise vs noisy"


def test_identical_series_agree():
    v = [1.0, 2.0, 3.0, 4.0]
    assert analysis.welch_t(v, v) == pytest.approx(0.0)
    assert analysis.cohens_d(v, v) == pytest.approx(0.0)


def test_reliability_score_bounds():
    perfect = analysis.analyze(_result([5.0] * 10), expected_range=(1, 10))
    assert analysis.reliability_score(perfect) == pytest.approx(100.0)
    empty = analysis.analyze(_result([], fail=3))
    assert analysis.reliability_score(empty) == 0.0
