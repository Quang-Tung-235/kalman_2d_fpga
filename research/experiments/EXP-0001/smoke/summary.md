# EXP-0001 benchmark · DEV

2 paired MC seeds per scenario. [Input hashes](dataset.json).

## kf_model_v2

| Scenario | V1 M1 | V1 M2 | V1 gap | V2 M1 | V2 M2 | V2 gap | V2/V1 M1 [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 6.9660 | 5.6557 | 1.3104 | 6.6553 | 5.2952 | 1.3601 | 0.9554 [0.9308, 1.0002] |
| tc03_zigzag | 13.8819 | 8.3562 | 5.5257 | 10.4681 | 7.2148 | 3.2533 | 0.7541 [0.7194, 0.7834] |
| tc04_occlusion | 10.6748 | 5.3509 | 5.3239 | 10.4693 | 5.2941 | 5.1752 | 0.9808 [0.9751, 1.0061] |
| tc05_outlier | 27.1904 | 22.6931 | 4.4972 | 6.8019 | 5.4550 | 1.3469 | 0.2502 [0.2127, 0.2767] |
| tc06_circle | 32.6044 | 16.7024 | 15.9020 | 7.8810 | 6.0850 | 1.7960 | 0.2417 [0.2407, 0.2428] |
| tc07_uart | 10.7046 | 6.6680 | 4.0366 | 8.6799 | 6.1301 | 2.5497 | 0.8109 [0.7377, 1.0475] |
| tc08_turn_occl | 16.7086 | 7.7465 | 8.9620 | 14.3079 | 6.1739 | 8.1341 | 0.8563 [0.8323, 0.8779] |
| tc09_circle_outlier | 44.9277 | 30.9995 | 13.9282 | 7.9309 | 6.1278 | 1.8031 | 0.1765 [0.1758, 0.1773] |
| tc10_accel | 18.9793 | 10.5293 | 8.4500 | 8.9624 | 6.6966 | 2.2659 | 0.4722 [0.4275, 0.5134] |
| tc11_long | 20.2884 | 15.4308 | 4.8576 | 8.6021 | 6.5137 | 2.0884 | 0.4240 [0.4143, 0.4339] |

Equal-weight geometric mean M1 ratio **0.503566** (95% CI 0.488883–0.523511). The meaningful-improvement criterion was unmet.

Regression tolerance violations — none.

## ref_fullmatrix

| Scenario | V1 M1 | V1 M2 | V1 gap | V2 M1 | V2 M2 | V2 gap | V2/V1 M1 [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 6.9660 | 5.6557 | 1.3104 | 6.6553 | 5.2952 | 1.3601 | 0.9554 [0.9308, 1.0002] |
| tc03_zigzag | 13.8819 | 8.3562 | 5.5257 | 10.4681 | 7.2148 | 3.2533 | 0.7541 [0.7194, 0.7834] |
| tc04_occlusion | 10.6748 | 5.3509 | 5.3239 | 10.4693 | 5.2941 | 5.1752 | 0.9808 [0.9751, 1.0061] |
| tc05_outlier | 27.1904 | 22.6931 | 4.4972 | 6.8019 | 5.4550 | 1.3469 | 0.2502 [0.2127, 0.2767] |
| tc06_circle | 32.6044 | 16.7024 | 15.9020 | 7.8810 | 6.0850 | 1.7960 | 0.2417 [0.2407, 0.2428] |
| tc07_uart | 10.7046 | 6.6680 | 4.0366 | 8.6799 | 6.1301 | 2.5497 | 0.8109 [0.7377, 1.0475] |
| tc08_turn_occl | 16.7086 | 7.7465 | 8.9620 | 14.3079 | 6.1739 | 8.1341 | 0.8563 [0.8323, 0.8779] |
| tc09_circle_outlier | 44.9277 | 30.9995 | 13.9282 | 7.9309 | 6.1278 | 1.8031 | 0.1765 [0.1758, 0.1773] |
| tc10_accel | 18.9793 | 10.5293 | 8.4500 | 8.9624 | 6.6966 | 2.2659 | 0.4722 [0.4275, 0.5134] |
| tc11_long | 20.2884 | 15.4308 | 4.8576 | 8.6021 | 6.5137 | 2.0884 | 0.4240 [0.4143, 0.4339] |

Equal-weight geometric mean M1 ratio **0.503566** (95% CI 0.488883–0.523511). The meaningful-improvement criterion was unmet.

Regression tolerance violations — none.

M1 is one-step prediction RMSE. M2 is filtered RMSE on valid measurements. Gap is M1 minus M2 in pixels. The [metrics JSON](metrics.json) also reports the gap on matched valid post-init timestamps.

The [metrics JSON](metrics.json) contains separate DEV fixed-vector results. Fixed tracks are excluded from paired MC estimates.
