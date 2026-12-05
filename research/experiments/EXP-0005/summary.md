# H1 — VALID vs V2

DEV selection **h1_h0**. 100 paired seeds per scenario, 2,000 bootstrap draws.

M3 columns give candidate RMSE in px with candidate/V2 ratio in parentheses. M5 columns give candidate/V2 P99 ratios. A dash in the last column indicates all five tolerances passed.

## h1_v2

M1 geometric mean **1.050359** (95% CI 1.037440–1.065747). Meaningful improvement **FAIL**. Regression **FAIL**.

| Scenario | r(M1) | r(M2) | M3 h5 | M3 h10 | M5 M1 | M5 M2 | M6 V2→candidate | Failed tolerances |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 1.0581 | 1.0135 | 18.744 (1.1582) | 34.577 (1.1916) | 1.2329 | 1.0299 | 0.00→0.00 | M1, M5_M1_p99 |
| tc03_zigzag | 1.0249 | 1.0078 | 31.483 (1.0408) | 66.977 (1.0342) | 1.0429 | 1.0058 | 0.00→0.00 | — |
| tc04_occlusion | 1.0229 | 1.0126 | 19.412 (1.0983) | 32.736 (1.1403) | 1.0176 | 1.0503 | 0.00→0.00 | — |
| tc05_outlier | 1.0570 | 1.0132 | 18.802 (1.1569) | 34.629 (1.1908) | 1.2291 | 1.0259 | 0.00→0.00 | M1, M5_M1_p99 |
| tc06_circle | 1.0270 | 1.0068 | 20.874 (1.0593) | 44.761 (1.0500) | 1.0918 | 1.0209 | 0.00→0.00 | — |
| tc07_uart | 1.1004 | 1.0395 | 35.971 (1.2045) | 85.390 (1.2501) | 1.2256 | 1.1069 | 0.00→0.00 | M1, M5_M1_p99, M5_M2_p99 |
| tc08_turn_occl | 1.0122 | 1.0098 | 35.276 (1.0261) | 69.424 (1.0254) | 1.0000 | 1.0138 | 0.00→0.00 | — |
| tc09_circle_outlier | 1.0260 | 1.0066 | 21.096 (1.0580) | 45.099 (1.0492) | 1.0799 | 1.0207 | 0.00→0.00 | — |
| tc10_accel | 1.0358 | 1.0099 | 24.766 (1.0629) | 53.837 (1.0458) | 1.1303 | 1.0364 | 0.00→0.00 | M5_M1_p99 |
| tc11_long | 1.1468 | 1.0878 | 23.274 (1.1616) | 43.220 (1.1376) | 1.0104 | 1.0041 | 0.00→0.00 | M1, M2 |

Losing scenarios on any displayed metric — tc02_cv (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc03_zigzag (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc04_occlusion (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc05_outlier (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc06_circle (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc07_uart (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc08_turn_occl (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc09_circle_outlier (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc10_accel (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc11_long (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10).

## h1_h0

M1 geometric mean **1.050637** (95% CI 1.037709–1.065704). Meaningful improvement **FAIL**. Regression **FAIL**.

| Scenario | r(M1) | r(M2) | M3 h5 | M3 h10 | M5 M1 | M5 M2 | M6 V2→candidate | Failed tolerances |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| tc02_cv | 1.0464 | 1.0036 | 18.569 (1.1473) | 34.313 (1.1825) | 1.2329 | 1.0223 | 0.00→0.00 | M5_M1_p99 |
| tc03_zigzag | 1.0429 | 1.0265 | 31.839 (1.0526) | 67.513 (1.0425) | 1.0520 | 1.0203 | 0.00→0.00 | — |
| tc04_occlusion | 0.9958 | 1.0034 | 19.046 (1.0776) | 32.262 (1.1238) | 0.9741 | 1.0480 | 0.00→0.00 | — |
| tc05_outlier | 1.0450 | 1.0030 | 18.624 (1.1460) | 34.362 (1.1816) | 1.2291 | 1.0170 | 0.00→0.00 | M5_M1_p99 |
| tc06_circle | 1.0313 | 1.0097 | 21.030 (1.0673) | 45.120 (1.0584) | 1.0876 | 1.0232 | 0.00→0.00 | — |
| tc07_uart | 1.0986 | 1.0372 | 35.957 (1.2041) | 85.386 (1.2500) | 1.2256 | 1.1069 | 0.00→0.00 | M1, M5_M1_p99, M5_M2_p99 |
| tc08_turn_occl | 1.0144 | 1.0195 | 35.363 (1.0286) | 69.583 (1.0278) | 0.9937 | 1.0383 | 0.00→0.00 | — |
| tc09_circle_outlier | 1.0307 | 1.0097 | 21.259 (1.0661) | 45.467 (1.0578) | 1.0798 | 1.0201 | 0.00→0.00 | — |
| tc10_accel | 1.0478 | 1.0197 | 25.061 (1.0756) | 54.348 (1.0557) | 1.1313 | 1.0377 | 0.00→0.00 | M5_M1_p99 |
| tc11_long | 1.1627 | 1.1006 | 23.642 (1.1800) | 43.798 (1.1528) | 1.0128 | 1.0077 | 0.00→0.00 | M1, M2 |

Losing scenarios on any displayed metric — tc02_cv (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc03_zigzag (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc04_occlusion (M2, M5_M2_p99, M3_h5, M3_h10), tc05_outlier (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc06_circle (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc07_uart (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc08_turn_occl (M1, M2, M5_M2_p99, M3_h5, M3_h10), tc09_circle_outlier (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc10_accel (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10), tc11_long (M1, M2, M5_M1_p99, M5_M2_p99, M3_h5, M3_h10).
