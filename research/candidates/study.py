"""DEV-only selection and frozen VALID evaluation for H0, H1 and H2."""
import argparse
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/bench"))
from scenarios import CASES, add_to_digest, monte_carlo
from metrics import evaluate, scoring_masks
from run_bench import compare_scenarios, tuner_outputs
from kf_model_v2 import PARAMS_PATH, _filter, load_params_v2
from filters import run

EXPERIMENTS = ROOT / "research/experiments"
EXP = {key: EXPERIMENTS / f"EXP-000{number}" for key, number in (("h0", 4), ("h1", 5), ("h2", 6))}
V2 = load_params_v2()
PARAMETERS = ("q", "PV0", "GATE", "MAX_REJ")
BASE = dict(q=V2["Q_VV"] / V2["DT"]**2, PV0=V2["PV0"], GATE=V2["GATE"], MAX_REJ=V2["MAX_REJ"])
DEV_SEEDS = range(100)
COARSE_SEEDS = range(24)
VALID_SEEDS = range(5000, 5100)
FACTORS = (0.75, 0.875, 1., 1.125, 1.25)


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def config(settings, *, init=False, alpha=1., tau=None):
    return {"settings": dict(settings), "two_point": init, "alpha": alpha, "tau": tau}


def parameters(settings):
    dt = V2["DT"]
    q = settings["q"]
    return {**V2, "PV0": settings["PV0"], "GATE": settings["GATE"], "MAX_REJ": settings["MAX_REJ"],
            "Q_PP": q * dt**4 / 4, "Q_PV": q * dt**3 / 2, "Q_VV": q * dt**2}


def rounded(cfg):
    settings = cfg["settings"]
    return {**cfg, "settings": {key: (int(value) if key == "MAX_REJ" else float(np.float32(value)))
                                for key, value in settings.items()}}


def collection(split, seeds):
    total = hashlib.sha256()
    data = {}
    for name in CASES:
        tracks = [monte_carlo(name, seed, split) for seed in seeds]
        for seed, track in zip(seeds, tracks):
            add_to_digest(total, name, seed, track)
        measured = np.stack([track.measurements for track in tracks]).astype(np.float64)
        truth = np.stack([track.position for track in tracks])
        data[name] = tracks, measured, truth, scoring_masks(measured)[2]
    return data, {"split": split, "seeds": list(seeds), "dataset_sha256": total.hexdigest(),
                  "numpy": np.__version__}


def predict(configured, measurements):
    params = parameters(configured["settings"])
    if configured["two_point"] or configured["tau"] is not None:
        return run(measurements, params, two_point_init=configured["two_point"],
                   alpha=configured["alpha"],
                   tau=configured["tau"] if configured["tau"] is not None else np.inf)
    return tuner_outputs(measurements, params)


def one_step_mse(prior, truth, mask):
    squared = np.sum((prior[..., (0, 2)] - truth)**2, axis=-1)
    return np.where(mask, squared, 0.).sum(axis=(-2, -1)) / mask.sum()


def fixed_mse_many(settings, measurements, truth, mask):
    """Vectorize V2 parameter trials with its existing batched implementation."""
    trials = [parameters(item) for item in settings]
    mse = []
    for start in range(0, len(trials), 24):
        subset = trials[start:start + 24]
        params = {key: np.array([trial[key] for trial in subset])[:, None] for key in V2}
        states, _ = _filter(measurements, params)
        prior = states[:, :, :-1].copy()
        prior[..., ::2] += V2["DT"] * prior[..., 1::2]
        mse.extend(one_step_mse(prior, truth[:, 1:], mask[:, 1:]))
    return np.asarray(mse)


def scan_fixed(settings, dataset):
    relative = []
    for _, measured, truth, mask in dataset.values():
        mse = fixed_mse_many([BASE, *settings], measured, truth, mask)
        relative.append(mse[1:] / mse[0])
    scores = np.exp(np.log(relative).mean(axis=0) / 2)
    return sorted(({"settings": trial, "score": float(score)} for trial, score in zip(settings, scores)),
                  key=lambda row: row["score"])


def fast_scores(configs, dataset, baseline_mse=None):
    if baseline_mse is None:
        baseline_mse = [one_step_mse(predict(config(BASE), measured)["x_prior"], truth, mask)
                        for _, measured, truth, mask in dataset.values()]
    scores = {}
    for name, selected in configs.items():
        ratios = [np.sqrt(one_step_mse(predict(selected, measured)["x_prior"], truth, mask) / base)
                  for (_, measured, truth, mask), base in zip(dataset.values(), baseline_mse)]
        scores[name] = float(np.exp(np.mean(np.log(ratios))))
    return scores


def settings_grid(values):
    return [dict(zip(PARAMETERS, combo)) for combo in product(*values)]


def tune_h0(coarse, dev):
    grid = settings_grid(((.25, .5, .75, 1.25, 2., 3.), (30., 62.5, 100., 160.),
                          (16., 32., 50., 75., 110., 160.), (0, 1, 2, 4)))
    first = scan_fixed(grid, coarse)
    print(f"H0 coarse {len(grid)} configurations: {first[0]}", flush=True)
    local = {}
    for winner in first[:3]:
        p = winner["settings"]
        values = [tuple(p[key] * f for f in (.75, 1., 1.25)) for key in PARAMETERS[:-1]]
        values.append(tuple(range(max(0, p["MAX_REJ"] - 1), p["MAX_REJ"] + 2)))
        for settings in settings_grid(values):
            local[tuple(settings.values())] = settings
    second = scan_fixed(list(local.values()), coarse)
    finalists = {tuple(row["settings"].values()): row["settings"] for row in first[:12] + second[:12]}
    final = scan_fixed(list(finalists.values()), dev)
    center = final[0]["settings"]
    fine_factors = (.875, .9375, 1., 1.0625, 1.125)
    fine_values = [tuple(center[key] * f for f in fine_factors) for key in PARAMETERS[:-1]]
    fine = scan_fixed(settings_grid([*fine_values, (center["MAX_REJ"],)]), dev)
    best = config(fine[0]["settings"])
    frozen = rounded(best)
    # Check that the scoring-only vectorized sweep and regular scoring input agree.
    verified = fast_scores({"raw": best, "rounded": frozen}, dev)
    np.testing.assert_allclose(verified["raw"], fine[0]["score"], rtol=0, atol=1e-13)
    rounded_params = parameters(frozen["settings"])
    stored = {key: float(np.float32(rounded_params[key])) for key in ("Q_PP", "Q_PV", "Q_VV")}
    assert all(stored[key] == rounded_params[key] for key in stored)
    return frozen, {"coarse_grid": first, "local_grid": second, "rescreen": final,
                    "fine_dev_grid": fine, "unrounded": best,
                    "rounding_dev_scores": verified, "stored_q_coefficients": stored}


def neighbourhood(value, key):
    if key != "MAX_REJ":
        return [(factor, value * factor) for factor in FACTORS]
    values = sorted({int(np.floor(value*.75)), int(value), int(np.ceil(value*1.25))})
    if len(values) == 1:
        values.append(int(value) + 1)
    return [(v / value if value else None, v) for v in values]


def sensitivity(configured, dataset):
    variations = {}
    settings = configured["settings"]
    keys = list(PARAMETERS) + (["alpha", "tau"] if configured["tau"] is not None else [])
    report = {}
    for key in keys:
        center = settings[key] if key in settings else configured[key]
        report[key] = []
        for factor, value in neighbourhood(center, key):
            if key in settings:
                variant = {**configured, "settings": {**settings, key: value}}
            else:
                variant = {**configured, key: value}
            tag = f"{key}/{value}"
            variations[tag] = variant
            report[key].append({"factor": factor, "value": value, "score_key": tag})
    scores = fast_scores(variations, dataset)
    for rows in report.values():
        for row in rows:
            row["score"] = scores[row.pop("score_key")]
    return report


def train():
    coarse, coarse_manifest = collection("dev", COARSE_SEEDS)
    dev, dev_manifest = collection("dev", DEV_SEEDS)
    h0, search = tune_h0(coarse, dev)
    h1 = {"h1_v2": config(BASE, init=True), "h1_h0": config(h0["settings"], init=True)}
    bases = {"h0": h0, **h1}
    rankings = fast_scores(bases, dev)
    top = min(rankings, key=rankings.get)
    h2 = {f"h2_a{a}_t{t}": {**bases[top], "alpha": a, "tau": t}
          for a, t in product((2, 4, 8), (6, 9.2, 13.8))}
    h2_scores = fast_scores(h2, dev)
    chosen = min(h2_scores, key=h2_scores.get)
    print(f"DEV base scores={rankings}, H2 base={top}, H2 chosen={chosen}, scores={h2_scores}", flush=True)
    stages = {"h0": ({"h0": h0}, rankings["h0"], "h0"),
              "h1": (h1, {key: rankings[key] for key in h1}, min(h1, key=rankings.get)),
              "h2": (h2, h2_scores, chosen)}
    for key, (configs, scores, selected) in stages.items():
        locations = EXP[key]
        write(locations / "config.json", {"candidate": key, "chosen_on": "dev", "selected": selected,
                                         "variants": configs, "v2_param_sha256": hashlib.sha256(PARAMS_PATH.read_bytes()).hexdigest(),
                                         **({"h2_base": top} if key == "h2" else {})})
        write(locations / "dev.json", {"data": dev_manifest, "selected": selected, "scores": scores,
                                      "sensitivity": {name: sensitivity(configs[name], dev) for name in
                                                      (configs if key == "h1" else [selected])},
                                      **({"coarse_data": coarse_manifest, "search": search} if key == "h0" else {})})
        print(f"{key}: froze {selected} on DEV", flush=True)


def assess(configs, dataset, baseline):
    assessments = {}
    for variant, selected in configs.items():
        per_case, paired = {}, {}
        for name, (tracks, measured, _, _) in dataset.items():
            v2, a = baseline[name]
            candidate, b = evaluate(tracks, predict(selected, measured), parameters(selected["settings"]))
            per_case[name] = {"v1": v2, "v2": candidate}
            paired[name] = (a, b)
        # Adapter keys serve the harness; recorded labels below reflect the actual comparison.
        comparison = compare_scenarios(per_case, paired, VALID_SEEDS)
        losing = {}
        for name, results in per_case.items():
            v2, cand = results["v1"], results["v2"]
            row = comparison["per_scenario"][name]
            row["M3"] = {h: {"v2_baseline": v2["M3"][h], "candidate": cand["M3"][h],
                             "ratio": cand["M3"][h] / v2["M3"][h]} for h in ("5", "10")}
            row["M6"] = {"v2_baseline": v2["M6"]["rate"], "candidate": cand["M6"]["rate"]}
            row["passes"] = {"M1": row["M1"] <= 1.05, "M2": row["M2"] <= 1.05,
                             "M5_M1_p99": row["M5_M1_p99"] <= 1.10,
                             "M5_M2_p99": row["M5_M2_p99"] <= 1.10,
                             "M6": cand["M6"]["rate"] <= v2["M6"]["rate"]}
            losses = [label for label in ("M1", "M2", "M5_M1_p99", "M5_M2_p99") if row[label] > 1]
            losses.extend(f"M3_h{h}" for h, result in row["M3"].items() if result["ratio"] > 1)
            if cand["M6"]["rate"] > v2["M6"]["rate"]:
                losses.append("M6")
            if losses:
                losing[name] = losses
        comparison["losing_scenarios"] = losing
        comparison["regression_pass"] = not comparison["regression_violations"]
        comparison["recommend_go"] = comparison["meaningful_improvement"] and comparison["regression_pass"]
        assessments[variant] = {"config": selected, "comparison": comparison,
                                "metrics": {name: {"v2_baseline": results["v1"], "candidate": results["v2"]}
                                            for name, results in per_case.items()}}
        print(variant, comparison["score"], comparison["score_ci95"], "regressions",
              comparison["regression_violations"], flush=True)
    return assessments


def summary(stage, configs, assessments):
    text = [f"# {stage.upper()} — VALID vs V2", "",
            f"DEV selection **{configs['selected']}**. 100 paired seeds per scenario, 2,000 bootstrap draws.", "",
            "M3 columns give candidate RMSE in px with candidate/V2 ratio in parentheses. "
            "M5 columns give candidate/V2 P99 ratios. A dash in the last column indicates all five tolerances passed.", ""]
    for name, candidate in assessments.items():
        comp = candidate["comparison"]
        low, high = comp["score_ci95"]
        text += [f"## {name}", "",
                 f"M1 geometric mean **{comp['score']:.6f}** (95% CI {low:.6f}–{high:.6f}). "
                 f"Meaningful improvement **{'PASS' if comp['meaningful_improvement'] else 'FAIL'}**. "
                 f"Regression **{'PASS' if comp['regression_pass'] else 'FAIL'}**.", "",
                 "| Scenario | r(M1) | r(M2) | M3 h5 | M3 h10 | M5 M1 | M5 M2 | M6 V2→candidate | Failed tolerances |",
                 "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
        for scenario, row in comp["per_scenario"].items():
            m3 = [f"{entry['candidate']:.3f} ({entry['ratio']:.4f})" for entry in row["M3"].values()]
            violations = ", ".join(key for key, ok in row["passes"].items() if not ok) or "—"
            text.append(f"| {scenario} | {row['M1']:.4f} | {row['M2']:.4f} | {' | '.join(m3)} | "
                        f"{row['M5_M1_p99']:.4f} | {row['M5_M2_p99']:.4f} | "
                        f"{row['M6']['v2_baseline']:.2f}→{row['M6']['candidate']:.2f} | {violations} |")
        losses = ", ".join(f"{key} ({', '.join(metrics)})"
                           for key, metrics in comp["losing_scenarios"].items()) or "none"
        text += ["", f"Losing scenarios on any displayed metric — {losses}.", ""]
    return "\n".join(text)


def validate():
    # Configurations must already have been frozen by the DEV-only command.
    frozen = {key: json.loads((path / "config.json").read_text()) for key, path in EXP.items()}
    expected_hash = hashlib.sha256(PARAMS_PATH.read_bytes()).hexdigest()
    if any(item["chosen_on"] != "dev" or item["v2_param_sha256"] != expected_hash for item in frozen.values()):
        raise ValueError("DEV selection or baseline parameter hash is invalid")
    data, manifest = collection("valid", VALID_SEEDS)
    baseline = {name: evaluate(tracks, predict(config(BASE), measured), V2)
                for name, (tracks, measured, _, _) in data.items()}
    for key, configs in frozen.items():
        variants = assess(configs["variants"], data, baseline)
        write(EXP[key] / "metrics.json", {"data": manifest, "selected_on_dev": configs["selected"],
                                          "variants": variants})
        (EXP[key] / "summary.md").write_text(summary(key, configs, variants), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("train", "validate"))
    args = parser.parse_args()
    (train if args.stage == "train" else validate)()
