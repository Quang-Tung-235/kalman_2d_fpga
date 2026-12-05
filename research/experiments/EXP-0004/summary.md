# H0 — VALID vs V2

DEV selection **h0**. 100 paired seeds per scenario, 2,000 bootstrap draws.

M3 columns give candidate RMSE in px with candidate/V2 ratio in parentheses. M5 columns give candidate/V2 P99 ratios. A dash in the last column indicates all five tolerances passed.

## h0

M1 geometric mean **0.998786** (95% CI 0.998294–0.999304). Meaningful improvement **FAIL**. Regression **PASS**.

| Scenario | r(M1) | r(M2) | M3 h5 | M3 h10 | M5 M1 | M5 M2 | M6 V2→candidate | Failed tolerances |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 0.9879 | 0.9901 | 15.992 (0.9881) | 28.724 (0.9899) | 0.9946 | 0.9882 | 0.00→0.00 | — |
| tc03_zigzag | 1.0179 | 1.0187 | 30.596 (1.0115) | 65.278 (1.0080) | 1.0124 | 1.0147 | 0.00→0.00 | — |
| tc04_occlusion | 0.9724 | 0.9908 | 17.279 (0.9776) | 28.188 (0.9818) | 0.9586 | 0.9988 | 0.00→0.00 | — |
| tc05_outlier | 0.9877 | 0.9899 | 16.056 (0.9880) | 28.783 (0.9898) | 0.9916 | 0.9842 | 0.00→0.00 | — |
| tc06_circle | 1.0038 | 1.0026 | 19.844 (1.0071) | 42.953 (1.0076) | 0.9936 | 1.0037 | 0.00→0.00 | — |
| tc07_uart | 0.9990 | 0.9980 | 29.897 (1.0011) | 68.439 (1.0019) | 1.0000 | 0.9902 | 0.00→0.00 | — |
| tc08_turn_occl | 1.0019 | 1.0095 | 34.452 (1.0021) | 67.834 (1.0020) | 0.9937 | 1.0103 | 0.00→0.00 | — |
| tc09_circle_outlier | 1.0042 | 1.0029 | 20.086 (1.0073) | 43.318 (1.0078) | 0.9959 | 0.9998 | 0.00→0.00 | — |
| tc10_accel | 1.0112 | 1.0095 | 23.571 (1.0117) | 51.960 (1.0093) | 0.9955 | 1.0070 | 0.00→0.00 | — |
| tc11_long | 1.0026 | 1.0042 | 20.025 (0.9994) | 37.919 (0.9981) | 1.0023 | 1.0021 | 0.00→0.00 | — |

Losing scenarios on any displayed metric — tc03_zigzag (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc06_circle (M1, M2, M5_M2_p99, M3_h5, M3_h10), tc07_uart (M5_M1_p99, M3_h5, M3_h10), tc08_turn_occl (M1, M2, M5_M2_p99, M3_h5, M3_h10), tc09_circle_outlier (M1, M2, M3_h5, M3_h10), tc10_accel (M1, M2, M5_M2_p99, M3_h5, M3_h10), tc11_long (M1, M2, M5_M1_p99, M5_M2_p99).
