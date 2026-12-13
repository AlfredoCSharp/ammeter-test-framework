# Ammeter test session

### greenlee  (run 20261213T104942_greenlee_3a46f4c8)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 20 Hz, elapsed 4.951 s, interval jitter 0.0002298 s

| mean [A] | median [A] | std dev [A] | min [A]  | max [A] | CV    | 95% CI             | outliers | out of range |
|----------|------------|-------------|----------|---------|-------|--------------------|----------|--------------|
| 0.2471   | 0.12141    | 0.43192     | 0.010504 | 2.9718  | 1.748 | 0.16158 .. 0.33262 | 4        | 0            |

- Drift: slope 0.002414 A/sample, half-to-half shift 0.56055

### entes  (run 20261213T104948_entes_0cdb291a)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 19.999 Hz, elapsed 4.9509 s, interval jitter 0.00022603 s

| mean [A] | median [A] | std dev [A] | min [A] | max [A] | CV      | 95% CI           | outliers | out of range |
|----------|------------|-------------|---------|---------|---------|------------------|----------|--------------|
| 72.923   | 59.021     | 46.071      | 9.1728  | 193.04  | 0.63178 | 63.801 .. 82.046 | 0        | 0            |

- Drift: slope 0.038348 A/sample, half-to-half shift 0.098967

### circutor  (run 20261213T104954_circutor_34fce9d3)

- Samples: 100/100 succeeded (success rate 100.0%)
- Sampling: planned 20 Hz over 5 s, achieved 20 Hz, elapsed 4.9633 s, interval jitter 0.00022308 s

| mean [A] | median [A] | std dev [A] | min [A]   | max [A]  | CV      | 95% CI               | outliers | out of range |
|----------|------------|-------------|-----------|----------|---------|----------------------|----------|--------------|
| 0.029028 | 0.027764   | 0.014089    | 0.0069342 | 0.068562 | 0.48537 | 0.026238 .. 0.031818 | 0        | 0            |

- Drift: slope -2.4512e-05 A/sample, half-to-half shift 0.0059843

## Cross-ammeter comparison

| ammeter  | mean_a   | std_dev_a | cv      | success_rate | jitter_s   | score |
|----------|----------|-----------|---------|--------------|------------|-------|
| greenlee | 0.2471   | 0.43192   | 1.748   | 1            | 0.0002298  | 68.2  |
| entes    | 72.923   | 46.071    | 0.63178 | 1            | 0.00022603 | 80.64 |
| circutor | 0.029028 | 0.014089  | 0.48537 | 1            | 0.00022308 | 83.66 |

- Most reliable (score): **circutor**  - ranking: circutor, entes, greenlee
- Most precise (lowest CV): **circutor**

| pair                 | mean_ratio | welch_t | cohens_d | means_agree_95 |
|----------------------|------------|---------|----------|----------------|
| greenlee vs entes    | 0.0033885  | -15.774 | -2.2308  | no             |
| greenlee vs circutor | 8.5125     | 5.0462  | 0.71364  | no             |
| entes vs circutor    | 2512.2     | 15.822  | 2.2376   | no             |