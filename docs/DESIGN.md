# Design decisions

## 1. Fixes to the provided code

The spec says: *"if you get an error in the code, please fix it and explain the fix."*

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | `main.py` | Emulators were started on ports 5001/5002/5003, but the README and config use 5000/5001/5002. | Ports aligned with the README. |
| 2 | `main.py` | Requests sent `b'MEASURE_GREENLEE'`, `b'MEASURE_ENTES'` and `b'MEASURE_CIRCUTOR'`. The emulators only respond to the full commands (`... -get_measurement` / `... -get_data`). | Full commands sent; they now come from one table (and from `config.yaml` in the framework). |
| 3 | `Circutor_Ammeter.py` | Expected `MEASURE_CIRCUTOR -get_measurement -current`, which contradicts the README (`MEASURE_CIRCUTOR -get_measurement`). | Command aligned with the README, which I treated as the specification. |
| 4 | `base_ammeter.py` | On an unknown command the server sent **nothing** but closed the connection only after `recv`, and the client had no timeout, so a typo in a command **hung the client forever**. This is why the requests in `main.py` "didn't work". | The server replies `ERROR: unknown command`, and every client has a timeout. |
| 5 | `base_ammeter.py` | An exception while handling one client (for example a reset connection) killed the server thread. | Each connection is handled in its own `try`, so one bad client can't take the device down. |
| 6 | `base_ammeter.py` | There was no way to stop a server, and start-up was "waited for" with `time.sleep(5)` ("if you have problems restarting the servers try increasing sleep time"). | Added a `ready` event, recording of start-up errors, `stop()`, an accept loop with a timeout, `SO_REUSEADDR` on POSIX (not on Windows, where it means "steal the port"), and port 0 support (ephemeral ports for tests). |
| 7 | `client.py` | Only printed the value and returned nothing; no timeout; didn't handle non-numeric replies. | Returns `float \| None`, with a timeout and parsing. |
| 8 | `ammeter_framework/utils/logger.py` | Built a log-file path but never attached a handler, so nothing was written (and the default WARNING level hid `info`). | File and console handlers are attached; duplicate handlers are avoided. |
| 9 | `ammeter_framework/testing/test_framework.py` | `Dict` was used without an import (a `NameError` on import), and the method body was a stub. | Implemented (see below). |
| 10 | `examples/run_tests.py` | Called `run_test()` without the required ammeter type, and never printed results. | Rewritten as a small working API example. |
| 11 | All emulators | `print` on every request flooded the console during sampling. | Switched to `logging` (DEBUG level), so the output is controlled by the log level. |
| 12 | `requirements.txt` | Listed numpy, scipy, pandas and seaborn, none of which were needed. | Reduced to `pyyaml`, plus optional `matplotlib` and `pytest`. |

Fixes 4–7 change the emulator *infrastructure* (networking and lifecycle),
not the *measurement logic*. Each device's `measure_current()` formula is
unchanged.

### Found while testing

- **A 2-second delay per request on Windows.** The first full run achieved
  only 0.5 Hz instead of 20 Hz. `socket.create_connection("localhost")` tries
  IPv6 `::1` first. The emulators listen on IPv4 only, and Windows waits about
  2 s before falling back. The client now opens an IPv4 socket explicitly,
  just like the original `client.py`. After the fix: 19.99 Hz achieved, about
  0.2 ms jitter. The `timing` section of every run report exists to catch
  exactly this kind of problem.
- **Concurrent saves lost lines in `index.jsonl`.** An edge-case test saved 20
  runs from 20 threads at once; 1 to 3 index lines were missing (the runs
  themselves were fine, `list` just did not show them). Testing several
  ammeters from several threads is a normal use of the API. `ResultStore` now
  appends to the index under a lock.
  `test_regression_parallel_writers_do_not_lose_index_lines` guards it. The
  lock protects threads in one process, not several processes writing to the
  same results folder at the same time.
- **An unknown ammeter name caused a raw `KeyError`.** Caught by
  `test_unknown_ammeter`. It now raises a `ConfigError` that lists the
  configured names.

### Observation on the CIRCUTOR model (not changed)

`I = Σ V·Δt` gives volt-seconds, not amperes. A real Rogowski-coil meter
divides the integrated voltage by the coil's mutual inductance (I = (1/M)∫V dt).
The emulator effectively assumes M = 1 H, which is why its readings are tiny
(1 mA – 100 mA). I left the formula as it is, because the emulators are the
given "devices under test". A device calibration factor could be added per
ammeter in the config if needed.

---

## 2. Architecture

```
config.yaml ──► load_config (merge with defaults, validate)
                    │
AmmeterTestFramework ──► EmulatorManager (optional autostart, optional FaultInjector)
        │
        ├─► AmmeterClient.measure()   unified API: float in amperes, or a MeasurementError
        ├─► Sampler.run(SamplingPlan) drift-free schedule, records every attempt
        ├─► analysis.analyze()        statistics, timing, consistency, reliability, accuracy
        ├─► verdict                   PASS/FAIL against acceptance criteria
        └─► ResultStore.save_run()    JSON + index + plots + report.md
```

Each module has one job and can be used and tested on its own. The `Sampler`
takes any `measure()` callable, so it doesn't know about sockets. `analysis`
works on plain lists of numbers. `ResultStore` works on plain dictionaries.

**Package layout.** The framework lives in the `ammeter_framework` package and
is installable through `pyproject.toml` (`pip install -e .`). It was first a
top-level package called `src`, which would put a module named `src` into
site-packages on install, a name that can clash with other projects. The
provided `Ammeters` package keeps its original name and file names so the
fixes in section 1 stay easy to compare with the original code. Ruff
(bug-finding rules) and mypy check the code in a separate CI job.

**pytest plugin.** `ammeter_framework/pytest_plugin.py` exposes the framework as
fixtures, so a test suite can use it without the command line. The framework
is session-scoped (emulators start once), while `ammeter_run` and
`ammeter_client` are factories, so one test can drive several meters. The
config is loaded in `pytest_configure`, which turns a bad config file into a
usage error before any test runs and lets `ammeter_name` parametrize over the
configured meters at collection time. Runs are archived in a pytest temporary
folder unless `--ammeter-results-dir` is given, so tests leave nothing behind.
The entry point carries the module's own name, so loading it from the root
`conftest.py` and through the entry point is one plugin to pytest, never two.
It is loaded from `conftest.py` rather than with `-p`, and it imports the
framework lazily, because pytest-cov only measures code imported after it
starts.

### Unified measurement API

Vendor differences (port, command, expected range) live **only in
configuration**. Every device is used through `AmmeterClient.measure() -> float`,
and every failure is a subclass of `MeasurementError`:

- `AmmeterConnectionError`: the device can't be reached
- `AmmeterTimeoutError`: no answer in time
- `InvalidResponseError`: empty, non-numeric, NaN or infinite reply

Typed errors let the sampler keep going and let the report count failures by
cause. Transient errors are retried (`retries`, `retry_delay_seconds`); the
last error is raised if every attempt fails.

### Sampling

- **Any two of count / duration / frequency** define the plan, and the third is
  derived. If all three are given and they disagree, that's an error, not a
  silent choice.
- **Absolute schedule.** Sample *i* is due at `t0 + i/f` on `time.perf_counter`
  (monotonic, high resolution). Sleeping a fixed period after each request
  would add request latency to every interval and drift. With absolute
  deadlines, latency doesn't accumulate (proven in `test_sampler.py` with a
  fake clock).
- **Overruns.** If a request takes longer than its slot (a timeout, for
  example), the next sample runs immediately and the lateness is recorded.
  The run catches up to its schedule instead of shifting everything after it.
- **Every attempt is kept**, including failures (timestamp, latency, error),
  so a run can always be audited afterwards.

### Result management

- `run_id = <UTC timestamp>_<ammeter>_<8 hex>`: unique, sorts by time, human-readable.
- `result.json` is self-contained: metadata (port, command, sampling plan,
  request settings, fault profile, environment), raw samples, analysis and
  verdict, plus a `schema_version` for future changes to the format.
- `index.jsonl` (append-only, one line per run) makes `list` fast without
  opening every run. Corrupt lines are skipped, not fatal.
- Writes go to a temp file that is then renamed (atomic), so a crash never
  leaves a half-written result.
- Retrieval: `list_runs(ammeter, tag, limit)`, `load_run(id or unique suffix)`,
  `compare_runs([...])`.

JSON files rather than a database: no dependency, easy to diff and read, and
enough for this volume. `ResultStore` is the only class that knows about the
storage format, so it could later be replaced by SQLite (also in the standard
library) without touching anything else.

---

## 3. Analysis

### Statistics

Mean, median, sample standard deviation, min, max, range, CV (std/mean,
precision relative to the scale of the reading), standard error and a 95%
confidence interval of the mean using Student-t critical values (correct for
small samples, from a small table, so no scipy). Outliers use |z| > 3
(configurable). **Expected-range validation:** each ammeter's physically
possible range is derived from its formula. A reading outside it is
impossible for a healthy device and is flagged as a defect.

### Consistency over time

Drift means the readings change systematically during a run. It's measured
with **robust, median-based** statistics, because ordinary means and
least-squares lines are pulled around by a few extreme readings, which are
common on a long-tailed meter like Greenlee:

- **Theil–Sen slope:** the median of the slopes between every pair of
  readings, also shown as a share of the median over the whole run.
- **Half-to-half shift:** the median of the second half minus the median of
  the first half, relative to the overall median.

On noisy data these estimates are rarely exactly zero, even when nothing is
drifting. A number alone would invite a reader to see drift that isn't there.
So the report also gives a verdict from a **permutation test**: the readings
are shuffled 999 times (shuffling destroys any real time order), and the
p-value is the share of shuffles that produce a half-to-half shift at least as
large as the observed one. Drift is reported only when p < 0.05. The test is
seeded, so the same data always gives the same answer, and it needs only the
standard library.

An earlier version used means and a least-squares slope. On the Greenlee
sample it reported a 56% half-to-half shift that was really just a few
extreme readings landing in one half. With the current method, every sample
run correctly reports no significant drift (p between 0.48 and 0.99), which
is right for emulators that draw independent random values.
`test_consistency_is_not_fooled_by_outliers` and `test_drift_significance`
guard this behaviour.

### Accuracy assessment

**Accuracy means closeness to the true value, so it can't be measured
without knowing the true value.** The three emulators don't measure a shared
physical current. Each one draws independent random inputs from different
ranges (on average Greenlee about 0.38 A, ENTES about 69 A, CIRCUTOR about
0.03 A: the expected values of their formulas), so they will never "agree" with each other. The pairwise Welch t
and Cohen's d in the comparison report show this quantitatively (|t| ≫ 2 for
every pair).

So the framework separates what can be measured from what can't:

1. **Always:** *precision* (CV; lower is better), *availability* (success
   rate) and *validity* (share of readings inside the physical range). These
   are combined into a **reliability score** from 0 to 100 (weights 50/30/20,
   a documented and adjustable choice). With the provided emulators, CIRCUTOR
   ranks first: averaging 10 voltage samples narrows its spread, which is the
   same reason integrating meters are less noisy in practice. Greenlee ranks
   last: dividing by a resistance as small as 0.1 Ω produces a long tail of
   high readings.
2. **When a reference is known** (`analysis.reference_current_a`, for example
   a calibrated source in a real lab): bias, relative bias, RMSE and MAE, and
   an accuracy ranking by RMSE. RMSE combines systematic error (bias) and
   random error (scatter), so a meter that is right on average but noisy
   doesn't win.
3. **Pairwise statistics** (Welch's t, which doesn't assume equal variances,
   and Cohen's d) tell you whether two meters measuring the *same* current
   agree within their noise. That's the right test for a real cross-check
   setup.

### Verdict

Each run is PASS/FAIL against configurable acceptance criteria (`analysis.acceptance`, overridable key by key under `ammeters.<name>.acceptance`; the criteria used are archived with the run)
(`min_success_rate`, `max_out_of_range`), with the reasons listed. The CLI
exit code follows the verdict, so the framework can gate a CI pipeline.

---

## 4. Error handling

| Layer | Strategy |
|---|---|
| Config | Validated strictly at start-up: unknown keys (typos, with a "did you mean" hint), wrong types (a quoted `"false"` is not a boolean), out-of-range numbers, unknown plot types, duplicate ammeter ports and inconsistent count/duration/frequency are all rejected. `ConfigError` names the bad key and the CLI exits with code 2. Nothing runs on an invalid config. Values can also come from `AMMETER__SECTION__KEY` environment variables and repeatable `--set key=value` options (precedence: defaults < file < env < `--set`); they are merged before validation, so they get exactly the same checks as the file. |
| Emulators | Port already in use, start-up timeout and unknown names → `EmulatorStartupError` with a clear message. One bad client never stops a server. |
| Requests | Timeout on every request, typed errors, retries. |
| Sampling | A failed sample is recorded and sampling continues. One bad reading never aborts a run. |
| Analysis | Empty and single-value series handled (no division by zero; CI is `None` with one sample). |
| Storage | Atomic writes, corrupt index lines tolerated, missing or ambiguous run IDs give a clear `FileNotFoundError`. |
| CLI | Known errors → one-line message and exit code 2, no stack trace. |
| Plots | matplotlib missing → warning, everything else still runs. |

## 5. Error simulation (bonus)

`ammeter_framework/simulation/faults.py` wraps the emulator's `handle_request` hook, so the
devices' code is unchanged and faults reach the client exactly like real
device faults:

| Fault | Device behaviour | What the framework reports |
|---|---|---|
| drop | closes the connection without replying | `InvalidResponseError` (empty) |
| corrupt | sends garbage bytes | `InvalidResponseError` (non-numeric) |
| delay | replies late | `AmmeterTimeoutError` if longer than the timeout |
| spike | valid number × factor | outlier and/or out-of-range reading, verdict FAIL |

Each injector has its own seeded RNG, so a faulty run can be reproduced
exactly. Enable it in the config or use `config/error_simulation.yaml`.

**Limitation found:** a spike that stays inside the physical range and isn't
extreme compared with the device's normal spread can't be told apart from a
real reading by statistics alone. Detecting it would need a reference value
or redundant meters.

## 6. Cross-platform

Only the standard library plus pyyaml; `pathlib` for paths; matplotlib forced
to the headless `Agg` backend; Windows-specific socket behaviour handled
(IPv4 connect, `SO_REUSEADDR` only on POSIX, the slow connection-refused
report accounted for in the tests). Developed and tested on Windows 11 with
Python 3.13.

## 7. What I would add next

- Run the meters **in parallel**, against the same real source, for a true
  cross-check (the sampler is already independent of the transport).
- A persistent connection or protocol framing for real devices (the provided
  protocol opens one TCP connection per reading, which limits the maximum
  rate to a few hundred Hz).
- An HTML dashboard over `results/index.jsonl` for trends across many runs.
- Statistical process control (control limits from historical runs) to flag
  a device that is slowly degrading.
