# EXP-0001 benchmark · DEV

100 paired MC seeds per scenario. [Input hashes](dataset.json).

## kf_model_v2

| Scenario | V1 M1 | V1 M2 | V1 gap | V2 M1 | V2 M2 | V2 gap | V2/V1 M1 [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 7.7378 | 6.1566 | 1.5812 | 7.4294 | 5.9054 | 1.5239 | 0.9601 [0.9445, 0.9755] |
| tc03_zigzag | 14.2762 | 8.8948 | 5.3814 | 10.8017 | 7.6082 | 3.1936 | 0.7566 [0.7461, 0.7676] |
| tc04_occlusion | 10.5697 | 6.2802 | 4.2895 | 9.9972 | 6.0747 | 3.9224 | 0.9458 [0.9371, 0.9547] |
| tc05_outlier | 28.0483 | 23.2790 | 4.7693 | 7.5284 | 6.0056 | 1.5227 | 0.2684 [0.2626, 0.2740] |
| tc06_circle | 32.6351 | 17.1885 | 15.4466 | 8.1118 | 6.2863 | 1.8255 | 0.2486 [0.2452, 0.2518] |
| tc07_uart | 11.4360 | 7.6436 | 3.7924 | 10.8285 | 7.3313 | 3.4972 | 0.9469 [0.9123, 0.9827] |
| tc08_turn_occl | 16.7881 | 8.4950 | 8.2931 | 14.1637 | 6.7620 | 7.4017 | 0.8437 [0.8371, 0.8502] |
| tc09_circle_outlier | 44.7478 | 31.0839 | 13.6639 | 8.2991 | 6.4488 | 1.8503 | 0.1855 [0.1831, 0.1879] |
| tc10_accel | 18.6067 | 10.5712 | 8.0355 | 8.8900 | 6.6967 | 2.1933 | 0.4778 [0.4708, 0.4848] |
| tc11_long | 20.2185 | 15.2401 | 4.9784 | 8.9039 | 6.8078 | 2.0961 | 0.4404 [0.4307, 0.4516] |

Equal-weight geometric mean M1 ratio **0.519404** (95% CI 0.516298–0.522486). The meaningful-improvement criterion was met.

Regression tolerance violations — none.

## ref_fullmatrix

| Scenario | V1 M1 | V1 M2 | V1 gap | V2 M1 | V2 M2 | V2 gap | V2/V1 M1 [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 7.7378 | 6.1566 | 1.5812 | 7.4294 | 5.9054 | 1.5239 | 0.9601 [0.9445, 0.9755] |
| tc03_zigzag | 14.2762 | 8.8948 | 5.3814 | 10.8017 | 7.6082 | 3.1936 | 0.7566 [0.7461, 0.7676] |
| tc04_occlusion | 10.5697 | 6.2802 | 4.2895 | 9.9972 | 6.0747 | 3.9224 | 0.9458 [0.9371, 0.9547] |
| tc05_outlier | 28.0483 | 23.2790 | 4.7693 | 7.5284 | 6.0056 | 1.5227 | 0.2684 [0.2626, 0.2740] |
| tc06_circle | 32.6351 | 17.1885 | 15.4466 | 8.1118 | 6.2863 | 1.8255 | 0.2486 [0.2452, 0.2518] |
| tc07_uart | 11.4360 | 7.6436 | 3.7924 | 10.8285 | 7.3313 | 3.4972 | 0.9469 [0.9123, 0.9827] |
| tc08_turn_occl | 16.7881 | 8.4950 | 8.2931 | 14.1637 | 6.7620 | 7.4017 | 0.8437 [0.8371, 0.8502] |
| tc09_circle_outlier | 44.7478 | 31.0839 | 13.6639 | 8.2991 | 6.4488 | 1.8503 | 0.1855 [0.1831, 0.1879] |
| tc10_accel | 18.6067 | 10.5712 | 8.0355 | 8.8900 | 6.6967 | 2.1933 | 0.4778 [0.4708, 0.4848] |
| tc11_long | 20.2185 | 15.2401 | 4.9784 | 8.9039 | 6.8078 | 2.0961 | 0.4404 [0.4307, 0.4516] |

Equal-weight geometric mean M1 ratio **0.519404** (95% CI 0.516298–0.522486). The meaningful-improvement criterion was met.

Regression tolerance violations — none.

M1 is one-step prediction RMSE. M2 is filtered RMSE on valid measurements. Gap is M1 minus M2 in pixels. The [metrics JSON](metrics.json) also reports the gap on matched valid post-init timestamps.

The [metrics JSON](metrics.json) contains separate DEV fixed-vector results. Fixed tracks are excluded from paired MC estimates.
