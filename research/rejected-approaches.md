# Rejected approaches (do not retry without new evidence)

| EXP | Approach | VALID M1 score vs V2 | Why rejected |
|---|---|---|---|
| EXP-0004 (H0) | Re-tune q/PV0/GATE/MAX_REJ for M1 | 0.9988 [0.9983, 0.9993] | Below the 3 % threshold. V2 parameters are already near-optimal for M1 (flat optimum). |
| EXP-0005 (H1) | Two-point velocity initialisation | 1.050 [1.037, 1.066] | Worse in 9–10/10 scenarios. The (z₂−z₁) velocity has variance 2R = 100 ≫ PV0. |
| EXP-0006 (H2) | NIS-triggered Q inflation (α=4, τ=6) | 0.9979 [0.9971, 0.9987] | Below the 3 % threshold; small losses on tc06/08/09/10/11. Fading memory NOT_RUN. |
| H4 (EXP-0002) | Joseph covariance update | n/a | No measurable FP32 problem: min eigenvalue 1.41, asymmetry ≤ 7.6e-6 over 21k samples. |
