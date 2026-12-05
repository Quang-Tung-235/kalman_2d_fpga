# Research hypotheses (prioritised backlog)

Order = expected value / cost. Each one becomes an EXP once the benchmark (EXP-0001) exists. All are **unverified** until measured.

| ID | Hypothesis | Why | HW cost | Priority |
|---|---|---|---|---|
| H0 | The V2 parameters (q, PV0, GATE, MAX_REJ) were chosen for **filtered** RMSE; re-tuning on DEV for the **one-step prediction** objective M1 lowers M1 by ≥ 3 % without breaking the regression tolerances. | Objective mismatch (ISSUE-006). | 0 (parameters only) | 1 |
| H1 | Two-point initialisation (velocity from the first two valid measurements, P from the propagated covariance) reduces the start transient in M1/M5. | V2 starts with v = 0 and PV0 = 62.5. | small (FSM state, 1 sub) | 2 |
| H2 | Innovation-driven adaptive Q (inflate Q by α when NIS > τ, with bounded α) improves M1 on manoeuvres (zigzag, turn, accel) with ≤ 5 % loss on CV. | A fixed q trades CV smoothness against manoeuvre lag. | small (1 compare, 1 mul of Q) | 3 |
| H3 | A robust measurement-validity rule (both coordinates finite) removes the NaN-poisoning risk at zero accuracy cost. | ISSUE-001. | trivial | correctness fix (not an accuracy experiment) |
| H4 | The FP32 standard covariance update is numerically adequate (Joseph form is not needed). | Joseph costs ~2 extra 4×4 products. | high if needed | measured in TASK-0002 §5 |
| H5 | A CV/CT IMM or CA model lowers M1 on turns and turn+occlusion (tc08 max 44 px). | Model-limited extrapolation. | high (state dim / 2 filters) | 5 (only if H0–H2 leave a large gap) |
| H6 | Gate-aware re-initialisation (re-init when MAX_REJ is exhausted repeatedly, or when the first measurement is an outlier) improves reacquisition and outlier-at-start. | Known V2 limitation. | small | 4 |
