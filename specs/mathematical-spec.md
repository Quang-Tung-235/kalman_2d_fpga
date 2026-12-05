# Mathematical specification — active V2 (as-is, reverse-engineered 2026-12-04)

Sources: `kalman_2d_fpga/rtl/core/kalman_core.v`, `scripts/kalman_ref.py` (`kalman_hw_f32`, bit-exact FP32), `scripts/kf_model_v2.py` (`kalman_f64_v2`, float64), `results/v2/params_v2.json`. Design notes: `kalman_2d_fpga/docs/V2_SPEC.md`, `docs/RTL_V2_NOTES.md`.

## MATH-001 State and model
- State x = [x, vx, y, vy]ᵀ, pixel units, sample period DT = 1 frame. Measurement z = [zx, zy]ᵀ, H = [[1,0,0,0],[0,0,1,0]].
- F = blockdiag(A, A), A = [[1, DT],[0, 1]] (constant velocity). No control input (B·u = 0).
- Q = blockdiag(Qa, Qa), Qa = [[Q_PP, Q_PV],[Q_PV, Q_VV]] = q·[[DT⁴/4, DT³/2],[DT³/2, DT²]] (DWNA), q = 0.75.
- R = R_DIAG·I₂ = 50·I₂ (σ ≈ 7.07 px/axis).
- The axes are decoupled: P stays block-diagonal and both 2×2 blocks are **identical** (same init, same Q, same R, same update decision). RTL still computes full 4×4 products. The float64 model exploits the shared block.

## MATH-002 Track initialization (ALG-001)
First valid measurement z₀: x̂ = [zx, 0, zy, 0], P = diag(R, PV0, R, PV0), PV0 = 62.5; no predict at that sample. Before any track exists the output is 0 (`pre_track`, excluded from scoring).

## MATH-003 Predict
x̂⁻ = F x̂, P⁻ = F P Fᵀ + Q.  Missing measurement ⇒ x̂ = x̂⁻, P = P⁻ (rej_cnt unchanged).

## MATH-004 Update
e = z − H x̂⁻; S = H P⁻ Hᵀ + R = diag(P⁻₀₀+R, P⁻₂₂+R) (diagonal, so S⁻¹ = diag(1/S00, 1/S11));
d² = ex²/S00 + ey²/S11 (Mahalanobis NIS, χ²₂ under the model).
Gate (ALG-002): if GATE∉{0,+inf}, d² > GATE (=75) and rej_cnt < MAX_REJ (=2) ⇒ reject: x̂ = x̂⁻, P = P⁻, rej_cnt += 1, gated = 1.
Else K = P⁻Hᵀ S⁻¹, x̂ = x̂⁻ + K e, **P = P⁻ − (K H) P⁻** (standard form, not Joseph), rej_cnt = 0.

## MATH-005 Outputs and what they mean
The core outputs the **filtered** estimate x̂(k|k) after consuming z(k). The one-step **prediction** of z(k+1) made at time k is H F x̂(k|k) (not computed by the core; trivially derivable). For benchmarking, prediction metrics are computed from x̂(k|k) by F^h propagation (`specs/benchmark-spec.md`).

## MATH-006 Validity of a measurement (rev2, RTL-001/002/003, EXP-0003)
- A sample is valid iff `meas_valid==1` AND zx, zy are both finite (exponent ≠ 0xFF), checked at the **core boundary** (`kalman_core.v`, `sample_valid`). This covers UART and JTAG ingress. The parser sentinel (zx = NaN means missing) is unchanged. An invalid sample = missing: prediction only, no track init, rej_cnt held, gated = 0.
- If d² is non-finite on a valid sample, the update is skipped (x̂ = x̂⁻, P = P⁻), gated = 1, rej_cnt unchanged.
- rej_cnt is 16-bit and saturates at min(MAX_REJ, 65535).
- `kalman_ref.kalman_hw_f32` and `kf_model_v2` agree on this rule. History: the pre-fix behaviour (zy = NaN/Inf caused permanent NaN state) is recorded in `verification/rtl-audit/` (ISSUE-001).

## MATH-007 Arithmetic (Layer B)
IEEE-754 binary32 format, add/mul/div units in `rtl/core/fp32_*.v`, round-to-nearest-even on the tested domain (480,576 vectors, 0 mismatches vs numpy float32). The NaN/Inf/denormal contract is **not yet specified** (TASK-0002 establishes it).

## Assumptions (provisional, owner to confirm)
- A-1: the target is a single object tracked in camera pixels at 30–60 frames/s (V2_SPEC mentions a camera). DT = 1 frame.
- A-2: measurement noise ≈ isotropic Gaussian σ≈7 px with occasional gross outliers (≈150 px) and dropouts.
- A-3: the required prediction horizon is unknown. Provisional: h = 1 (primary) and h = 5, 10 (secondary).
