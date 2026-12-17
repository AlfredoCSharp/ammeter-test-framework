"""Error simulation: each injected fault surfaces as the right client error."""
import pytest

from ammeter_framework.simulation.faults import FaultInjector, FaultProfile
from ammeter_framework.testing.ammeter_client import (
    AmmeterClient,
    AmmeterSpec,
    AmmeterTimeoutError,
    InvalidResponseError,
)
from tests.conftest import COMMANDS


def _client(manager, profile, timeout_s=1.0):
    port = manager.start("greenlee", 0, FaultInjector(profile))
    return AmmeterClient(AmmeterSpec("greenlee", port, COMMANDS["greenlee"]), timeout_s=timeout_s, retries=0)


@pytest.mark.integration
def test_drop_gives_empty_response(emulator_manager):
    client = _client(emulator_manager, FaultProfile(drop_probability=1.0))
    with pytest.raises(InvalidResponseError, match="empty"):
        client.measure()


@pytest.mark.integration
def test_corrupt_gives_invalid_response(emulator_manager):
    client = _client(emulator_manager, FaultProfile(corrupt_probability=1.0))
    with pytest.raises(InvalidResponseError, match="non-numeric"):
        client.measure()


@pytest.mark.integration
def test_delay_longer_than_timeout_gives_timeout(emulator_manager):
    client = _client(emulator_manager, FaultProfile(delay_probability=1.0, delay_seconds=0.6), timeout_s=0.2)
    with pytest.raises(AmmeterTimeoutError):
        client.measure()


@pytest.mark.integration
def test_spike_multiplies_value(emulator_manager):
    client = _client(emulator_manager, FaultProfile(spike_probability=1.0, spike_factor=1000.0))
    assert client.measure() >= 0.01 * 1000  # greenlee minimum * factor


@pytest.mark.integration
def test_retries_recover_from_intermittent_faults(emulator_manager):
    port = emulator_manager.start("greenlee", 0, FaultInjector(FaultProfile(drop_probability=0.5, seed=1)))
    client = AmmeterClient(AmmeterSpec("greenlee", port, COMMANDS["greenlee"]), retries=10, retry_delay_s=0)
    assert all(client.measure() > 0 for _ in range(10))


@pytest.mark.unit
def test_fault_sequence_is_reproducible_with_seed():
    def pattern(seed):
        inj = FaultInjector(FaultProfile(drop_probability=0.3, seed=seed))
        handler = inj.wrap(lambda data: b"1.0")
        return [handler(b"x") for _ in range(50)]

    assert pattern(7) == pattern(7)
    assert pattern(7) != pattern(8)


@pytest.mark.unit
def test_inactive_profile():
    assert not FaultProfile().active
    assert FaultProfile(spike_probability=0.1).active
