# Ammeter test session

### greenlee  (run 20261217T150409_greenlee_b2573397)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 20 Hz, elapsed 4.9511 s, interval jitter 0.00015658 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV    | 95% CI            | outliers | out of range |
|----------|------------|-------------|----------|---------|-------|-------------------|----------|--------------|
| 0.28073  | 0.13132    | 0.66279     | 0.011803 | 5.6712  | 2.361 | 0.1495 .. 0.41196 | 2        | 0            |

- Drift: no significant drift (permutation test p = 0.670); half-to-half median shift +10.0%, Theil-Sen slope 0.00034933 A/sample (+26.3% of median over the run)

### entes  (run 20261217T150416_entes_e514051c)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 20 Hz, elapsed 4.951 s, interval jitter 0.00017406 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV      | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|---------|------------------|----------|--------------|
| 65.902   | 62.744     | 38.943      | 7.3162  | 156.02  | 0.59092 | 58.191 .. 73.612 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.612); half-to-half median shift -3.9%, Theil-Sen slope -0.0042337 A/sample (-0.7% of median over the run)

### circutor  (run 20261217T150422_circutor_89db4533)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 19.999 Hz, elapsed 4.9515 s, interval jitter 0.00015894 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A] | CV      | 95% CI               | outliers | out of range |
|----------|------------|-------------|-----------|---------|---------|----------------------|----------|--------------|
| 0.031177 | 0.029376   | 0.01563     | 0.0055029 | 0.06803 | 0.50131 | 0.028083 .. 0.034272 | 0        | 0            |

- Drift: no significant drift (permutation test p = 0.410); half-to-half median shift +15.7%, Theil-Sen slope -3.7116e-06 A/sample (-1.3% of median over the run)

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s   | score |
|----------|----------|-----------|---------|--------------|------------|-------|
| greenlee | 0.28073  | 0.66279   | 2.361   | 1            | 0.00015658 | 64.88 |
| entes    | 65.902   | 38.943    | 0.59092 | 1            | 0.00017406 | 81.43 |
| circutor | 0.031177 | 0.01563   | 0.50131 | 1            | 0.00015894 | 83.3  |

- Most reliable (score): **circutor**  - ranking: circutor, entes, greenlee
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.0042598  | -16.848 | -2.3827  | no             |
| greenlee vs circutor | 9.0043     | 3.7641  | 0.53233  | no             |
| entes vs circutor    | 2113.8     | 16.915  | 2.3921   | no             |