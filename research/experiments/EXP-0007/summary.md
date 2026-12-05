# EXP-0007 — Final HELD-OUT evaluation

100 paired seeds per family (9000–9099). Values below are from the independent full-matrix float64 backend. [Both backends and all metrics](metrics.json) · [Seed ranges and hashes](dataset.json)

V2/V1 geometric mean M1 ratio **0.234508** (95% paired-bootstrap CI 0.233336–0.235673).

## RMSE in pixels

| Family | Measurements | M1 V1 / V2 | M2 V1 / V2 | M3 h5 V1 / V2 | M3 h10 V1 / V2 | M4 V1 / V2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| figure_8 | 9.928 | 18.676/10.033 | 10.787/7.217 | 76.303/28.731 | 158.716/66.226 | —/— |
| stop_and_go | 9.985 | 9.878/7.899 | 6.954/6.213 | 31.328/17.618 | 62.277/34.112 | —/— |
| ellipse | 9.993 | 24.851/7.674 | 13.338/6.103 | 106.002/17.359 | 215.106/36.747 | —/— |
| sharp_turns | 9.973 | 16.523/9.473 | 9.742/6.935 | 65.129/24.626 | 131.760/50.866 | —/— |
| heavy_tailed_noise | 9.889 | 19.764/6.676 | 10.985/5.555 | 82.292/12.544 | 165.488/22.125 | —/— |
| random_packet_loss | 9.948 | 23.371/7.488 | 11.372/6.039 | 86.520/13.443 | 171.075/23.073 | 22.111/7.580 |
| long_occlusion | 10.007 | 79.144/76.509 | 12.555/5.938 | 117.983/85.320 | 190.479/97.300 | 138.346/137.473 |
| outlier_during_reacquisition | 18.743 | 28.757/32.077 | 21.269/29.968 | 87.396/44.096 | 171.691/65.122 | 33.486/32.433 |
| negative_large_coordinates | 10.016 | 32,955.946/7.965 | 16,512.390/5.848 | 145,671.740/21.360 | 293,292.088/39.899 | —/— |

Measurement RMSE uses the same visible samples as M2. M4 excludes the time before the first valid pair. A dash denotes no eligible samples.

## Tail error in pixels

| Family | M1 V1 max / P95 / P99 | M1 V2 max / P95 / P99 | M2 V1 max / P95 / P99 | M2 V2 max / P95 / P99 |
| --- | ---: | ---: | ---: | ---: |
| figure_8 | 156.838 / 19.605 / 98.824 | 33.999 / 16.739 / 20.201 | 97.832 / 14.603 / 45.059 | 22.669 / 12.307 / 14.945 |
| stop_and_go | 68.438 / 15.746 / 37.672 | 32.333 / 13.936 / 17.790 | 42.271 / 11.787 / 19.597 | 22.837 / 10.822 / 13.523 |
| ellipse | 228.414 / 17.770 / 142.337 | 30.193 / 13.363 / 16.640 | 122.678 / 14.289 / 65.056 | 20.920 / 10.629 / 13.247 |
| sharp_turns | 135.658 / 23.961 / 83.600 | 38.908 / 20.104 / 26.707 | 80.017 / 15.635 / 39.071 | 26.547 / 13.174 / 17.738 |
| heavy_tailed_noise | 230.370 / 19.741 / 110.895 | 95.938 / 12.092 / 18.705 | 101.419 / 16.346 / 51.389 | 99.056 / 10.038 / 15.545 |
| random_packet_loss | 408.108 / 17.721 / 125.913 | 41.971 / 13.108 / 17.172 | 102.721 / 13.989 / 52.674 | 25.481 / 10.551 / 13.256 |
| long_occlusion | 418.878 / 203.251 / 289.986 | 413.125 / 202.527 / 285.485 | 98.868 / 20.535 / 54.149 | 26.476 / 10.318 / 12.911 |
| outlier_during_reacquisition | 260.535 / 53.525 / 138.087 | 283.990 / 42.237 / 242.518 | 248.752 / 26.005 / 92.142 | 271.964 / 16.853 / 234.100 |
| negative_large_coordinates | 284,235.815 / 12,889.716 / 195,107.866 | 58.643 / 12.286 / 27.022 | 154,638.933 / 7,700.653 / 89,869.149 | 27.682 / 10.146 / 13.577 |

## Robustness and consistency

| Family | M6 V1 / V2 | M7 true rejection V1 / V2 | M7 false rejection V1 / V2 | Reacq. V1 / V2 | Mean NIS V1 / V2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| figure_8 | 0.00% / 0.00% | — / — | 0.00% / 0.00% | — (0/0) / — (0/0) | 6.869 / 2.411 |
| stop_and_go | 0.00% / 0.00% | — / — | 0.00% / 0.00% | — (0/0) / — (0/0) | 2.484 / 1.947 |
| ellipse | 0.00% / 0.00% | — / — | 0.00% / 0.00% | — (0/0) / — (0/0) | 11.265 / 1.914 |
| sharp_turns | 0.00% / 0.00% | — / — | 0.00% / 0.00% | — (0/0) / — (0/0) | 5.418 / 2.312 |
| heavy_tailed_noise | 0.00% / 0.00% | — / — | 0.00% / 0.06% | — (0/0) / — (0/0) | 7.457 / 1.703 |
| random_packet_loss | 0.00% / 0.00% | — / — | 0.00% / 0.00% | 3.100 (2172/3208) / 3.029 (2216/3208) | 8.228 / 1.728 |
| long_occlusion | 96.00% / 96.00% | — / — | 0.00% / 0.00% | 3.200 (100/100) / 3.200 (100/100) | 9.820 / 1.768 |
| outlier_during_reacquisition | 0.00% / 0.00% | 0.00% / 0.00% | 0.00% / 0.93% | 12.780 (100/100) / 15.900 (100/100) | 11.371 / 9.125 |
| negative_large_coordinates | 100.00% / 0.00% | — / — | 0.00% / 0.00% | — (0/0) / — (0/0) | 18,446,285.817 / 1.881 |

Reacquisition shows mean frames for recovered gaps, with recovered/eligible counts. Unrecovered gaps are censored and excluded from that mean.

## Layer-B precision on V2

Seeds 9000–9009 per family. Position comparison uses posteriors on common tracked samples. M1 uses all common post-init predictions. The FP32 prior uses the CV transition in FP32.

| Family | Post. max (px) | Post. RMS (px) | M1 FP32 (px) | M1 FP64 (px) | ΔM1 (px) |
| --- | ---: | ---: | ---: | ---: | ---: |
| figure_8 | 0.00004327 | 0.00001498 | 9.97625367 | 9.97625370 | -0.00000003 |
| stop_and_go | 0.00007818 | 0.00002099 | 7.71423179 | 7.71423023 | +0.00000156 |
| ellipse | 0.00004276 | 0.00001449 | 7.78409026 | 7.78409033 | -0.00000007 |
| sharp_turns | 0.00007233 | 0.00001835 | 9.73566482 | 9.73566463 | +0.00000019 |
| heavy_tailed_noise | 0.00004563 | 0.00001715 | 6.57414986 | 6.57414962 | +0.00000024 |
| random_packet_loss | 0.00006718 | 0.00001822 | 7.53571916 | 7.53571852 | +0.00000064 |
| long_occlusion | 0.00130791 | 0.00028987 | 64.55211816 | 64.55203639 | +0.00008177 |
| outlier_during_reacquisition | 0.00037342 | 0.00005865 | 32.88695052 | 32.88695014 | +0.00000038 |
| negative_large_coordinates | 0.09618445 | 0.02819529 | 8.00232751 | 8.00275718 | -0.00042967 |

Pooled FP32 posterior position difference is **0.00939961 px RMS**, maximum **0.09618445 px**. Pooled M1 is 25.22720981 px FP32 and 25.22720156 px FP64 (difference +0.00000825 px).

Registered full input hash `5b7d28c4a2a0c98b788657355a1ac1c002844a491581c8f7b21f12e2f9442413` matched. The scored 100-seed prefix has SHA-256 `801910a9207b1e282ec25ddf8b69ac380bdecaaaadfa5fe7c3ba9c58a2dedb7a`.
