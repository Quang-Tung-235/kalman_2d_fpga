# Causal prediction benchmark

Run from the repository root with the project virtual environment. NumPy is the only runtime dependency. The two baseline presets are `PARAMS_V1` for BASELINE-A and the checked-in `params_v2.json` for BASELINE-B. Both run in float64 through the existing tuner model and an independent full-matrix implementation. [Benchmark specification](../../specs/benchmark-spec.md) · [Mathematical specification](../../specs/mathematical-spec.md)

```bash
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python research/bench/cross_check.py
.venv/bin/python research/bench/run_bench.py --filters v1,v2 --split dev --n 100 --out research/experiments/EXP-0001/dev
.venv/bin/python research/bench/run_bench.py --filters v1,v2 --split valid --n 100 --out research/experiments/EXP-0001/valid
.venv/bin/python research/bench/scenarios.py --held-out-manifest research/experiments/EXP-0001/held-out.json
```

The runner writes `dataset.json`, `metrics.json`, and `summary.md`. Dataset metadata records the ordered seed list, aggregate and per-scenario hashes, NumPy version, and exact V2 parameter file hash. DEV also records the fixed-vector file hashes and separate fixed-vector metrics. `cross_check.py --out PATH` adds per-scenario cross-check results and a causal measurement prefix for any discrepancy. [Executed experiment](../experiments/EXP-0001/)

## Inputs and filter state

- DEV takes the first `n` seeds from 0–999 and VALID from 5000–5999 for each of the ten scenarios. Both reuse `gen_vectors.scenario`, including deterministic occlusion and spike schedules where defined. The original generator samples the tc11 trajectory, dropouts, and outliers by seed. Fixed DEV vectors come from the checked-in FP32 hex bytes and are verified against the generator before scoring. Fixed tracks have separate metrics and are excluded from MC comparison and bootstrap. Velocity truth is the exact one-frame displacement, undefined at frame 0, in pixels per frame for the registered `DT=1`.
- HELD-OUT uses seeds 9000–9999 in nine reserved families. The manifest command generates and hashes inputs only, without invoking a filter or computing a performance metric. No HELD-OUT split is available in `run_bench.py`. The manifest includes both the per-family and aggregate hashes. A hash covers scenario and seed, field sizes and dtypes, full truth and measurements in little-endian binary, canonical NaNs, and both masks.
- Filters receive only the causal measurement stream and parameters. Scoring receives truth and annotations separately. The full-matrix reference uses explicit `F` and `Q` (4×4), `H` (2×4) and `R` (2×2), with a solve for the innovation and gain. `run(meas, params, joseph=False)` returns the six arrays in the task specification. With `joseph=True` it updates covariance using `(I−KH)P⁻(I−KH)ᵀ + KRKᵀ`. A measurement requires two finite coordinates. V1 uses the legacy initial zero state and `PV0·I`. The existing tuner's V1 mode uses an X-NaN sentinel; this is equivalent on the registered data, where missing coordinates occur as pairs of NaNs.
- `x_prior[k]` is generated from `x_post[k-1]` with `F`, and starts at zero. V2 initializes its posterior at the first valid pair. The tuner is run through its existing batched function, checked against its public scalar API. Tuner NIS is recovered from its own causal prior and a scalar covariance replay driven by its recorded gate decisions. The full-matrix reference computes NIS directly from its innovation covariance.

## Scored samples

Both baselines use the same scoring mask per track. The first finite pair defines the common initialization timestamp, and all earlier samples are excluded. Population RMSE pools squared errors across eligible samples and tracks before taking the square root. Error is Euclidean, in pixels unless stated otherwise. A metric with no eligible samples is JSON `null`.

| Metric | Samples and calculation |
| --- | --- |
| M1 | Compare the prediction made at the previous timestamp with truth, starting one frame after initialization. Include occlusions and rejected measurements. |
| M2 | Compare the posterior with truth, starting at initialization, on finite measurement pairs. Include finite outliers and gated samples. |
| M3 | Forecast using the posterior and `F^h` for h=5 and h=10. The origin must be at or after initialization and the target timestamp must exist. Both can be occluded. |
| M4 | Posterior RMSE on occluded timestamps after initialization. Per-gap growth is posterior error on the last occluded frame minus error immediately before the gap. |
| M5 | Max, P95 and P99 Euclidean errors on the respective M1 and M2 samples, using NumPy's linear quantiles. |
| M6 | Fraction of runs with M1 error strictly above 100 px for at least ten consecutive scored frames. |
| M7 | True and false rejection rates on valid pairs from initialization. Denominators are all labelled visible outliers and inliers respectively, including the initialization pair. |
| M8 | Mean and fraction outside the two-sided 95% chi-square band with two degrees of freedom. Score only finite NIS computed at a valid tracked sample, including the pre-rejection NIS for gated samples. V2 has no NIS at initialization. V1 has an innovation there because of its fixed prior. |
| M9 | Posterior velocity RMSE, in px/frame, from initialization where displacement truth exists, including occluded frames. |
| Reacquisition | For gaps beginning after initialization, count frames from the first post-gap measurement through the third consecutive posterior error strictly below `2√R`. The three frames must precede the next gap or end of track. Report unrecovered/censored gaps separately and summarize only recovered times. |

Each scenario reports M1 minus M2 as well as the same difference on matched valid post-init timestamps. The first gap includes the effect of different scoring populations. The matched gap holds the sample set constant and isolates the effect of assimilating the current measurement.

The paired bootstrap resamples whole tracks with replacement, using identical indices for V1 and V2 within a scenario, and independent draws between scenarios. Every replicate pools M1 squared errors within each scenario, forms the V2/V1 RMSE ratio, and takes an equally weighted geometric mean across scenarios. The harness reports percentile 95% intervals from 2,000 replicates (PCG64 seed 20261204). It applies the spec's tolerances to M1 and M2, the P99 tails for both, and the M6 run fraction. [Scoring code](metrics.py)
