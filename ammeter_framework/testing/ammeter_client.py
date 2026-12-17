"""
Unified measurement API.

Every ammeter, whatever its vendor protocol, is reached through the same
`AmmeterClient.measure()` call that returns a float in amperes or raises a
subclass of `MeasurementError`. Vendor differences (port, command, expected
range) live only in configuration.
"""
import math
import socket
import time
from dataclasses import dataclass
from typing import Optional, Tuple


class MeasurementError(Exception):
    """Base class for every failure to obtain a valid measurement."""


class AmmeterConnectionError(MeasurementError):
    """The ammeter could not be reached (refused, reset, unreachable)."""


class AmmeterTimeoutError(MeasurementError):
    """The ammeter did not answer within the timeout."""


class InvalidResponseError(MeasurementError):
    """The ammeter answered, but not with a usable number."""


@dataclass(frozen=True)
class AmmeterSpec:
    """Static description of one ammeter, built from the config."""
    name: str
    port: int
    command: bytes
    host: str = "localhost"
    expected_range_a: Optional[Tuple[float, float]] = None

    @classmethod
    def from_config(cls, name: str, spec: dict, host: str = "localhost") -> "AmmeterSpec":
        rng = spec.get("expected_range_a")
        command = spec["command"]
        return cls(
            name=name,
            port=int(spec["port"]),
            command=command.encode("utf-8") if isinstance(command, str) else command,
            host=spec.get("host", host),
            expected_range_a=(float(rng[0]), float(rng[1])) if rng else None,
        )


class AmmeterClient:
    """Sends one request per measurement, with timeout and retries."""

    def __init__(self, spec: AmmeterSpec, timeout_s: float = 2.0,
                 retries: int = 2, retry_delay_s: float = 0.05):
        self.spec = spec
        self.timeout_s = timeout_s
        self.retries = retries
        self.retry_delay_s = retry_delay_s

    def measure(self) -> float:
        """
        Return one current reading in amperes.
        Transient failures are retried `retries` times; the last error is raised.
        """
        last_error: Optional[MeasurementError] = None
        for attempt in range(self.retries + 1):
            try:
                return self._measure_once()
            except MeasurementError as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(self.retry_delay_s)
        assert last_error is not None
        raise last_error

    def _measure_once(self) -> float:
        try:
            # IPv4 explicitly: the emulators bind IPv4 only, and on Windows
            # create_connection("localhost") tries ::1 first and waits ~2 s
            # for it to fail on every request.
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(self.timeout_s)
                s.connect((self.spec.host, self.spec.port))
                s.sendall(self.spec.command)
                data = s.recv(1024)
        except socket.timeout as exc:
            raise AmmeterTimeoutError(
                f"{self.spec.name}: no response within {self.timeout_s}s") from exc
        except OSError as exc:
            raise AmmeterConnectionError(
                f"{self.spec.name}: cannot reach {self.spec.host}:{self.spec.port} ({exc})") from exc
        return self.parse_response(data)

    def parse_response(self, data: bytes) -> float:
        if not data:
            raise InvalidResponseError(f"{self.spec.name}: empty response")
        text = data.decode("utf-8", errors="replace").strip()
        try:
            value = float(text)
        except ValueError as exc:
            raise InvalidResponseError(f"{self.spec.name}: non-numeric response {text[:60]!r}") from exc
        if not math.isfinite(value):
            raise InvalidResponseError(f"{self.spec.name}: non-finite value {text!r}")
        return value
