"""
Error simulation (fault injection) on the emulator side.

A FaultInjector wraps an emulator's `handle_request` hook, so the emulator
code itself is untouched and faults look to the client exactly like real
device problems:

    drop     -> connection closed without a reply   (client: InvalidResponseError "empty")
    corrupt  -> garbage bytes instead of a number   (client: InvalidResponseError)
    delay    -> reply after `delay_seconds`         (client: AmmeterTimeoutError if > timeout)
    spike    -> a valid but wrong value x spike_factor (caught by analysis: outliers / range)

Each injector has its own seeded RNG, so a faulty run is reproducible.
"""
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from Ammeters.base_ammeter import AmmeterEmulatorBase


@dataclass
class FaultProfile:
    drop_probability: float = 0.0
    corrupt_probability: float = 0.0
    delay_probability: float = 0.0
    delay_seconds: float = 0.0
    spike_probability: float = 0.0
    spike_factor: float = 10.0
    seed: Optional[int] = None

    @classmethod
    def from_config(cls, cfg: dict) -> "FaultProfile":
        return cls(**{k: cfg[k] for k in cls.__dataclass_fields__ if k in cfg})

    @property
    def active(self) -> bool:
        return any((self.drop_probability, self.corrupt_probability,
                    self.delay_probability, self.spike_probability))


@dataclass
class FaultInjector:
    profile: FaultProfile
    injected: Dict[str, int] = field(default_factory=lambda: {"drop": 0, "corrupt": 0, "delay": 0, "spike": 0})

    def __post_init__(self):
        self._rng = random.Random(self.profile.seed)
        self._lock = threading.Lock()

    def _roll(self, p: float) -> bool:
        return p > 0 and self._rng.random() < p

    def wrap(self, handler: Callable[[bytes], Optional[bytes]]) -> Callable[[bytes], Optional[bytes]]:
        p = self.profile

        def faulty_handler(data: bytes) -> Optional[bytes]:
            with self._lock:
                drop, corrupt = self._roll(p.drop_probability), self._roll(p.corrupt_probability)
                delay, spike = self._roll(p.delay_probability), self._roll(p.spike_probability)
            if drop:
                self.injected["drop"] += 1
                return None
            if corrupt:
                self.injected["corrupt"] += 1
                return b"\x00\xffERR#"
            if delay:
                self.injected["delay"] += 1
                time.sleep(p.delay_seconds)
            response = handler(data)
            if spike and response is not None:
                try:
                    response = str(float(response) * p.spike_factor).encode("utf-8")
                    self.injected["spike"] += 1
                except ValueError:
                    pass
            return response

        return faulty_handler

    def attach(self, emulator: AmmeterEmulatorBase) -> AmmeterEmulatorBase:
        # Deliberate monkey-patch of the instance method: the emulator code stays untouched.
        emulator.handle_request = self.wrap(emulator.handle_request)  # type: ignore[method-assign, assignment]
        return emulator
