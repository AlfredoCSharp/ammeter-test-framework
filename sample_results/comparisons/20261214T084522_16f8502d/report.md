# Ammeter test session

### greenlee  (run 20261214T084509_greenlee_5db4e3c0)

- Samples: 49/60 succeeded (success rate 81.7%), errors: {'InvalidResponseError': 6, 'AmmeterTimeoutError': 5}
- Sampling: planned 20 Hz over 3 s, achieved 18.128 Hz, elapsed 3.2559 s, interval jitter 0.08895 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV     | 95% CI                | outliers | out of range |
|----------|------------|-------------|----------|---------|--------|-----------------------|----------|--------------|
| 0.54628  | 0.097471   | 1.914       | 0.016459 | 11.767  | 3.5036 | -0.00056759 .. 1.0931 | 2        | 0            |

- Drift: no significant drift (permutation test p = 0.483); half-to-half median shift +14.2%, Theil-Sen slope 0.00083503 A/sample (+41.1% of median over the run)

### entes  (run 20261214T084514_entes_686e8a60)

- Samples: 55/60 succeeded (success rate 91.7%), errors: {'InvalidResponseError': 4, 'AmmeterTimeoutError': 1}
- Sampling: planned 20 Hz over 3 s, achieved 19.997 Hz, elapsed 2.9637 s, interval jitter 0.043077 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV     | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|--------|------------------|----------|--------------|
| 150.16   | 74.795     | 398.27      | 7.0987  | 2373.4  | 2.6523 | 42.754 .. 257.57 | 2        | 2            |

- Drift: no significant drift (permutation test p = 0.946); half-to-half median shift -2.4%, Theil-Sen slope -0.10745 A/sample (-7.8% of median over the run)

### circutor  (run 20261214T084517_circutor_fe86388d)

- Samples: 43/60 succeeded (success rate 71.7%), errors: {'InvalidResponseError': 11, 'AmmeterTimeoutError': 6}
- Sampling: planned 20 Hz over 3 s, achieved 15.996 Hz, elapsed 4.0001 s, interval jitter 0.084564 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A]  | CV      | 95% CI              | outliers | out of range |
|----------|------------|-------------|-----------|----------|---------|---------------------|----------|--------------|
| 0.032315 | 0.03237    | 0.014509    | 0.0059779 | 0.060922 | 0.44898 | 0.027889 .. 0.03674 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.992); half-to-half median shift -1.8%, Theil-Sen slope -5.4677e-06 A/sample (-0.7% of median over the run)

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s | score |
|----------|----------|-----------|---------|--------------|----------|-------|
| greenlee | 0.54628  | 1.914     | 3.5036  | 0.81667      | 0.08895  | 55.6  |
| entes    | 150.16   | 398.27    | 2.6523  | 0.91667      | 0.043077 | 60.46 |
| circutor | 0.032315 | 0.014509  | 0.44898 | 0.71667      | 0.084564 | 76.01 |

- Most reliable (score): **circutor**  - ranking: circutor, entes, greenlee
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.003638   | -2.7859 | -0.51629 | no             |
| greenlee vs circutor | 16.905     | 1.8797  | 0.3677   | yes            |
| entes vs circutor    | 4646.8     | 2.7955  | 0.5026   | no             |