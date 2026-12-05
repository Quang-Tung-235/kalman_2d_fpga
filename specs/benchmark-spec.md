# Benchmark specification (pre-registered 2026-12-04, before any candidate is evaluated)

Changing anything in this file after candidate results are seen requires a decision-log entry (ADR) that states why.

## Data splits (TEST-xxx)
- **DEV**: the scenario generators of `scripts/gen_vectors.py` (tc02–tc11) with fixed vectors + MC seeds 0–999. These may be used for tuning.
- **VALID**: the same generators, seeds 5000–5999. Used for go/no-go of a candidate during development.
- **HELD-OUT**: *new* trajectory families not used by V2 tuning (figure-8, stop-and-go, ellipse, sharp-turn sequences, heavy-tailed noise, random packet loss, long occlusion, outlier during reacquisition, negative/large coordinates), seeds 9000–9999. These are only for the final acceptance decision. Each run is logged in `research/heldout-access.log`.
- Paired comparison: every filter sees identical truth and noise realizations.

## Metrics (PRED-/ROB-xxx)
Error e(k) = ‖p̂(k) − p_true(k)‖₂ in px. Scored samples: from the track-init sample on (pre_track excluded), for all filters alike.
- **M1 (primary, PRED-001): one-step prediction RMSE.** p̂(k|k−1) = H F x̂(k−1|k−1), compared with truth at k, scored on all k after init (including occluded k).
- M2 filtered RMSE: H x̂(k|k) on samples with a valid measurement.
- M3 h-step prediction RMSE, h ∈ {5, 10}: H Fʰ x̂(k|k) vs truth(k+h).
- M4 occlusion RMSE: filtered output during measurement gaps; plus error growth per gap.
- M5 tail: max, P95, P99 of e for M1 and M2.
- M6 divergence rate: fraction of runs with e > 100 px for ≥ 10 consecutive samples.
- M7 outlier handling: true-outlier rejection rate, false rejection rate (rejections of inliers).
- M8 consistency: mean NIS (expected 2 for χ²₂) and the fraction outside the 95 % two-sided band, reported but not used for selection.
- M9 velocity RMSE (where truth velocity exists).
- Reacquisition time: samples after a gap until e < 2σ for 3 consecutive samples.

## Selection rule (fixed now)
- Per scenario, ratio r_s = M1(candidate)/M1(baseline) on the same runs. Score = geometric mean of r_s over scenarios, equal weights.
- **Meaningful improvement:** score ≤ 0.97 (≥ 3 % better) **and** the 95 % paired-bootstrap CI upper bound of the score < 1.00, with N ≥ 100 MC runs per scenario.
- **Regression tolerance:** for every scenario, r_s(M1) ≤ 1.05 and r_s(M2) ≤ 1.05; M6 not higher than baseline; M5 P99 ratio ≤ 1.10. Any violation means REJECT or an explicit owner decision.
- Hardware constraints (FPGA-xxx): no new FP32 divider; Fmax ≥ 50 MHz (to be verified in Quartus on Windows); added cycles/sample ≤ +30 %; core latency is far below the UART frame time anyway (2.6 µs vs 3.9 ms round trip).

## Revision log
- 2026-12-04 (ADR-005): the HELD-OUT families (seeds 9000–9099) were used once for the final evaluation EXP-0007. Under constitution rule 10 they are now **DEV-2** (they may be used for development). Any future acceptance needs a **new HELD-OUT-2** set: new families and/or seeds ≥ 20000, generated and hashed before any candidate is tuned.
