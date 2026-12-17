# Ammeter Test Framework

[![tests](https://github.com/AlfredoCSharp/ammeter-test-framework/actions/workflows/ci.yml/badge.svg)](https://github.com/AlfredoCSharp/ammeter-test-framework/actions/workflows/ci.yml)

A configuration-driven Python framework for testing current-measurement devices.
It drives three emulated ammeters (Greenlee, ENTES, CIRCUTOR) through **one
unified API**, samples them on a precise schedule, analyses the readings,
gives each run a PASS/FAIL verdict, archives every run with a unique ID, and
compares the meters against each other. Faults can be injected into the
emulators to show how the framework handles a misbehaving device.

- **Design decisions and fixes to the provided code:** [docs/DESIGN.md](docs/DESIGN.md)
- **Original assignment:** [Exam/ammeter-test-specification.md](Exam/ammeter-test-specification.md) (official PDF: [Exam/ammeter-test-specification.pdf](Exam/ammeter-test-specification.pdf), same content)
- **Sample output:** [sample_results/](sample_results/)

---

## Requirements checklist

Every item of the [assignment](Exam/ammeter-test-specification.md) and where it is done.
The full requirement-to-test mapping is in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

| Requirement | Where it is done | Verified by |
|---|---|---|
| Make `main.py` work and return data | `main.py`, fixes listed in [DESIGN.md §1](docs/DESIGN.md) | `test_regression.py` (one test per fixed bug) |
| Document installed libraries | [Libraries](#libraries): only `pyyaml` is required | `test_regression_requirements_have_no_unused_heavy_libraries` |
| **1. Unified measurement API** (3 ammeter types, consistent results) | `AmmeterClient.measure()` returns amperes or raises a typed `MeasurementError`; vendor details only in config | `test_client.py`, `test_emulators.py`, `test_framework.py` |
| **2. Sampling**: count, duration, frequency, precise timing | `SamplingPlan` (any two of the three) and a drift-free `Sampler` on an absolute schedule | `test_sampler.py` (fake clock + real clock), `test_cli.py` |
| **3. Analysis**: mean, median, std dev, min, max | `analysis.describe()` and more (CV, 95% CI, outliers, expected range) | `test_analysis.py`, `test_edge_cases.py` |
| Bonus: visualisation, performance consistency | `ammeter_framework/reporting/plots.py`; drift via Theil-Sen slope and a permutation test | `test_analysis.py`, `test_edge_cases_integration.py` |
| **4. Result management**: unique ID, metadata, retrieval, comparison | `ResultStore`: `run_id`, `result.json`, `index.jsonl`, `list`/`show`/`compare` | `test_results_and_config.py`, `test_cli.py` |
| **5. Accuracy** (bonus): compare types, relative accuracy, most reliable | `analysis.compare()`: reliability score, Welch t, Cohen's d, accuracy vs a reference | `test_analysis.py`, `test_edge_cases.py` |
| Comprehensive error handling | Typed errors, retries, timeouts, config validation, exit codes 0/1/2 ([DESIGN.md §4](docs/DESIGN.md)) | `test_client.py`, `test_cli.py`, `test_edge_cases*.py` |
| Clear, informative reporting | `report.md` per run and per session, console summaries | `test_edge_cases.py`, `test_framework.py` |
| Bonus: pytest integration | `ammeter_framework/pytest_plugin.py`: fixtures and a `pytest11` entry point ([pytest fixtures](#pytest-fixtures)) | `test_pytest_plugin.py` |
| Extensibility | A fourth ammeter = one class + one registry line + one config block ([below](#adding-a-fourth-ammeter)) | `test_fourth_ammeter_needs_one_class_one_registration_and_one_config_block` |
| Bonus: error simulation | `ammeter_framework/simulation/faults.py` (drop, corrupt, delay, spike; seeded) | `test_faults.py` |
| Bonus: configuration-driven | `config/config.yaml`, strictly validated at start-up (typos, types, ranges, duplicate ports); overridable by `AMMETER__*` env vars and `--set` | `test_results_and_config.py` |
| Fix errors in the provided code and explain | [DESIGN.md §1](docs/DESIGN.md): 12 fixes plus bugs found while testing | `test_regression.py` (one test per fix); `test_hang_guard.py` (a deliberately hanging test is killed fast, with the stuck stack in the output) |
| Minimal dependencies, cross-platform | Standard library + `pyyaml`; CI on Windows, Ubuntu, macOS | GitHub Actions workflow |
| README, sample results, design notes | This file, [sample_results/](sample_results/), [docs/DESIGN.md](docs/DESIGN.md) | - |

---

## How it fits together

```mermaid
flowchart LR
    cfg[config.yaml] --> fw[AmmeterTestFramework]
    cli[run_tests.py] --> fw
    fw -->|autostart| em[Emulators: Greenlee, ENTES, CIRCUTOR]
    fw --> cl[AmmeterClient<br/>measure to amperes]
    cl <-->|TCP, one request per reading| em
    fw --> sm[Sampler<br/>drift-free schedule]
    sm --> cl
    sm --> an[analysis<br/>statistics, drift, timing]
    an --> vd[Verdict<br/>PASS / FAIL]
    an --> cmp[Comparison<br/>reliability, Welch t, Cohen d]
    vd --> st[ResultStore<br/>result.json + index.jsonl]
    cmp --> st
    st --> rep[report.md and plots]
    fi[FaultInjector<br/>optional] -.->|wraps| em
```

Each box is a module that can be used and tested on its own; see
[docs/DESIGN.md](docs/DESIGN.md#2-architecture) for the reasoning.

---

## Quick start

Requires Python 3.10+ (developed and tested on Python 3.13, Windows 11).

```sh
pip install -r requirements.txt   # or, as an installable package: pip install -e ".[dev]"

python main.py                 # the original demo, fixed: one reading from each ammeter
python run_tests.py run        # full test session: all ammeters + comparison
python -m pytest               # 325 automated tests, about 70 s (about 15 s with `-m "not slow"`)
```

### Libraries

| Library | Why | Required? |
|---|---|---|
| `pyyaml` | reads `config/*.yaml` | **yes** (the only one I installed for this task) |
| `matplotlib` | plots | optional: without it, plots are skipped with a warning |
| `pytest` | test suite | only for running the tests |
| `pytest-cov` | coverage report | optional: only for `python -m pytest --cov` |
| `ruff`, `mypy`, `types-PyYAML` | static checks | optional: development only (see [Static checks](#static-checks)) |

The project is also a standard package ([pyproject.toml](pyproject.toml)): `pip install -e .`
installs `ammeter_framework` and the provided `Ammeters` emulators with only `pyyaml`; the extras
`[plots]`, `[test]`, `[lint]` and `[dev]` (all three) add the optional libraries.

All statistics use the Python standard library (`statistics`, `math`), so
`numpy`, `scipy`, `pandas` and `seaborn` from the original `requirements.txt`
were removed (the spec asks to minimise external dependencies).

---

## Usage

### Command line (`run_tests.py`)

```sh
python run_tests.py run                           # all ammeters, sampling from config.yaml
python run_tests.py run -a greenlee               # one ammeter
python run_tests.py run -a entes -a circutor      # a subset
python run_tests.py run -n 100 -f 20              # 100 measurements at 20 Hz
python run_tests.py run -d 5 -f 10                # 5 seconds at 10 Hz (= 50 measurements)
python run_tests.py run -n 30 -d 3                # 30 measurements over 3 s (= 10 Hz)
python run_tests.py run -t nightly --no-plots     # tag the runs, skip plots
python run_tests.py run --set testing.request.timeout_seconds=0.5 --set analysis.acceptance.min_success_rate=0.9

python run_tests.py --config config/error_simulation.yaml run   # with fault injection

python run_tests.py list                          # archived runs, newest first
python run_tests.py list -a entes --tag nightly   # filtered
python run_tests.py show <run_id>                 # report of one run (the 8-char suffix is enough)
python run_tests.py compare <run_id> <run_id>     # historical runs side by side
```

Exit code: `0` = every run passed, `1` = at least one run failed its acceptance
criteria, `2` = configuration or infrastructure error. This makes it usable
directly in CI.

### Python API

```python
from ammeter_framework.testing.test_framework import AmmeterTestFramework

with AmmeterTestFramework("config/config.yaml") as fw:          # starts emulators as needed
    record = fw.run_test("greenlee", measurements_count=50, sampling_frequency_hz=10)
    print(record["verdict"], record["analysis"]["measurement"]["mean"])

    session = fw.run_all()                                        # every ammeter + comparison
    print(session["comparison"]["most_reliable"])

    old = fw.store.list_runs(ammeter="entes")                     # history
```

`examples/run_tests.py` is a minimal API example (`python -m examples.run_tests`).

### pytest fixtures

The framework is also a pytest plugin ([ammeter_framework/pytest_plugin.py](ammeter_framework/pytest_plugin.py)),
so ammeter checks can be written as ordinary pytest tests:

```python
from ammeter_framework.pytest_plugin import assert_run_passed

def test_greenlee_passes_a_short_run(ammeter_run):
    record = ammeter_run("greenlee", measurements_count=10, sampling_frequency_hz=20)
    assert_run_passed(record)              # on FAIL the message gives the run_id and the reasons

def test_every_ammeter_passes(ammeter_name, ammeter_run):   # one test per configured ammeter
    assert_run_passed(ammeter_run(ammeter_name))

def test_a_single_reading(ammeter_client):
    assert 5.0 <= ammeter_client("entes").measure() <= 200.0
```

| Fixture | Scope | What it gives |
|---|---|---|
| `ammeter_run` | test | `ammeter_run(name, **sampling)`: samples, judges and archives one run; returns the record |
| `ammeter_client` | test | `ammeter_client(name)`: an `AmmeterClient` for single readings |
| `ammeter_name` | test | parametrizes the test over every ammeter in the config file (an explicit `parametrize` wins) |
| `ammeter_test_framework` | session | the shared `AmmeterTestFramework`; emulators start once and stop at the end |
| `ammeter_config_overrides` | session | config overrides (highest precedence); extend it in a `conftest.py` to change settings |

Options: `--ammeter-config PATH` (default: ini option `ammeter_config`, else `config/config.yaml`) and
`--ammeter-results-dir PATH` (by default runs are archived in a pytest temporary folder, so tests
leave nothing behind). Each run's `run_id` and verdict are added to the test's properties, so they
appear in `--junitxml` reports, and a short "ammeter runs" list is printed at the end.

The plugin loads automatically once the package is installed (`pip install -e .`, through a
`pytest11` entry point); in a checkout, the root [conftest.py](conftest.py) loads it.
Try it with `python -m pytest examples/test_with_fixtures.py -v`.

---

## Configuration (`config/config.yaml`)

Everything is configuration-driven. Any key you leave out falls back to the
defaults in `ammeter_framework/utils/config.py`. Invalid values are rejected at start-up with
a message that names the key.

| Section | What it controls |
|---|---|
| `testing.sampling` | any **two** of `measurements_count`, `total_duration_seconds`, `sampling_frequency_hz`; the third is derived (all three must agree if given) |
| `testing.request` | host, per-request timeout, retries, retry delay |
| `emulators` | auto-start the emulators in background threads; start-up timeout |
| `ammeters.<name>` | `port`, `command`, `expected_range_a` (physically possible range, used for validation), optional `acceptance` (see below) |
| `analysis` | outlier z-threshold, optional `reference_current_a` (enables accuracy metrics), `acceptance` criteria, `visualization` |
| `result_management` | results folder, whether to store raw samples |
| `error_simulation` | fault-injection probabilities and seed |

### Per-ammeter acceptance criteria

`analysis.acceptance` is the default for every meter. An ammeter can override any subset of it, and
the rest still comes from the default:

```yaml
analysis:
  acceptance: {min_success_rate: 1.0, max_out_of_range: 0}
ammeters:
  greenlee:                       # noisy, long-tailed meter: tolerate 5 % lost samples
    acceptance: {min_success_rate: 0.95}
```

The same works from the command line: `--set ammeters.greenlee.acceptance.min_success_rate=0.95`.
Each run's archived `metadata.acceptance` records the criteria it was judged against.

### Overriding values without editing the file

Precedence, lowest to highest: **built-in defaults < YAML file < `AMMETER__*` environment variables < `--set`**
(the sampling flags `-n`, `-d`, `-f` apply per run on top of all of these).

```sh
# --set section.key=value (repeatable; value is parsed as YAML: 5, 0.5, true, null, [1, 9])
python run_tests.py run --set testing.request.timeout_seconds=0.5 --set analysis.visualization.enabled=false
python run_tests.py run --set "ammeters.entes.expected_range_a=[10, 150]"

# environment: AMMETER__ + the key path with "__" between levels (names are case-insensitive)
AMMETER__RESULT_MANAGEMENT__RESULTS_DIR=/data/ci-run-42 python run_tests.py run        # bash
$env:AMMETER__TESTING__REQUEST__HOST = "10.0.0.5"; python run_tests.py run             # PowerShell
```

`--set` works on `run`, `list`, `show` and `compare` (so `list --set result_management.results_dir=...`
reads another archive). Overrides go through the same strict validation as the file: a typo such as
`--set analysis.acceptance.min_success_rat=1` is rejected with a "did you mean" hint, and a bad
environment value names the variable. Exit code 2 in both cases. (`AMMETER_TEST_TIMEOUT`, the test
hang limit, is unrelated: it has a single underscore.)

---

## What a run produces

```
results/
├── index.jsonl                          one summary line per run (fast listing / filtering)
├── runs/<run_id>/
│   ├── result.json                      metadata, config used, every raw sample, full analysis, verdict
│   ├── report.md                        human-readable summary
│   ├── time_series.png                  readings, mean ±1σ, outliers, rolling median, drift trend, failed samples
│   ├── histogram.png                    distribution (log-spaced bins when the data is very skewed)
│   └── timing.png                       sampling interval vs the planned period, and request latency
└── comparisons/<comparison_id>/
    ├── comparison.json                  ranking, pairwise statistics, links to the run IDs
    ├── comparison.png                   box plots: absolute (log scale) and relative spread
    ├── dashboard.png                    ECDF overlay, normalised time series, reliability score and success rate
    └── report.md                        the whole session in one page
```

`run_id` looks like `20261217T150416_entes_e514051c`: UTC timestamp + ammeter + random suffix.
It's unique, sorts by time, and is readable.

### Metrics per run

- **Measurement:** count, mean, median, standard deviation, min, max, range,
  coefficient of variation (CV), standard error, 95% confidence interval of the
  mean, outliers (|z| > 3), readings outside the expected range
- **Timing:** planned vs. achieved frequency, interval jitter, maximum lateness, request latency
- **Consistency (drift):** robust, median-based estimates (Theil–Sen slope, first-half vs. second-half
  median shift) plus a permutation test that says whether the drift is statistically significant
- **Reliability:** success rate and failures by error type
- **Accuracy** (only when `reference_current_a` is set): bias, relative bias, RMSE, MAE
- **Verdict:** PASS/FAIL against `analysis.acceptance` (minimum success rate, maximum out-of-range readings), optionally overridden per ammeter; the criteria used are stored in `metadata.acceptance`

### Cross-ammeter comparison

A reliability score from 0 to 100 (50% precision = 1/(1+CV), 30% success
rate, 20% range validity), a precision ranking, an accuracy ranking when a
reference is given, and pairwise Welch's t-statistic and Cohen's d. See
[docs/DESIGN.md](docs/DESIGN.md#accuracy-assessment) for why "accuracy" needs
a reference value.

---

## Sample results

[sample_results/](sample_results/) holds two real sessions produced by this code:

| Session | Command | Outcome |
|---|---|---|
| Normal | `run_tests.py run -n 100 -f 20 -t sample` | all PASS, about 20.0 Hz achieved, jitter about 0.2 ms, no significant drift. [Report](sample_results/comparisons/20261217T150427_b64be592/report.md) |
| Faults injected | `run_tests.py --config config/error_simulation.yaml run -t sample-faults` | all FAIL as intended: drops and corruption counted as `InvalidResponseError`, delays as `AmmeterTimeoutError`, spikes flagged as outliers or out-of-range. [Report](sample_results/comparisons/20261217T150443_396d3818/report.md) |

One reading series (ENTES, 5 s at 20 Hz) and the cross-ammeter comparison from the normal session:

![ENTES readings over time](sample_results/runs/20261217T150416_entes_e514051c/time_series.png)

![Comparison of the three ammeters](sample_results/comparisons/20261217T150427_b64be592/comparison.png)

![Comparison dashboard](sample_results/comparisons/20261217T150427_b64be592/dashboard.png)

![Greenlee timing](sample_results/runs/20261217T150409_greenlee_b2573397/timing.png)

The three meters measure different ranges, so the left panel uses a log scale and the right panel divides each series by its own mean. Greenlee's long tail of high readings comes from dividing by a resistance as small as 0.1 ohm.

---

## Test strategy

The suite follows the test pyramid, with a marker for each layer
(see [docs/TEST_PLAN.md](docs/TEST_PLAN.md) for the traceability table and the known gaps):

| Layer | Marker | What it proves | Speed |
|---|---|---|---|
| Unit | `unit` | Logic is right without any network: statistics against known values, a fake clock for the sampler, parsing, config, archive on a temp folder | about 1 s |
| Integration | `integration` | The client, framework and emulators work together over real TCP sockets on free ports, including rude devices and fault injection | about 15 s |
| End to end | `e2e` | `python run_tests.py ...` as a subprocess: exit codes 0/1/2, options, output files | about 35 s |

Two more markers cut across the layers: `regression` (a guard for each bug fixed
in the provided code) and `slow` (needs the wall clock or starts subprocesses).

How the tests stay reliable: the emulators run on ephemeral ports and results go to a
temp folder, so tests never collide with each other or with a running demo; the
emulators' random readings are checked by ranges and properties, not exact values;
faults use seeds; timing logic is tested with a fake clock and only one test uses the
real clock; and a hang guard (`tests/hang_guard.py`) ends the run with a stack dump if any test exceeds 60 s (`AMMETER_TEST_TIMEOUT` changes the limit, `@pytest.mark.hang_limit(n)` sets it per test), so a stuck test can never block the suite or CI. This matters here because the original bug in the provided code was a client that waited forever.

## Tests

```sh
python -m pytest                    # whole suite
python -m pytest -m unit            # pure logic, no network (under 1 s)
python -m pytest -m integration     # real sockets + emulators
python -m pytest -m e2e             # the run_tests.py command line as a real subprocess (about 30 s)
python -m pytest -m "not slow"      # skip wall-clock-dependent tests
python -m pytest -m regression      # guards for the bugs fixed in the provided code
python -m pytest -k faults          # one area, by name
```

Every test carries one layer marker (`unit`, `integration` or `e2e`); a test
without one makes the run stop at collection, and unknown markers are errors
(`--strict-markers`). The markers are registered in `pytest.ini`.

Continuous integration ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the suite on Windows, Ubuntu and macOS with Python 3.10 and 3.13 on every push and pull request.

The full test plan, with a requirement-to-test traceability table and the list of known gaps, is in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

The emulators run on free (ephemeral) ports and results go to a temp folder,
so the tests never clash with a running `main.py` and leave nothing behind.

| File | Covers |
|---|---|
| `test_emulators.py` | each device: protocol, readings within the physically possible range, unknown commands, a client that disconnects, port conflicts |
| `test_client.py` | response parsing (empty, garbage, NaN, inf), connection refused, timeout on a hung device, retry logic |
| `test_sampler.py` | sampling-plan arithmetic and validation, no drift (with a fake clock), handling of overruns, errors don't stop a run, real-time accuracy |
| `test_analysis.py` | statistics against known values, outliers, drift (including not mistaking outliers for drift), accuracy, comparison ranking |
| `test_results_and_config.py` | archive round-trip, filters, unique IDs, corrupt index lines, atomic writes; config validation |
| `test_faults.py` | each injected fault surfaces as the right error; reproducibility with a seed |
| `test_framework.py` | end to end per ammeter, `run_all`, error simulation turns the verdict to FAIL, CLI |
| `test_cli.py` | `run_tests.py` started as a subprocess: exit codes 0/1/2, sampling options, list/show/compare, output files, clean error messages |
| `test_edge_cases.py` | boundary and degenerate inputs without network: statistics, `timing_stats`, Welch/Cohen, `compare`, sampler limits, verdict rules, report text, archive under failure |
| `test_edge_cases_integration.py` | rude devices (reset, malformed replies), parallel clients and writers, all-failed session, a fourth ammeter, the shipped fault profile, plots and `report.md` |
| `test_regression.py` | one test per bug fixed in the provided code (see DESIGN.md section 1) |
| `test_pytest_plugin.py` | the pytest fixtures, run with pytest inside pytest (`pytester`): parametrizing over the config, session sharing, JUnit properties, results folder, conftest overrides, a bad config, the example file |

---

## Coverage

```sh
python -m pytest --cov            # coverage with branches, missing lines listed; fails below 90%
python -m pytest --cov --cov-report=html   # browsable report in htmlcov/
```

Settings are in [.coveragerc](.coveragerc); a normal `python -m pytest` does not measure anything.
At the time of writing: **94.5%** (line + branch) over `ammeter_framework/`, `Ammeters/`, `run_tests.py` and `main.py`,
and CI fails below 90%. Two honest caveats:

- Commands that the tests start as **subprocesses** (`test_cli.py`, the `main.py` demo test) are not
  measured. That is why `main.py` shows 25% although a test runs it end to end, and why part of
  `run_tests.py` shows as uncovered.
- Coverage says which lines ran, not whether the assertions are good. The traceability table in
  [docs/TEST_PLAN.md](docs/TEST_PLAN.md) is the check on what is actually verified.

---

## Static checks

```sh
ruff check .      # pyflakes, bugbear, pycodestyle, import order
mypy              # type check of ammeter_framework/, Ammeters/, run_tests.py, main.py
```

Both are configured in [pyproject.toml](pyproject.toml) and run as the `lint` job in CI. Ruff uses the
bug-finding rule sets only; line length and code formatting are not enforced, so adopting it did not
rewrite every file.

---

## Project structure

```
Ammeters/                   provided emulators (bugs fixed; see docs/DESIGN.md)
config/
  config.yaml               default configuration
  error_simulation.yaml     fault-injection profile
ammeter_framework/
  testing/
    ammeter_client.py       unified measurement API + error types
    sampler.py              sampling plan + drift-free scheduler
    analysis.py             statistics, consistency, comparison
    results.py              result archive
    emulators.py            starts/stops emulators; name -> class registry
    test_framework.py       orchestration + verdict
  simulation/faults.py      fault injection
  pytest_plugin.py          pytest fixtures (ammeter_run, ammeter_client, ammeter_name, ...)
  reporting/                text reports, plots
  utils/                    config loading/validation, logger
tests/                      pytest suite
examples/                   Python API example, tests written with the pytest fixtures
run_tests.py                command-line interface
main.py                     original demo (fixed)
sample_results/             example output
docs/DESIGN.md              design decisions and fixes
pyproject.toml              package metadata, Ruff and mypy settings
LICENSE                     MIT
```

### Adding a fourth ammeter

1. Write an emulator class (subclass `AmmeterEmulatorBase`: `get_current_command` + `measure_current`).
2. Register it in `EMULATOR_CLASSES` in `ammeter_framework/testing/emulators.py`.
3. Add a block under `ammeters:` in `config.yaml` (port, command, expected range).

The framework code doesn't change. For a real device you'd skip steps 1 and 2
and set `emulators.autostart: false`.

---

## Ammeter emulators (provided)

| Ammeter | Port | Command | Measurement method | Physical range |
|---|---|---|---|---|
| Greenlee | 5000 | `MEASURE_GREENLEE -get_measurement` | Ohm's law: I = V / R, V 1–10 V, R 0.1–100 Ω | 0.01 – 100 A |
| ENTES | 5001 | `MEASURE_ENTES -get_data` | Hall effect: I = B · K, B 0.01–0.1 T, K 500–2000 | 5 – 200 A |
| CIRCUTOR | 5002 | `MEASURE_CIRCUTOR -get_measurement` | Rogowski coil: I = Σ V·Δt, 10 samples, V 0.1–1 V, Δt 1–10 ms | 0.001 – 0.1 A |

---

## License

[MIT](LICENSE)
