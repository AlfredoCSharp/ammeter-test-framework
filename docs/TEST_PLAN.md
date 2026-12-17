# Test plan

This plan says **what is tested, how, and what is not tested yet**. Every row
of the traceability table points to a real test function. Where a requirement
has no test, the row says `GAP` and the gap is listed at the end. Nothing is
claimed that does not exist.

Source of requirements: [Exam/ammeter-test-specification.md](../Exam/ammeter-test-specification.md).
Design background: [DESIGN.md](DESIGN.md).

## 1. Scope

**In scope (the system under test, SUT)**

- The framework in `ammeter_framework/` (client, sampler, analysis, result archive, config,
  fault injection, reporting) and the CLI `run_tests.py`.
- The three provided emulators in `Ammeters/` (Greenlee, ENTES, CIRCUTOR),
  because the spec says to fix them if they are broken. They are tested as
  devices under test, and the fixes are guarded by regression tests.

**Out of scope**

- Real hardware. Only emulators exist. Real devices would need a persistent
  connection and protocol framing (see DESIGN.md section 7).
- Accuracy against a physical truth. The emulators draw random values
  and do not measure a shared current, so "accuracy" can only be tested
  against a *configured* reference value (DESIGN.md, "Accuracy assessment").
- The statistical correctness of the Greenlee/ENTES/CIRCUTOR formulas beyond
  "readings stay inside the physically possible range".
- Performance and load testing beyond the timing checks in section 3.
- Visual quality of the plots (only their existence can be checked).
- Security (the emulators listen on localhost only and take no secrets).

## 2. Test levels

| Level (marker) | What it means here | Where | Count | Speed |
|---|---|---|---|---|
| **Unit** (`unit`) | One module with no network: pure functions and classes, fake clock, monkeypatched I/O, archive on a temp folder | `test_analysis.py`, `test_results_and_config.py`, `test_edge_cases.py`, most of `test_sampler.py`, parsing and retry tests in `test_client.py`, two tests in `test_faults.py`, four in `test_regression.py`, two in `test_pytest_plugin.py` | 199 | about 1 s in total |
| **Integration** (`integration`) | Real TCP between the client/framework and emulators running in threads, on ephemeral ports (port 0), results in a temp folder | `test_emulators.py`, `test_edge_cases_integration.py`, socket tests in `test_client.py`, `test_faults.py`, `test_framework.py` (except the CLI test), most of `test_regression.py`, `test_pytest_plugin.py` (pytest inside pytest, via `pytester`) | 90 | about 15 s in total |
| **End to end** (`e2e`) | `python run_tests.py ...` started as a **real subprocess** with a hard timeout; checks exit code, output text and files written | `test_cli.py` (23 tests), `test_hang_guard.py` (3 tests), plus the older in-process `test_framework.py::test_cli_end_to_end` | 36 | about 1.5 s per subprocess; `test_cli.py` is about 30 s in total |

Two cross-cutting markers: `slow` (wall-clock dependent or slow to start: the real-time sampler test and
the whole of `test_cli.py`, one 2 kHz run) and `regression` (the 23
bug-fix guards in `test_regression.py`). They combine with a layer, for example
`pytest -m "integration and not slow"`.

How it is enforced: the markers are registered in `pytest.ini` with
`--strict-markers` (a typo in a marker is an error), and a hook in
`tests/conftest.py` stops collection if any test has no layer marker, so
`-m unit`, `-m integration` and `-m e2e` always add up to the whole suite.

Test data: the emulators generate random values, so tests assert **ranges and
properties**, not exact numbers. Exact numbers are only used on fixed inputs
(statistics, the sampler with a fake clock). Fault injection uses seeds.

## 3. Entry and exit criteria

**Entry (start a test run)**

- Python 3.10+ and `pip install -r requirements.txt` done (CI does this on every push) (`pyyaml`,
  `pytest`; `matplotlib` optional).
- No other process is needed. Tests use free ports and a temp results folder,
  so a running `main.py` on 5000-5002 does not interfere.

**Exit (the build is acceptable)**

- `python -m pytest` finishes with **0 failures and 0 errors**.
- No test is skipped silently (`-ra` in `pytest.ini` lists every skip).
- Every requirement in the table below is either covered or listed as a gap.
- No single test may exceed the hang limit (60 s by default, `AMMETER_TEST_TIMEOUT` to change, `@pytest.mark.hang_limit(n)` per test); the guard ends the run with a stack dump instead of hanging.
- The suite runs in about a minute (about 55 s today; about 15 s with `-m "not slow"`).
- The real-time test `test_sampler.py::test_real_timing_is_close_to_plan`
  depends on the machine scheduler. It failed once on a GitHub runner (46.1 Hz
  vs 50 Hz: the *last* sample woke ~34 ms late, and the old first-to-last rate
  hinged on that one sample). It now uses the Theil-Sen rate and the best of 3
  attempts (late wake-ups are one-sided noise). Measured with every CPU core
  saturated: old check failed 44/150, new check 0/150; a sampler that is really
  10% off still fails 10/10.

## 4. Traceability table

Test function = `tests/<file>::<function>`. "Params" means the test is
parametrised (one row per case in the output).

### 4.1 Unified measurement API (spec 1)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-API-01 | One interface works with all three ammeters | Real client talks to Greenlee through `AmmeterClient.measure()` | A positive float | `test_client.py::test_real_emulator_roundtrip` |
| TC-API-02 | Same, for all three types, through the framework | `run_test` for greenlee, entes, circutor (params) | Verdict PASS, 10 samples, same record structure, archived | `test_framework.py::test_run_test_passes_and_is_archived` |
| TC-API-03 | Vendor differences live in configuration | Spec built from a config block | Port, command (bytes) and range come from config | `test_client.py::test_spec_from_config_encodes_command` |
| TC-API-04 | Consistent result reporting | Response parsing | Valid text becomes a float | `test_client.py::test_parse_valid` (params) |
| TC-API-05 | Consistent reporting of failures | Empty, garbage, NaN, inf replies | `InvalidResponseError` | `test_client.py::test_parse_invalid` (params) |
| TC-API-06 | Protocol of each device | Reply is a number inside the physical range; values vary | In range, not constant | `test_emulators.py::test_emulator_returns_number_within_physical_range`, `::test_emulator_values_vary_between_requests` (params) |
| TC-API-07 | Run all ammeters and compare in one call | `run_all` | 3 verdicts, 3 pairwise rows, comparison file, 3 archived runs | `test_framework.py::test_run_all_produces_comparison` |
| TC-API-08 | Adding a fourth ammeter needs no framework change | A `FlukeAmmeter` class, one registry entry, one config block | `run_test` passes; `run_all` covers 4 meters with 6 pairs | `test_edge_cases_integration.py::test_fourth_ammeter_needs_one_class_one_registration_and_one_config_block` |

### 4.2 Measurement sampling (spec 2)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-SAMP-01 | Configurable number of measurements | Plan from count + frequency or count + duration | count 50, 10 Hz, 5 s | `test_sampler.py::test_plan_resolution` (params) |
| TC-SAMP-02 | Configurable total duration | Plan from duration + frequency | count derived (50, or 3 for 0.3 s) | `test_sampler.py::test_plan_resolution` (params) |
| TC-SAMP-03 | Configurable frequency | Plan from count + duration | Frequency derived: 10 Hz | `test_sampler.py::test_plan_resolution` (params) |
| TC-SAMP-04 | Bad plans are rejected | Only one value, none, all three that disagree, negative, zero, non-integer count | `SamplingConfigError` with a clear message | `test_sampler.py::test_plan_rejects_bad_input` (params) |
| TC-SAMP-05 | Overrides reach the framework | Duration 0.2 s at 25 Hz | Plan count = 5 | `test_framework.py::test_sampling_overrides` |
| TC-SAMP-06 | A failed sample does not stop sampling | Timeout in the middle of a run | Values `[1.0, 3.0]`, one error recorded | `test_sampler.py::test_errors_are_recorded_and_sampling_continues` |
| TC-SAMP-08 | Boundary sampling plans | One sample; duration shorter than a period; 1 MHz with a fake clock; all samples failing | 1 sample at t=0; count 1; exact schedule; failures recorded, nothing raised | `test_edge_cases.py::test_single_sample_plan_and_run`, `::test_duration_shorter_than_one_period_still_takes_one_sample`, `::test_very_high_frequency_schedule_is_exact_with_fake_clock`, `::test_all_samples_failing_is_recorded_not_raised` |
| TC-SAMP-09 | Tiny and fast runs through the whole framework | 1 and 2 samples; 200 samples at 2 kHz (slow) | Complete, archived, report written, drift 'not enough samples'; every sample recorded, achieved rate and lateness reported (the rate may fall short of 2 kHz) | `test_edge_cases_integration.py::test_tiny_runs_complete_report_and_archive` (params), `::test_high_frequency_run_records_every_sample_and_its_lateness` |
| TC-SAMP-10 | Parallel clients on one emulator | 12 threads x 5 requests | Every reading valid | `test_edge_cases_integration.py::test_many_parallel_clients_on_one_emulator_all_get_valid_readings` |
| TC-SAMP-07 | Count, duration, frequency from the CLI (`-n`, `-d`, `-f`) | `-n -f`; `-d -f` (count derived); `-n -d` (frequency derived), read back from the archived plan | Plan equals the derived values | `test_cli.py::test_run_single_ammeter_with_count_and_frequency`, `::test_run_with_duration_and_frequency_derives_count`, `::test_run_with_count_and_duration_derives_frequency` |

### 4.3 Precise timing (spec 2, "precise timing and data collection")

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-TIME-01 | No drift: request latency does not accumulate | Fake clock, 30 ms latency, 100 ms period | Start times exactly `i * 0.1` s | `test_sampler.py::test_samples_follow_absolute_schedule_without_drift` |
| TC-TIME-02 | Overrun handling | Fake clock, requests slower than the period | Next sample runs at once; lateness recorded `[0, 0.15, 0.3]` | `test_sampler.py::test_overrun_runs_next_sample_immediately_and_is_recorded` |
| TC-TIME-03 | Real-time rate | 21 samples at 50 Hz, wall clock | Achieved rate (Theil-Sen, best of 3 attempts) within 5% of 50 Hz | `test_sampler.py::test_real_timing_is_close_to_plan` |
| TC-TIME-04 | Connection delay does not throttle the rate (IPv6 bug) | 20 real requests | Done in under 2 s | `test_regression.py::test_regression_achieved_rate_is_not_throttled_by_connect_delay` |
| TC-TIME-05 | `timing_stats` is correct | Perfect schedule; one late sample; empty and single-sample runs | Achieved Hz, interval, jitter, lateness, latency match; `{}` / `None` where undefined | `test_edge_cases.py::test_timing_stats_known_values`, `::test_timing_stats_reports_lateness_and_jitter`, `::test_timing_stats_empty_and_single_sample` |

### 4.4 Result analysis (spec 3)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-STAT-01 | Mean, median, std dev, min, max | Known data set `[2,4,4,4,5,5,7,9]` | mean 5, median 4.5, sample std dev, min 2, max 9, range 7, CV, CI contains the mean | `test_analysis.py::test_describe_matches_reference_statistics` |
| TC-STAT-02 | Empty and single-value series | `describe([])`, `describe([3.0])` | `{"count": 0}`; std dev 0, CI `None` | `test_analysis.py::test_describe_edge_cases` |
| TC-STAT-03 | Outliers and expected-range validation | One value of 50 in 20 ones | 1 outlier, 1 out of range | `test_analysis.py::test_outliers_and_range` |
| TC-STAT-04 | 95% confidence interval uses Student-t | Critical values for df 1, 11, 10000 | 12.706, 2.179, 1.96 | `test_analysis.py::test_t_critical` |
| TC-STAT-05 | Reliability section (success rate, error types) | 3 good + 1 timeout | Success rate 0.75, `{"AmmeterTimeoutError": 1}` | `test_analysis.py::test_analyze_reliability_section` |
| TC-STAT-06 | Statistics on real emulator data are plausible | min <= median <= max, min <= mean <= max | Holds for all 3 ammeters | `test_framework.py::test_run_test_passes_and_is_archived` (params) |
| TC-STAT-07 | Degenerate series | Constant series; zero mean; negative current; range check bounds; reference 0; no valid values; fewer than 4 samples for drift | No division by zero: CV 0 / `None`; negative flagged out of range; range inclusive; relative bias NaN; no `accuracy` key; drift `None` below 4 samples and judged at 4 | `test_edge_cases.py::test_describe_constant_series_has_no_outliers_and_zero_spread`, `::test_describe_zero_mean_has_no_cv`, `::test_negative_current_is_flagged_out_of_range`, `::test_range_check_is_inclusive`, `::test_accuracy_with_zero_reference_has_nan_relative_bias`, `::test_analyze_without_valid_values`, `::test_consistency_needs_at_least_four_samples`, `::test_consistency_four_samples_is_the_smallest_judged_run`, `::test_consistency_with_zero_median_has_no_ratios` |
| TC-DRIFT-01 | Performance consistency (drift) is detected | Rising series 0..19 vs. constant series | Slope 1.0; slope 0.0 | `test_analysis.py::test_consistency_detects_drift` |
| TC-DRIFT-02 | Outliers are not mistaken for drift | Stable signal with 3 huge late spikes | Robust shift < 5% (mean-based shift would be > 100%) | `test_analysis.py::test_consistency_is_not_fooled_by_outliers` |
| TC-DRIFT-03 | Drift significance (permutation test) | Long-tailed stable data vs. a step change | No drift reported; drift with p < 0.01; same answer twice | `test_analysis.py::test_drift_significance` |
| TC-DRIFT-04 | Theil-Sen slope on a long series | 5000 points, slope 0.5 | Slope 0.5 (series is thinned internally) | `test_analysis.py::test_theil_sen_on_long_series_is_bounded_and_correct` |
| TC-VIS-01 | Visualisation (bonus): plots are created, and `--no-plots` skips them | CLI run with plots on, then with `--no-plots` (skipped if matplotlib is missing) | `time_series.png` and `histogram.png` exist and are non-empty; none with `--no-plots`. Image content and the comparison plot are not checked | `test_cli.py::test_no_plots_flag_and_default_plots` (partial, see G-4) |
| TC-VIS-02 | Plots are skipped with a warning when matplotlib is missing | `HAVE_MATPLOTLIB` forced to False | Warning logged; run PASSES; no PNG; `report.md` written | `test_edge_cases_integration.py::test_missing_matplotlib_warns_and_the_run_still_works` |
| TC-VIS-03 | `report.md` and console summaries have the right content | Run summary (counts, errors, table, drift line, accuracy line), no-valid-measurements case, too-few-samples case, comparison summary, `report.md` after a real run | Expected text present, `No valid measurements.` when empty | `test_edge_cases.py::test_run_summary_content`, `::test_run_summary_with_no_valid_measurements`, `::test_run_summary_with_too_few_samples_for_drift`, `::test_comparison_summary_lists_every_meter_and_pair`, `::test_table_shows_missing_values_as_dash_and_empty_as_no_data`, `test_edge_cases_integration.py::test_report_md_content_after_a_real_run` |
| TC-VIS-04 | Plot files are real images | One run-all with plots on; a failed-sample series; nothing to draw | 9 per-run PNGs (time series, histogram, timing) + 2 comparison PNGs (box plots, dashboard) with the PNG signature; empty input writes nothing | `test_edge_cases_integration.py::test_plots_are_real_png_files`, `::test_time_series_plot_handles_failed_samples`, `::test_plots_skip_when_there_is_nothing_to_draw`, `test_plots.py` (helpers: outliers, rolling median, trend line, log bins; timing and dashboard plots) (image *content* is not checked) |

### 4.5 Result management (spec 4)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-RES-01 | Unique ID per run | 500 generated IDs | All different | `test_results_and_config.py::test_run_ids_are_unique` |
| TC-RES-02 | Archive, list and load round trip | Save two runs, list, filter by ammeter and tag, load | Same runs returned; mean preserved; `schema_version` 1 | `test_results_and_config.py::test_save_list_load_roundtrip` |
| TC-RES-03 | Metadata stored | Sampling plan and analysis reloaded from disk | `metadata.sampling_plan.count` = 10; analysis equals the in-memory one | `test_framework.py::test_run_test_passes_and_is_archived` |
| TC-RES-04 | Metadata stored: fault profile | Error simulation on | `metadata.error_simulation.profile.drop_probability` = 0.3 | `test_framework.py::test_error_simulation_fails_verdict_and_classifies_errors` |
| TC-RES-05 | Easy retrieval: by short suffix; missing ID | Load with the last 8 characters; load an unknown ID | Run found; `FileNotFoundError` | `test_results_and_config.py::test_load_by_unique_suffix_and_missing` |
| TC-RES-06 | Comparison of historical runs | `compare_runs` on two stored runs | Rows with means 1.0 and 2.0 | `test_results_and_config.py::test_compare_runs` |
| TC-RES-07 | Robust archive: corrupt index line | Garbage line appended to `index.jsonl` | Skipped; 1 run still listed | `test_results_and_config.py::test_corrupt_index_line_is_skipped` |
| TC-RES-08 | Robust archive: atomic writes | After saving | No `*.tmp` file left | `test_results_and_config.py::test_no_temp_files_left` |
| TC-RES-09 | Retrieval and comparison through the CLI | `list` (all, `-a`, `--tag`, `--limit`); `show` by full ID and by 8-char suffix; `compare` of two runs | Exit 0; expected runs and values in the output | `test_cli.py::test_list_shows_runs_and_filters`, `::test_show_valid_run_by_full_id_and_by_8_char_suffix`, `::test_compare_two_runs` |
| TC-RES-10 | A crash during a write leaves no half-written result | `os.replace` made to fail while saving a new and an existing run | Old `result.json` intact; no index line for the unfinished run; nothing listed for a failed first write | `test_edge_cases.py::test_failed_write_leaves_previous_result_intact`, `::test_failed_first_write_leaves_no_result_and_no_index_line` |
| TC-RES-11 | Edge cases of the archive | Empty/never-created store; newest first and `limit`; ambiguous 8-char suffix; `compare_runs` with an unknown ID; NaN in a record | `[]`; sorted; clear `FileNotFoundError`; JSON stays readable | `test_edge_cases.py::test_empty_store_lists_nothing_and_load_fails_clearly`, `::test_list_runs_newest_first_and_limit`, `::test_ambiguous_suffix_is_refused`, `::test_compare_runs_unknown_id_fails_clearly`, `::test_result_json_is_valid_json_with_non_finite_numbers` |
| TC-RES-12 | Concurrent saves keep every index line (bug found by this plan) | 20 threads saving at once; three ammeters tested from three threads | 20 / 3 intact index lines, all loadable, distinct IDs | `test_edge_cases_integration.py::test_regression_parallel_writers_do_not_lose_index_lines`, `::test_all_three_ammeters_sampled_at_the_same_time` |

### 4.6 Accuracy and cross-ammeter comparison (spec 5, bonus)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-ACC-01 | Accuracy against a known reference (bias, RMSE) | Values `[9, 11, 10.5, 9.5]`, reference 10 | Bias 0; RMSE as computed by hand | `test_analysis.py::test_accuracy_vs_reference` |
| TC-ACC-02 | Reference in the config switches accuracy on | `reference_current_a: 100` | `accuracy.bias_a` present | `test_framework.py::test_reference_current_enables_accuracy` |
| TC-ACC-03 | Most precise / reliable / accurate meter is identified | One tight and one noisy series | "precise" wins all three | `test_analysis.py::test_compare_ranks_precise_meter_first` |
| TC-ACC-04 | Pairwise statistics (Welch t, Cohen's d) | Identical series | Both 0 | `test_analysis.py::test_identical_series_agree` |
| TC-ACC-05 | Reliability score | Perfect run; run with only failures | 100; 0 | `test_analysis.py::test_reliability_score_bounds` |
| TC-ACC-06 | Pairwise statistics for *different* series, and when undefined | Known t = -1.2247 and d = -1; sign flips with order; one value, empty, zero variance | Exact values; `None` instead of a division by zero | `test_edge_cases.py::test_welch_t_and_cohens_d_known_values`, `::test_welch_t_and_cohens_d_are_none_when_undefined` (params) |
| TC-ACC-07 | `compare` edge cases | One meter; no meters; a meter with no valid readings; meters measuring very different currents | No pairs / empty ranking without error; dead meter ranked last with score 0; `means_agree_95` False for different means | `test_edge_cases.py::test_compare_single_meter_has_no_pairs`, `::test_compare_nothing`, `::test_compare_ranks_a_meter_with_no_valid_readings_last`, `::test_compare_flags_meters_that_measure_different_things` |

### 4.7 Error handling (evaluation criterion 3)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-ERR-01 | Device unreachable | Port with no listener | `AmmeterConnectionError` | `test_client.py::test_connection_refused` |
| TC-ERR-02 | Device hangs | Server accepts and stays silent; 0.2 s timeout | `AmmeterTimeoutError` | `test_client.py::test_timeout_on_silent_device` |
| TC-ERR-03 | Retry logic | Fails twice, then succeeds | Returns 3.3 | `test_client.py::test_retries_then_succeeds` |
| TC-ERR-04 | Retries exhausted | Always fails, `retries=1` | Last error raised after 2 calls | `test_client.py::test_retries_exhausted_raises_last_error` |
| TC-ERR-05 | Unknown or short command | Three bad payloads | Reply `ERROR: unknown command`, no hang | `test_emulators.py::test_unknown_command_gets_error_reply_not_a_hang` (params) |
| TC-ERR-06 | A bad client cannot take the device down | Connect and leave without sending | Next request works | `test_emulators.py::test_server_survives_client_that_disconnects_without_sending` |
| TC-ERR-07 | Port already in use | Second emulator on a used port | `EmulatorStartupError: already in use` | `test_emulators.py::test_port_already_in_use_is_reported_clearly` |
| TC-ERR-08 | Unknown emulator name | `start("fluke")` | `EmulatorStartupError` | `test_emulators.py::test_unregistered_emulator_name` |
| TC-ERR-09 | Unknown ammeter in `run_test` | `run_test("fluke")` | `ConfigError` | `test_framework.py::test_unknown_ammeter` |
| TC-ERR-10 | Errors are classified and the verdict fails | Drops and corruption at random | FAIL; success rate between 0 and 1; failures typed `InvalidResponseError` | `test_framework.py::test_error_simulation_fails_verdict_and_classifies_errors` |
| TC-CFG-01 | Environment-variable and `--set` overrides | Parsing, nesting, precedence (defaults < file < env < `--set`), `=` inside values, malformed items, value/section clash, unrelated variables ignored; CLI: `--set` and env redirect results, `--set` beats env, `list --set`, bad overrides exit 2 | Values land in the right place with the right type; errors name the variable or key | `test_results_and_config.py` (env/--set section), `test_cli.py::test_set_*`, `::test_environment_*`, `::test_bad_overrides_exit_2` |
| TC-CFG-02 | Per-ammeter acceptance criteria | Override one ammeter, a subset of keys, a stricter rule than the global one; invalid blocks; via `--set` and env; a session with different verdicts | Only that ammeter uses its own criteria, the rest merge from `analysis.acceptance`; effective criteria archived in `metadata.acceptance` | `test_edge_cases.py::test_per_ammeter_*`, `::test_stricter_per_ammeter_*`, `test_results_and_config.py::test_*per_ammeter_acceptance*`, `test_framework.py::test_per_ammeter_acceptance_gives_different_verdicts_in_one_session` |
| TC-ERR-11 | Config validation names the bad key (strict: typos with a hint, types, ranges, plot types, duplicate ports, sampling consistency) | Six basic plus 34 strict invalid overrides (`test_strict_validation_rejects`), valid edge cases, shipped configs | `ConfigError` with the key in the message | `test_results_and_config.py::test_invalid_config_rejected` (params) |
| TC-ERR-12 | Missing or malformed config file | No file; broken YAML | `ConfigError` "not found" / "Invalid YAML" | `test_results_and_config.py::test_missing_and_malformed_files` |
| TC-ERR-13 | CLI exit code 2 on a known error, one-line message, no stack trace | Missing config, malformed YAML, invalid value, unknown ammeter, inconsistent `-n -d -f`, `-f 0`, `show`/`compare` of an unknown run | Exit 2; `error: ...` on stderr; no `Traceback` | `test_cli.py::test_missing_config_file_exits_2`, `::test_malformed_yaml_exits_2`, `::test_invalid_config_value_exits_2`, `::test_unknown_ammeter_exits_2`, `::test_inconsistent_sampling_arguments_exit_2`, `::test_invalid_frequency_exits_2`, `::test_show_unknown_run_exits_2`, `::test_compare_unknown_run_exits_2` |
| TC-ERR-14 | CLI exit code 1 when a run fails its criteria | All requests dropped (one ammeter); all readings spiked (session of three) | Exit 1, `FAIL` in the output; the failed run is still archived | `test_cli.py::test_failed_verdict_exits_1`, `::test_one_failing_ammeter_makes_session_exit_1` |
| TC-ERR-15 | CLI exit code 0 when everything passes; usage errors | `run` of all ammeters; `--help`; no command | Exit 0 (with comparison output); help exits 0; no command exits 2 | `test_cli.py::test_run_all_exits_0_and_prints_comparison`, `::test_help_exits_0_and_lists_commands`, `::test_no_command_is_a_usage_error` |
| TC-ERR-18 | CLI exit code 2 when a port is already in use | Not testable as written: if something already listens on a configured port the framework deliberately reuses it (logs a warning) instead of failing | **GAP** (see G-2) | - |
| TC-ERR-16 | A hung test cannot block the suite or CI forever | A test that waits on a silent socket, run in a separate pytest process with a 1 s limit; a test with `@pytest.mark.hang_limit(0.5)`; a normal test with a generous limit | Hanging run ends fast with exit code 1, `HANG GUARD: <test id>` and every thread's stack on stderr; the marker beats the default; normal tests are untouched | `test_hang_guard.py::test_hanging_test_aborts_the_run_quickly_with_evidence`, `::test_marker_overrides_the_default_limit`, `::test_tests_within_the_limit_are_not_disturbed` |
| TC-ERR-17 | Verdict: each acceptance rule on its own | Success rate only; out of range only; nothing measured; all broken; custom thresholds | PASS/FAIL with exactly the expected reasons; thresholds come from the config | `test_edge_cases.py::test_verdict_passes_a_clean_run`, `::test_verdict_fails_on_success_rate_alone`, `::test_verdict_fails_on_out_of_range_alone`, `::test_verdict_fails_when_nothing_was_measured`, `::test_verdict_lists_every_broken_rule`, `::test_verdict_follows_the_configured_acceptance_criteria` |
| TC-ERR-19 | Malformed device replies and abrupt disconnects | Reset connection; accept-then-close; `1.5abc`, `1,5`, `--1`, two values, error text, bad bytes; a negative number | Typed errors (`AmmeterConnectionError` / `InvalidResponseError`), never a hang; negative numbers pass the client (range check is the analysis's job) | `test_edge_cases_integration.py::test_device_that_resets_the_connection_gives_a_typed_error_not_a_hang`, `::test_device_that_accepts_and_closes_without_a_reply`, `::test_device_that_sends_a_malformed_number` (params), `::test_device_that_sends_a_negative_number_is_accepted_by_the_client` |
| TC-ERR-20 | A session where every request fails | All three meters drop every request | 3 x FAIL, empty measurements, scores 0, comparison and `report.md` still written, no plots, no exception | `test_edge_cases_integration.py::test_session_where_every_request_fails` |

### 4.8 Error simulation (bonus)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-SIM-01 | Drop | Probability 1.0 | `InvalidResponseError` "empty" | `test_faults.py::test_drop_gives_empty_response` |
| TC-SIM-02 | Corrupt | Probability 1.0 | `InvalidResponseError` "non-numeric" | `test_faults.py::test_corrupt_gives_invalid_response` |
| TC-SIM-03 | Delay | Delay 0.6 s, timeout 0.2 s | `AmmeterTimeoutError` | `test_faults.py::test_delay_longer_than_timeout_gives_timeout` |
| TC-SIM-04 | Spike | Factor 1000 | Reading at least 10 A (Greenlee minimum times factor) | `test_faults.py::test_spike_multiplies_value` |
| TC-SIM-05 | Spikes are flagged by the framework | Every reading spiked | 10 out-of-range readings, FAIL | `test_framework.py::test_spikes_are_flagged_out_of_range` |
| TC-SIM-06 | Retries recover from intermittent faults | 50% drops, 10 retries | 10 good readings | `test_faults.py::test_retries_recover_from_intermittent_faults` |
| TC-SIM-07 | Reproducible with a seed | Same seed twice; different seed | Same pattern; different pattern | `test_faults.py::test_fault_sequence_is_reproducible_with_seed` |
| TC-SIM-08 | No faults when the profile is empty | `active` flag | False for the default, True with spikes | `test_faults.py::test_inactive_profile` |

### 4.9 Configuration (bonus)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-CFG-01 | Defaults apply with no file | `load_config(None)` | Greenlee port 5000 | `test_results_and_config.py::test_defaults_without_file` |
| TC-CFG-02 | The shipped `config/config.yaml` is valid | Load it | Three ammeters configured | `test_results_and_config.py::test_repository_config_is_valid` |
| TC-CFG-03 | Merging keeps defaults and does not mutate them | Override one key | Only that key changes; defaults untouched | `test_results_and_config.py::test_deep_merge_does_not_mutate` |
| TC-CFG-04 | Config drives the run (ports, sampling, results folder, faults) | Every framework test builds its setup from overrides | Behaviour follows the config | `test_framework.py` (all tests, through `ephemeral_overrides`) |
| TC-CFG-05 | `config/error_simulation.yaml` is valid and works | Load it; run it on ephemeral ports | Fault profile (spike factor 25, drop 0.05) recorded in the run; run completes | `test_edge_cases_integration.py::test_shipped_error_simulation_config_is_valid_and_drives_a_run` |

### 4.10 Regression tests for fixed bugs (spec: "fix it and explain the fix")

Each test is named `test_regression_<bug>` in `tests/test_regression.py` and
its docstring says why the original code would have failed. The numbers refer
to the table in DESIGN.md section 1.

| TC ID | Bug (DESIGN.md) | Expected result | Test function |
|---|---|---|---|
| TC-REG-01 | Fix 1: wrong ports in `main.py` | Ports 5000/5001/5002, equal to the config | `test_regression_main_ports_match_readme` |
| TC-REG-02 | Fix 2: short commands in `main.py` | Commands equal the emulators' commands; short ones are rejected, full ones work (params) | `test_regression_main_sends_full_commands`, `test_regression_short_command_is_rejected_full_command_works` |
| TC-REG-03 | Fix 3: CIRCUTOR command `-current` | README command accepted, the old one rejected | `test_regression_circutor_command_matches_readme` |
| TC-REG-04 | Fix 4: silent server, client hangs | Error reply in under 1 s; clients time out on a silent device | `test_regression_unknown_command_gets_reply_and_client_does_not_hang`, `test_regression_clients_time_out_on_silent_device` |
| TC-REG-05 | Fix 5: exception kills the server thread | Server still answers after a handler exception and after a connection reset | `test_regression_server_survives_exception_in_request_handler`, `test_regression_server_survives_connection_reset` |
| TC-REG-06 | Fix 6: no stop, fixed `sleep(5)`, no port 0 | `ready` within 1 s; `stop()` frees the port; start-up failure recorded and, on Windows, a used port is not "stolen" | `test_regression_emulator_signals_ready_without_fixed_sleep`, `test_regression_emulator_can_be_stopped`, `test_regression_startup_failure_is_recorded_not_a_silent_hang` |
| TC-REG-07 | Fix 7: legacy client printed only | Returns a float, or `None` for a non-numeric reply | `test_regression_legacy_client_returns_value_and_none_on_bad_reply` |
| TC-REG-08 | Fix 8: logger wrote nothing | Info message appears in the log file | `test_regression_logger_actually_writes_to_file` |
| TC-REG-09 | Fix 9: `NameError` and stub in the framework | Module imports; `run_test` returns a record | `test_regression_framework_imports_and_run_test_returns_a_result` |
| TC-REG-10 | Fix 10: broken example script | Passes the ammeter type; prints PASS lines | `test_regression_example_script_passes_ammeter_type_and_prints_results` |
| TC-REG-11 | Fix 11: `print` flood | Nothing on stdout; DEBUG log records exist | `test_regression_emulators_log_instead_of_print` |
| TC-REG-12 | Fix 12: unused libraries | `pyyaml` listed; numpy, scipy, pandas, seaborn not | `test_regression_requirements_have_no_unused_heavy_libraries` |
| TC-REG-13 | IPv6 delay (found while testing) | Client opens an `AF_INET` socket; request under 1 s | `test_regression_client_opens_ipv4_socket` (plus TC-TIME-04) |
| TC-REG-14 | Raw `KeyError` for an unknown ammeter | `ConfigError` that lists the configured names | `test_regression_unknown_ammeter_raises_config_error_listing_names` |

Limits of the regression tests: the IPv6 timing check can only fail for real
on Windows (Linux and macOS have no 2 s delay), so the `AF_INET` check is the
part that protects every platform. Fix 6 `SO_REUSEADDR` is only protected
indirectly (a used port must fail to bind), and that matters on Windows.

### 4.11 End to end (CLI)

| TC ID | Requirement | What is checked | Expected result | Test function |
|---|---|---|---|---|
| TC-E2E-01 | CLI `run`, `list`, `show` work together (in-process) | `run -n 5 -f 50` for all ammeters; `list`; `show nope` | Exit 0 with a comparison in the output; list shows greenlee; unknown run gives 2 | `test_framework.py::test_cli_end_to_end` |
| TC-E2E-02 | A run writes the documented files | 3 run folders with `result.json`, one comparison folder with `comparison.json` and `report.md`, 3 lines in `index.jsonl`, tag stored | All present; verdict PASS; tag `smoke` | `test_cli.py::test_run_all_writes_runs_comparison_and_index` |
| TC-E2E-03 | `-a` can be repeated to choose a subset | `-a entes -a circutor` | Only those two archived and printed | `test_cli.py::test_run_subset_of_ammeters` |
| TC-E2E-04 | The original `main.py` demo works (assignment step 0) | `python main.py` as a subprocess on its fixed ports 5000-5002 (skipped if they are busy) | Exit 0, a reading printed for each of the three ports, no error text | `test_cli.py::test_original_main_py_returns_data_from_all_three_ammeters` |

## 5. Gaps

These requirements have no test (or only a partial one). They are **not**
covered, and the table above says so. They feed the next improvement steps.

| ID | Gap | Rows | Planned step |
|---|---|---|---|
| G-1 | ~~No pytest markers~~ **Closed**: layer markers are registered and enforced (section 2). Still open: tests live in flat files, not in `unit/`, `integration/`, `e2e/` folders | section 2 | - |
| G-2 | ~~CLI tested by one test~~ **Mostly closed** by `test_cli.py` (real subprocess, exit codes 0/1/2, `-d`, `-a`, `-t`, `--no-plots`, list/show/compare). Still open: exit 2 for a used port (the framework reuses a listening port by design, so this needs a product decision); `-v`; `list`/`compare` on an empty archive | TC-ERR-18 | Edge cases |
| G-3 | ~~Missing unit tests for `timing_stats`, `welch_t`, `cohens_d`, `compare`, verdict rules~~ **Closed** (TC-TIME-05, TC-ACC-06/07, TC-ERR-17) | - | - |
| G-4 | Visualisation: files and their format are tested (PNG signature, sizes, missing matplotlib, nothing to draw) but not what the images show, so a plot with wrong data would still pass | TC-VIS-04 | Possible: compare against a reference image, or test the data passed to matplotlib |
| G-5 | Archive: a crash during a write and concurrent writers in one process are tested. Still open: several *processes* writing to one results folder (the lock is per process), a disk-full condition, two runs with an identical ID | TC-RES-10, TC-RES-12 | Edge cases / design decision |
| G-6 | ~~No hang guard~~ **Closed** (TC-ERR-16). Known limits: the guard ends the *whole* run, not just the stuck test (a hung test cannot be interrupted safely), so tests after it do not run; and a hang during collection or inside a session-scoped fixture is covered only by the CI job limit (15 min) | TC-ERR-16 | - |
| G-7 | ~~Shipped fault profile not tested~~ **Closed** (TC-CFG-05). Only `config/error_simulation.yaml`; `config/config.yaml` is covered by TC-CFG-02 | - | - |
| G-8 | CI workflow written (`.github/workflows/ci.yml`: Windows, Ubuntu, macOS x Python 3.10, 3.13). **Not yet verified**: the first run on GitHub has not happened, and only Windows / Python 3.13 has been run by hand. Real-time tests (`test_real_timing_is_close_to_plan`, 5% tolerance) may be flaky on shared CI runners | section 3 | Check the first run, then fix or relax what fails |
| G-9 | ~~Fourth ammeter untested~~ **Closed** (TC-API-08) | - | - |
| G-10 | ~~No coverage measurement~~ **Closed**: `python -m pytest --cov` (94.5% line+branch, CI fails below 90%). Not measured: subprocess runs (`test_cli.py`, the `main.py` test), so `main.py` shows 25% and `run_tests.py` 84% although both are exercised end to end. Biggest remaining uncovered code: the single-ammeter path of `run_tests.py` in-process, 5 lines in `base_ammeter.py` (abstract-method bodies, accept-loop `OSError`), `emulators.py` start-up timeout | whole plan | - |
| G-11 | Boundary cases are mostly covered (count 1-2, 1 MHz plan, 2 kHz run, all-failed session). Still open: a very long run (thousands of samples, memory and time of the analysis), a non-`MeasurementError` exception inside the measure callable (it would abort the run; no test states that this is intended), a device that sends a partial number (`1.5` of `1.5e-3`) and cannot be told from a valid one | sections 4.2, 4.4 | Optional |

## 6. How to run

```sh
python -m pytest                          # everything
python -m pytest tests/test_regression.py # the bug-fix guards only
python -m pytest -k "sampler or timing"   # by name
```
