"""
Measurement sampling.

A SamplingPlan is defined by any two of (count, duration, frequency); the
third is derived. If all three are given they must agree.

Timing: each sample i is scheduled at t0 + i / frequency on the monotonic
`perf_counter` clock (absolute deadlines, not "sleep(period)" after each
request), so request latency does not accumulate as drift. If a request
overruns its slot, the next one runs immediately and the overrun is recorded
as timing jitter.
"""
import math
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

from .ammeter_client import MeasurementError


class SamplingConfigError(ValueError):
    pass


@dataclass(frozen=True)
class SamplingPlan:
    count: int
    frequency_hz: float
    duration_s: float

    @property
    def period_s(self) -> float:
        return 1.0 / self.frequency_hz

    @classmethod
    def resolve(cls, count: Optional[int] = None, duration_s: Optional[float] = None,
                frequency_hz: Optional[float] = None, tolerance: float = 0.01) -> "SamplingPlan":
        given = sum(v is not None for v in (count, duration_s, frequency_hz))
        if given < 2:
            raise SamplingConfigError(
                "Specify at least two of measurements_count, total_duration_seconds, "
                "sampling_frequency_hz")
        for name, value in (("measurements_count", count), ("total_duration_seconds", duration_s),
                            ("sampling_frequency_hz", frequency_hz)):
            if value is not None and value <= 0:
                raise SamplingConfigError(f"{name} must be positive, got {value}")
        if count is not None and int(count) != count:
            raise SamplingConfigError(f"measurements_count must be an integer, got {count}")

        if count is None:
            assert duration_s is not None and frequency_hz is not None  # two of three were given
            count = max(1, math.floor(duration_s * frequency_hz + 1e-9))
        elif frequency_hz is None:
            assert duration_s is not None
            frequency_hz = count / duration_s
        elif duration_s is None:
            duration_s = count / frequency_hz
        else:
            expected = duration_s * frequency_hz
            if abs(expected - count) > max(1.0, tolerance * count):
                raise SamplingConfigError(
                    f"Inconsistent sampling: {count} samples at {frequency_hz} Hz take "
                    f"{count / frequency_hz:.3f}s, not {duration_s}s")
        assert frequency_hz is not None and duration_s is not None
        return cls(count=int(count), frequency_hz=float(frequency_hz), duration_s=float(duration_s))


@dataclass
class Sample:
    index: int
    scheduled_s: float          # planned offset from start
    actual_s: float             # real offset from start when the request was sent
    latency_s: float            # request round-trip time
    value_a: Optional[float]    # None when the measurement failed
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.value_a is not None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SamplingResult:
    plan: SamplingPlan
    samples: List[Sample] = field(default_factory=list)
    elapsed_s: float = 0.0

    @property
    def values(self) -> List[float]:
        return [s.value_a for s in self.samples if s.value_a is not None]

    @property
    def errors(self) -> List[Sample]:
        return [s for s in self.samples if not s.ok]


class Sampler:
    def __init__(self, measure: Callable[[], float],
                 clock: Callable[[], float] = time.perf_counter,
                 sleep: Callable[[float], None] = time.sleep):
        self._measure = measure
        self._clock = clock
        self._sleep = sleep

    def run(self, plan: SamplingPlan) -> SamplingResult:
        result = SamplingResult(plan=plan)
        t0 = self._clock()
        for i in range(plan.count):
            scheduled = i * plan.period_s
            wait = (t0 + scheduled) - self._clock()
            if wait > 0:
                self._sleep(wait)
            start = self._clock()
            value: Optional[float] = None
            error: Optional[str] = None
            try:
                value = self._measure()
            except MeasurementError as exc:
                error = f"{type(exc).__name__}: {exc}"
            end = self._clock()
            result.samples.append(Sample(index=i, scheduled_s=scheduled, actual_s=start - t0,
                                         latency_s=end - start, value_a=value, error=error))
        result.elapsed_s = self._clock() - t0
        return result
