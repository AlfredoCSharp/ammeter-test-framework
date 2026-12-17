# Ammeter test session

### greenlee  (run 20261217T150430_greenlee_7d8d6e4b)

- Samples: 49/60 succeeded (success rate 81.7%), errors: {'InvalidResponseError': 6, 'AmmeterTimeoutError': 5}
- Sampling: planned 20 Hz over 3 s, achieved 18.397 Hz, elapsed 3.2221 s, interval jitter 0.088367 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV     | 95% CI            | outliers | out of range |
|----------|------------|-------------|----------|---------|--------|-------------------|----------|--------------|
| 2.867    | 0.15909    | 17.55       | 0.016478 | 123.09  | 6.1217 | -2.1475 .. 7.8814 | 1        | 1            |

- Drift: no significant drift (permutation test p = 0.106); half-to-half median shift +43.7%, Theil-Sen slope 0.001871 A/sample (+56.5% of median over the run)

### entes  (run 20261217T150434_entes_bf4bde61)

- Samples: 55/60 succeeded (success rate 91.7%), errors: {'InvalidResponseError': 4, 'AmmeterTimeoutError': 1}
- Sampling: planned 20 Hz over 3 s, achieved 19.998 Hz, elapsed 2.9516 s, interval jitter 0.044041 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV     | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|--------|------------------|----------|--------------|
| 102.67   | 70.736     | 147.08      | 10.117  | 990.91  | 1.4326 | 63.002 .. 142.33 | 2        | 2            |

- Drift: no significant drift (permutation test p = 0.383); half-to-half median shift -13.5%, Theil-Sen slope -0.25083 A/sample (-19.1% of median over the run)

### circutor  (run 20261217T150438_circutor_59c74c3e)

- Samples: 43/60 succeeded (success rate 71.7%), errors: {'InvalidResponseError': 11, 'AmmeterTimeoutError': 6}
- Sampling: planned 20 Hz over 3 s, achieved 15.85 Hz, elapsed 4.0349 s, interval jitter 0.08664 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A]  | CV      | 95% CI               | outliers | out of range |
|----------|------------|-------------|-----------|----------|---------|----------------------|----------|--------------|
| 0.030431 | 0.030442   | 0.013814    | 0.0073689 | 0.058888 | 0.45393 | 0.026218 .. 0.034644 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.640); half-to-half median shift +11.6%, Theil-Sen slope -3.5788e-05 A/sample (-4.9% of median over the run)

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s | score |
|----------|----------|-----------|---------|--------------|----------|-------|
| greenlee | 2.867    | 17.55     | 6.1217  | 0.81667      | 0.088367 | 51.11 |
| entes    | 102.67   | 147.08    | 1.4326  | 0.91667      | 0.044041 | 67.33 |
| circutor | 0.030431 | 0.013814  | 0.45393 | 0.71667      | 0.08664  | 75.89 |

- Most reliable (score): **circutor**  - ranking: circutor, entes, greenlee
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.027925   | -4.9924 | -0.92671 | no             |
| greenlee vs circutor | 94.212     | 1.1313  | 0.22131  | yes            |
| entes vs circutor    | 3373.8     | 5.1752  | 0.93042  | no             |