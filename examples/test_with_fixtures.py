"""
Ammeter tests written with the project's pytest fixtures (ammeter_framework/pytest_plugin.py).

    python -m pytest examples/test_with_fixtures.py -v

The emulators start once for the session and stop at the end. Runs are archived in a pytest
temporary folder; add --ammeter-results-dir results to keep them.
"""
from ammeter_framework.pytest_plugin import assert_run_passed


def test_greenlee_passes_a_short_run(ammeter_run):
    record = ammeter_run("greenlee", measurements_count=10, sampling_frequency_hz=20)
    assert_run_passed(record)
    assert record["analysis"]["reliability"]["succeeded"] == 10


def test_every_ammeter_passes(ammeter_name, ammeter_run):
    # runs once per ammeter in the config file: test_every_ammeter_passes[greenlee], [entes], [circutor]
    assert_run_passed(ammeter_run(ammeter_name, measurements_count=10, sampling_frequency_hz=20))


def test_a_single_entes_reading_is_within_its_physical_range(ammeter_client):
    value = ammeter_client("entes").measure()
    assert 5.0 <= value <= 200.0  # Hall effect: I = B * K, B 0.01-0.1 T, K 500-2000
