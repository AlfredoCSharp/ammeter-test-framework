# Ammeter test session

### greenlee  (run 20261213T105001_greenlee_f00e33fd)

- Samples: 49/60 succeeded (success rate 81.7%), errors: {'InvalidResponseError': 6, 'AmmeterTimeoutError': 5}
- Sampling: planned 20 Hz over 3 s, achieved 18.475 Hz, elapsed 3.1941 s, interval jitter 0.088413 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV    | 95% CI             | outliers | out of range |
|----------|------------|-------------|----------|---------|-------|--------------------|----------|--------------|
| 0.33661  | 0.11924    | 0.56384     | 0.014138 | 2.8267  | 1.675 | 0.17552 .. 0.49771 | 1        | 0            |

- Drift: slope 0.010363 A/sample, half-to-half shift 0.658

### entes  (run 20261213T105005_entes_a0ead941)

- Samples: 55/60 succeeded (success rate 91.7%), errors: {'InvalidResponseError': 4, 'AmmeterTimeoutError': 1}
- Sampling: planned 20 Hz over 3 s, achieved 20 Hz, elapsed 2.9507 s, interval jitter 0.043836 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV     | 95% CI          | outliers | out of range |
|----------|------------|-------------|---------|---------|--------|-----------------|----------|--------------|
| 160.82   | 51.176     | 539.37      | 8.2132  | 3691.7  | 3.3539 | 15.36 .. 306.27 | 2        | 2            |

- Drift: slope -3.7177 A/sample, half-to-half shift -1.304

### circutor  (run 20261213T105009_circutor_b8a91a86)

- Samples: 43/60 succeeded (success rate 71.7%), errors: {'InvalidResponseError': 11, 'AmmeterTimeoutError': 6}
- Sampling: planned 20 Hz over 3 s, achieved 16.129 Hz, elapsed 3.9716 s, interval jitter 0.085454 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A]  | CV      | 95% CI               | outliers | out of range |
|----------|------------|-------------|-----------|----------|---------|----------------------|----------|--------------|
| 0.028594 | 0.027765   | 0.01395     | 0.0087065 | 0.059594 | 0.48787 | 0.024339 .. 0.032848 | 0        | 0            |

- Drift: slope -6.2612e-05 A/sample, half-to-half shift -0.10486

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s | score |
|----------|----------|-----------|---------|--------------|----------|-------|
| greenlee | 0.33661  | 0.56384   | 1.675   | 0.81667      | 0.088413 | 63.19 |
| entes    | 160.82   | 539.37    | 3.3539  | 0.91667      | 0.043836 | 58.26 |
| circutor | 0.028594 | 0.01395   | 0.48787 | 0.71667      | 0.085454 | 75.11 |

- Most reliable (score): **circutor**  - ranking: circutor, greenlee, entes
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.0020931  | -2.2066 | -0.40892 | no             |
| greenlee vs circutor | 11.772     | 3.8227  | 0.74784  | no             |
| entes vs circutor    | 5624.3     | 2.2108  | 0.39747  | no             |