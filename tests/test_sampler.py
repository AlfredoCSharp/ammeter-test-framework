import pytest

from ammeter_framework.testing.ammeter_client import AmmeterTimeoutError
from ammeter_framework.testing.analysis import theil_sen_slope
from ammeter_framework.testing.sampler import Sampler, SamplingConfigError, SamplingPlan


@pytest.mark.parametrize("kwargs, expected", [
    (dict(count=50, frequency_hz=10), (50, 10.0, 5.0)),
    (dict(count=50, duration_s=5), (50, 10.0, 5.0)),
    (dict(duration_s=5, frequency_hz=10), (50, 10.0, 5.0)),
    (dict(count=50, duration_s=5, frequency_hz=10), (50, 10.0, 5.0)),
    (dict(duration_s=0.3, frequency_hz=10), (3, 10.0, 0.3)),
], ids=["count+frequency", "count+duration", "duration+frequency", "all-three-agree", "short-duration"])
@pytest.mark.unit
def test_plan_resolution(kwargs, expected):
    plan = SamplingPlan.resolve(**kwargs)
    assert (plan.count, plan.frequency_hz, plan.duration_s) == pytest.approx(expected)


@pytest.mark.parametrize("kwargs, msg", [
    (dict(count=10), "at least two"),
    (dict(), "at least two"),
    (dict(count=100, duration_s=1, frequency_hz=10), "Inconsistent"),
    (dict(count=-1, frequency_hz=10), "positive"),
    (dict(count=10, frequency_hz=0), "positive"),
    (dict(count=2.5, frequency_hz=10), "integer"),
], ids=["only-count", "nothing", "all-three-disagree", "negative-count", "zero-frequency", "fractional-count"])
@pytest.mark.unit
def test_plan_rejects_bad_input(kwargs, msg):
    with pytest.raises(SamplingConfigError, match=msg):
        SamplingPlan.resolve(**kwargs)


class FakeClock:
    """Deterministic time: sleep() advances the clock; each measurement costs `cost` seconds."""
    def __init__(self, cost=0.0):
        self.now, self.cost = 0.0, cost

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


@pytest.mark.unit
def test_samples_follow_absolute_schedule_without_drift():
    clock = FakeClock()

    def measure():
        clock.now += 0.03  # 30 ms latency per request, period is 100 ms
        return 1.0

    result = Sampler(measure, clock, clock.sleep).run(SamplingPlan.resolve(count=20, frequency_hz=10))
    starts = [s.actual_s for s in result.samples]
    assert starts == pytest.approx([i * 0.1 for i in range(20)])  # latency does not accumulate
    assert all(s.latency_s == pytest.approx(0.03) for s in result.samples)


@pytest.mark.unit
def test_overrun_runs_next_sample_immediately_and_is_recorded():
    clock = FakeClock()

    def measure():
        clock.now += 0.25  # slower than the 0.1 s period
        return 1.0

    result = Sampler(measure, clock, clock.sleep).run(SamplingPlan.resolve(count=3, frequency_hz=10))
    lateness = [s.actual_s - s.scheduled_s for s in result.samples]
    assert lateness == pytest.approx([0.0, 0.15, 0.3])


@pytest.mark.unit
def test_errors_are_recorded_and_sampling_continues():
    clock = FakeClock()
    seq = iter([1.0, AmmeterTimeoutError("t/o"), 3.0])

    def measure():
        v = next(seq)
        if isinstance(v, Exception):
            raise v
        return v

    result = Sampler(measure, clock, clock.sleep).run(SamplingPlan.resolve(count=3, frequency_hz=100))
    assert result.values == [1.0, 3.0]
    assert len(result.errors) == 1 and "AmmeterTimeoutError" in result.errors[0].error


@pytest.mark.integration
@pytest.mark.slow
def test_real_timing_is_close_to_plan():
    """
    Wall-clock check with a trivial measurement: rate within 5% of the plan.

    The schedule logic is proven on a fake clock above; this test only checks that
    the real perf_counter/sleep pair keeps the rate on each OS. A busy machine (a
    shared CI runner) can wake the process tens of ms late, which the sampler cannot
    control, so:
    - the rate is the Theil-Sen slope of the start times (median of pairwise slopes),
      not first-to-last, so one late wake-up cannot decide the result;
    - OS noise only ever makes samples late, so the best of 3 attempts measures the
      sampler rather than the machine's load. A sampler that is really off fails all 3.
    """
    plan = SamplingPlan.resolve(count=21, frequency_hz=50)
    rates = []
    for _ in range(3):
        result = Sampler(lambda: 1.0).run(plan)
        rate = 1.0 / theil_sen_slope([s.actual_s for s in result.samples])
        rates.append(rate)
        if rate == pytest.approx(50, rel=0.05):
            return
    pytest.fail(f"achieved rates {[round(r, 2) for r in rates]} Hz, none within 5% of 50 Hz")
