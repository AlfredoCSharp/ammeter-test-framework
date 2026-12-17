"""
Configuration loading.

The YAML file is merged over DEFAULT_CONFIG, so a config only needs to state
what differs from the defaults. Validation errors raise ConfigError with a
message that names the offending key.
"""
import copy
from pathlib import Path
from typing import Any, Dict, Optional, Union

import yaml


class ConfigError(ValueError):
    """Raised when the configuration is missing, malformed or inconsistent."""


DEFAULT_CONFIG: Dict[str, Any] = {
    "testing": {
        "sampling": {
            "measurements_count": 20,
            "total_duration_seconds": None,
            "sampling_frequency_hz": 10.0,
        },
        "request": {
            "host": "localhost",
            "timeout_seconds": 2.0,
            "retries": 2,
            "retry_delay_seconds": 0.05,
        },
    },
    "emulators": {
        "autostart": True,
        "startup_timeout_seconds": 5.0,
    },
    "ammeters": {
        "greenlee": {
            "port": 5000,
            "command": "MEASURE_GREENLEE -get_measurement",
            "expected_range_a": [0.01, 100.0],
        },
        "entes": {
            "port": 5001,
            "command": "MEASURE_ENTES -get_data",
            "expected_range_a": [5.0, 200.0],
        },
        "circutor": {
            "port": 5002,
            "command": "MEASURE_CIRCUTOR -get_measurement",
            "expected_range_a": [0.001, 0.1],
        },
    },
    "analysis": {
        "outlier_z_threshold": 3.0,
        "reference_current_a": None,
        "acceptance": {
            "min_success_rate": 1.0,
            "max_out_of_range": 0,
        },
        "visualization": {
            "enabled": True,
            "plot_types": ["time_series", "histogram", "timing", "comparison", "dashboard"],
        },
    },
    "result_management": {
        "results_dir": "results",
        "save_raw_samples": True,
    },
    "error_simulation": {
        "enabled": False,
        "seed": None,
        "drop_probability": 0.0,
        "corrupt_probability": 0.0,
        "delay_probability": 0.0,
        "delay_seconds": 0.0,
        "spike_probability": 0.0,
        "spike_factor": 10.0,
    },
}


def deep_merge(base: Dict[str, Any], override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return a new dict: `override` merged recursively over `base`."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(config_path: Optional[Union[str, Path]] = None,
                overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Load the YAML config (if given), merge it over the defaults, apply
    `overrides`, validate and return it.
    """
    user_config: Dict[str, Any] = {}
    if config_path is not None:
        path = Path(config_path)
        if not path.is_file():
            raise ConfigError(f"Config file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as f:
                user_config = yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
        if not isinstance(user_config, dict):
            raise ConfigError(f"Top level of {path} must be a mapping")

    config = deep_merge(DEFAULT_CONFIG, user_config)
    config = deep_merge(config, overrides)
    validate_config(config)
    return config


def _positive(value: Any, key: str, allow_none: bool = True) -> None:
    if value is None and allow_none:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ConfigError(f"'{key}' must be a positive number, got {value!r}")


def _probability(value: Any, key: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
        raise ConfigError(f"'{key}' must be a probability in [0, 1], got {value!r}")


def validate_config(config: Dict[str, Any]) -> None:
    sampling = config["testing"]["sampling"]
    _positive(sampling.get("measurements_count"), "testing.sampling.measurements_count")
    _positive(sampling.get("total_duration_seconds"), "testing.sampling.total_duration_seconds")
    _positive(sampling.get("sampling_frequency_hz"), "testing.sampling.sampling_frequency_hz")

    request = config["testing"]["request"]
    _positive(request["timeout_seconds"], "testing.request.timeout_seconds", allow_none=False)
    if not isinstance(request["retries"], int) or request["retries"] < 0:
        raise ConfigError("'testing.request.retries' must be a non-negative integer")

    ammeters = config.get("ammeters") or {}
    if not ammeters:
        raise ConfigError("'ammeters' must define at least one ammeter")
    for name, spec in ammeters.items():
        if not isinstance(spec, dict) or "port" not in spec or "command" not in spec:
            raise ConfigError(f"ammeter '{name}' needs 'port' and 'command'")
        port = spec["port"]
        if not isinstance(port, int) or not 0 <= port <= 65535:
            raise ConfigError(f"ammeter '{name}': invalid port {port!r}")
        rng = spec.get("expected_range_a")
        if rng is not None and (len(rng) != 2 or rng[0] >= rng[1]):
            raise ConfigError(f"ammeter '{name}': expected_range_a must be [low, high] with low < high")

    faults = config["error_simulation"]
    for key in ("drop_probability", "corrupt_probability", "delay_probability", "spike_probability"):
        _probability(faults[key], f"error_simulation.{key}")
