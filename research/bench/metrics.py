"""Score paired causal tracks according to the registered benchmark."""
import numpy as np


POSITION = (0, 2)
VELOCITY = (1, 3)
NIS_BOUNDS = -2 * np.log1p(-np.array([0.025, 0.975]))
RESAMPLES = 2000
BOOTSTRAP_SEED = 20261204


def scoring_masks(measurements):
    valid = np.isfinite(measurements).all(axis=-1)
    tracked = np.logical_or.accumulate(valid, axis=-1)
    after_init = np.column_stack((np.zeros(len(valid), dtype=bool), tracked[:, :-1]))
    return valid, tracked, after_init


def squared_error(estimate, truth):
    return np.sum((estimate - truth) ** 2, axis=-1)


def rmse(squared, mask):
    return float(np.sqrt(squared[mask].mean())) if mask.any() else None


def tail(squared, mask):
    errors = np.sqrt(squared[mask])
    if not errors.size:
        return {"max": None, "p95": None, "p99": None}
    return {"max": float(errors.max()), "p95": float(np.quantile(errors, 0.95)),
            "p99": float(np.quantile(errors, 0.99))}


def rate(events, count):
    return events / count if count else None


def gap_metrics(posterior_squared, occluded, tracked, sigma):
    growth, reacquisition = [], []
    gaps, censored = 0, 0
    for error, missing, established in zip(np.sqrt(posterior_squared), occluded, tracked):
        edges = np.flatnonzero(np.diff(np.r_[False, missing, False]))
        for gap, (start, stop) in enumerate(edges.reshape(-1, 2)):
            if start == 0 or not established[start - 1]:
                continue
            gaps += 1
            growth.append(float(error[stop - 1] - error[start - 1]))
            next_gap = edges[2 * (gap + 1)] if 2 * (gap + 1) < edges.size else len(error)
            recovered = error[stop:next_gap] < 2 * sigma
            success = np.flatnonzero(recovered[:-2] & recovered[1:-1] & recovered[2:])
            if success.size:
                reacquisition.append(int(success[0] + 3))
            else:
                censored += 1
    return ({"gaps": gaps, "mean_growth_px": float(np.mean(growth)) if growth else None,
             "growth_px_per_gap": growth},
            {"gaps": gaps, "recovered": len(reacquisition), "censored": censored,
             "mean_samples": float(np.mean(reacquisition)) if reacquisition else None,
             "median_samples": float(np.median(reacquisition)) if reacquisition else None,
             "samples_per_recovered_gap": reacquisition})


def evaluate(tracks, result, params):
    measurements = np.stack([track.measurements for track in tracks])
    truth = np.stack([track.position for track in tracks])
    velocity = np.stack([track.velocity for track in tracks])
    outlier = np.stack([track.outlier for track in tracks])
    occluded = np.stack([track.occluded for track in tracks])
    valid, tracked, after_init = scoring_masks(measurements)
    valid_tracked = valid & tracked
    post = result["x_post"]
    posterior_squared = squared_error(post[..., POSITION], truth)
    prior_squared = squared_error(result["x_prior"][..., POSITION], truth)
    if not np.isfinite(posterior_squared[tracked]).all() or not np.isfinite(prior_squared[after_init]).all():
        raise ValueError("nonfinite scored filter output")
    reports = {
        "M1": rmse(prior_squared, after_init),
        "M2": rmse(posterior_squared, valid_tracked),
        "M3": {},
        "M5": {"M1": tail(prior_squared, after_init), "M2": tail(posterior_squared, valid_tracked)},
        "samples": {"M1": int(after_init.sum()), "M2": int(valid_tracked.sum())},
    }
    for horizon in (5, 10):
        forecast = post[:, :-horizon, POSITION] + (horizon * params["DT"]) * post[:, :-horizon, VELOCITY]
        origins = tracked[:, :-horizon]
        reports["M3"][str(horizon)] = rmse(squared_error(forecast, truth[:, horizon:]), origins)
        reports["samples"][f"M3_h{horizon}"] = int(origins.sum())
    m4, reacquisition = gap_metrics(posterior_squared, occluded, tracked, np.sqrt(params["R"]))
    missing = occluded & tracked
    reports["M4"] = {"rmse_px": rmse(posterior_squared, missing), "samples": int(missing.sum()), **m4}
    reports["reacquisition"] = reacquisition

    exceedance = (prior_squared > 100**2) & after_init
    diverged = int(np.any(np.lib.stride_tricks.sliding_window_view(exceedance, 10, axis=1).all(axis=-1),
                          axis=1).sum()) if exceedance.shape[1] >= 10 else 0
    reports["M6"] = {"rate": rate(diverged, len(tracks)), "diverged": diverged, "runs": len(tracks)}
    visible_outlier = outlier & valid_tracked
    inlier = ~outlier & valid_tracked
    gated = result["gated"]
    rejected_true = int((visible_outlier & gated).sum())
    rejected_false = int((inlier & gated).sum())
    reports["M7"] = {"true_rejection_rate": rate(rejected_true, int(visible_outlier.sum())),
                     "false_rejection_rate": rate(rejected_false, int(inlier.sum())),
                     "outliers": int(visible_outlier.sum()), "inliers": int(inlier.sum()),
                     "rejected_outliers": rejected_true, "rejected_inliers": rejected_false}
    distances = result["nis"]
    observed = distances[valid_tracked & np.isfinite(distances)]
    outside = int(((observed < NIS_BOUNDS[0]) | (observed > NIS_BOUNDS[1])).sum())
    reports["M8"] = {"mean_nis": float(observed.mean()) if observed.size else None,
                     "outside_95_rate": rate(outside, observed.size), "samples": int(observed.size)}
    velocity_mask = tracked & np.isfinite(velocity).all(axis=-1)
    reports["M9"] = rmse(squared_error(post[..., VELOCITY], velocity), velocity_mask)
    reports["samples"]["M9"] = int(velocity_mask.sum())
    reports["M1_minus_M2"] = (reports["M1"] - reports["M2"]
                              if reports["M1"] is not None and reports["M2"] is not None else None)

    # A common timestamp subset separates the causal gap from the scoring-mask difference.
    matched = after_init & valid
    before, after = rmse(prior_squared, matched), rmse(posterior_squared, matched)
    reports["matched_valid_post_init"] = {
        "prediction_rmse_px": before, "filtered_rmse_px": after, "samples": int(matched.sum()),
        "gap_px": before - after if before is not None else None,
    }
    paired = {"squared_sum": np.where(after_init, prior_squared, 0).sum(axis=1),
              "samples": after_init.sum(axis=1)}
    return reports, paired


def ratio(numerator, denominator):
    if denominator <= 0:
        raise ValueError("a ratio requires a positive baseline RMSE")
    return numerator / denominator


def paired_bootstrap(by_scenario, resamples=RESAMPLES, seed=BOOTSTRAP_SEED):
    """Resample whole paired tracks independently within each scenario."""
    if resamples < RESAMPLES:
        raise ValueError("at least 2000 bootstrap resamples are required")
    rng = np.random.default_rng(seed)
    scenarios, point_ratios, replicated_ratios = {}, [], []
    for name, (baseline, candidate) in by_scenario.items():
        size = len(baseline["samples"])
        if size == 0 or not np.array_equal(baseline["samples"], candidate["samples"]):
            raise ValueError(f"unpaired M1 tracks for {name}")
        draws = rng.integers(0, size, size=(resamples, size))
        a = baseline["squared_sum"]
        b = candidate["squared_sum"]
        if a.sum() <= 0 or np.any(a[draws].sum(axis=1) <= 0):
            raise ValueError(f"bootstrap has zero baseline error for {name}")
        point = float(np.sqrt(b.sum() / a.sum()))
        replicates = np.sqrt(b[draws].sum(axis=1) / a[draws].sum(axis=1))
        scenarios[name] = {"ratio": point, "ci95": np.quantile(replicates, [0.025, 0.975]).tolist()}
        point_ratios.append(point)
        replicated_ratios.append(replicates)
    # A zero candidate ratio contributes a zero geometric mean.
    with np.errstate(divide="ignore"):
        score = float(np.exp(np.mean(np.log(point_ratios))))
        replicates = np.exp(np.mean(np.log(replicated_ratios), axis=0))
    return {"resamples": resamples, "seed": seed, "per_scenario": scenarios, "score": score,
            "score_ci95": np.quantile(replicates, [0.025, 0.975]).tolist()}
