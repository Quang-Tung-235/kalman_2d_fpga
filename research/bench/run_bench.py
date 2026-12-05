"""Run the causal V1/V2 comparison on DEV or VALID without tuning."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scenarios import CASES, SPLITS, add_to_digest, fixed_cases, monte_carlo
from kf_model_v2 import PARAMS_PATH, PARAMS_V1, _filter, load_params_v2
from metrics import evaluate, paired_bootstrap, ratio
import ref_fullmatrix


def tuner_outputs(measurements, params):
    """Adapt the tuner's batch state and gate outputs for diagnostic scoring."""
    source = measurements.astype(np.float64)
    state, gated = _filter(source, params)
    prior = np.zeros_like(state)
    prior[:, 1:] = state[:, :-1]
    prior[..., 0] += params["DT"] * prior[..., 1]
    prior[..., 2] += params["DT"] * prior[..., 3]

    # The tuner does not return NIS. Replay its scalar uncertainty from the
    # observed gate decisions and compute residuals against its own causal prior.
    nis = np.full(gated.shape, np.nan)
    legacy = params.get("LEGACY_INIT", False)
    tracked = np.full(len(source), legacy)
    initial_pp = params["PV0"] if legacy else params["R"]
    pp, pv, vv = initial_pp, 0.0, params["PV0"]
    dt, noise = params["DT"], params["R"]
    for k, measurement in enumerate(source.transpose(1, 0, 2)):
        visible = np.isfinite(measurement).all(axis=1)
        observed = tracked & visible
        pp_prior = pp + 2 * dt * pv + dt**2 * vv + params["Q_PP"]
        pv_prior = pv + dt * vv + params["Q_PV"]
        vv_prior = vv + params["Q_VV"]
        innovation_variance = pp_prior + noise
        residual = measurement[observed] - prior[observed, k][:, (0, 2)]
        nis[observed, k] = np.sum(residual**2, axis=1) / np.broadcast_to(innovation_variance, tracked.shape)[observed]
        corrected = observed & ~gated[:, k]
        pp = np.where(tracked, pp_prior - np.where(corrected, (pp_prior / innovation_variance) * pp_prior, 0),
                      initial_pp)
        pv = np.where(tracked, pv_prior - np.where(corrected, (pv_prior / innovation_variance) * pp_prior, 0), 0)
        vv = np.where(tracked, vv_prior - np.where(corrected, (pv_prior / innovation_variance) * pv_prior, 0),
                      params["PV0"])
        tracked |= visible
    return {"x_post": state, "x_prior": prior, "nis": nis, "gated": gated}


BACKENDS = {"kf_model_v2": tuner_outputs, "ref_fullmatrix": ref_fullmatrix.run}


def compare_scenarios(summary, paired, seeds):
    estimates = paired_bootstrap(paired)
    exceeded = {}
    for scenario, filters in summary.items():
        a, b = filters["v1"], filters["v2"]
        metrics = {
            "M1": estimates["per_scenario"][scenario]["ratio"],
            "M2": ratio(b["M2"], a["M2"]),
            "M5_M1_p99": ratio(b["M5"]["M1"]["p99"], a["M5"]["M1"]["p99"]),
            "M5_M2_p99": ratio(b["M5"]["M2"]["p99"], a["M5"]["M2"]["p99"]),
        }
        estimates["per_scenario"][scenario].update(metrics)
        tolerances = {"M1": 1.05, "M2": 1.05, "M5_M1_p99": 1.10, "M5_M2_p99": 1.10}
        violations = [key for key, limit in tolerances.items() if metrics[key] > limit]
        if b["M6"]["rate"] > a["M6"]["rate"]:
            violations.append("M6")
        if violations:
            exceeded[scenario] = violations
    estimates["regression_violations"] = exceeded
    estimates["meaningful_improvement"] = (len(seeds) >= 100 and estimates["score"] <= 0.97
                                          and estimates["score_ci95"][1] < 1.0)
    return estimates


def render_summary(report):
    lines = [f"# EXP-0001 benchmark · {report['split'].upper()}", "",
             f"{len(report['seeds'])} paired MC seeds per scenario. [Input hashes](dataset.json).", ""]
    for backend, scenarios in report["metrics"].items():
        lines.extend([f"## {backend}", "",
                      "| Scenario | V1 M1 | V1 M2 | V1 gap | V2 M1 | V2 M2 | V2 gap | V2/V1 M1 [95% CI] |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"])
        comparison = report["comparisons"].get(backend)
        for name, filters in scenarios.items():
            cells = []
            for label in ("v1", "v2"):
                cells.extend(f"{filters[label][metric]:.4f}" if label in filters else "—"
                             for metric in ("M1", "M2", "M1_minus_M2"))
            estimate = comparison["per_scenario"][name] if comparison else None
            value = (f"{estimate['ratio']:.4f} [{estimate['ci95'][0]:.4f}, {estimate['ci95'][1]:.4f}]"
                     if estimate else "—")
            lines.append(f"| {name} | {' | '.join(cells)} | {value} |")
        if comparison:
            low, high = comparison["score_ci95"]
            outcome = "met" if comparison["meaningful_improvement"] else "unmet"
            violations = ", ".join(f"`{name}` ({', '.join(metrics)})"
                                   for name, metrics in comparison["regression_violations"].items()) or "none"
            lines.extend(["", f"Equal-weight geometric mean M1 ratio **{comparison['score']:.6f}** "
                          f"(95% CI {low:.6f}–{high:.6f}). The meaningful-improvement criterion was {outcome}.",
                          "", f"Regression tolerance violations — {violations}."])
        lines.append("")
    lines.extend(["M1 is one-step prediction RMSE. M2 is filtered RMSE on valid measurements. "
                  "Gap is M1 minus M2 in pixels. The [metrics JSON](metrics.json) also reports "
                  "the gap on matched valid post-init timestamps.", ""])
    if report["fixed_metrics"]:
        lines.extend(["The [metrics JSON](metrics.json) contains separate DEV fixed-vector results. "
                      "Fixed tracks are excluded from paired MC estimates.", ""])
    return "\n".join(lines)


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def benchmark(labels, split, count, output):
    seeds = list(SPLITS[split])[:count]
    params = {"v1": PARAMS_V1, "v2": load_params_v2()}
    total = hashlib.sha256()
    hashes = {}
    metric_sets = {name: {} for name in BACKENDS}
    fixed_metric_sets = {name: {} for name in BACKENDS} if split == "dev" else {}
    pairing = {name: {} for name in BACKENDS}

    for name in CASES:
        tracks = [monte_carlo(name, seed, split) for seed in seeds]
        family = hashlib.sha256()
        for seed, track in zip(seeds, tracks):
            add_to_digest(total, name, seed, track)
            add_to_digest(family, name, seed, track)
        hashes[name] = family.hexdigest()
        measurements = np.stack([track.measurements for track in tracks])
        for backend, run in BACKENDS.items():
            metric_sets[backend][name] = {}
            paired = {}
            for label in labels:
                result = run(measurements, params[label])
                scores, tally = evaluate(tracks, result, params[label])
                metric_sets[backend][name][label] = scores
                paired[label] = tally
            if set(labels) == {"v1", "v2"}:
                pairing[backend][name] = paired["v1"], paired["v2"]

    raw_files = {}
    fixed_inputs = hashlib.sha256()
    if split == "dev":
        for name, track, raw_hash in fixed_cases():
            raw_files[name] = raw_hash
            add_to_digest(fixed_inputs, name, "fixed", track)
            for backend, run in BACKENDS.items():
                fixed_metric_sets[backend][name] = {
                    label: evaluate([track], run(track.measurements[None, :, :], params[label]), params[label])[0]
                    for label in labels
                }

    manifest = {"split": split, "numpy": np.__version__, "seeds": seeds, "sha256": total.hexdigest(),
                "scenarios": hashes, "fixed_measurement_file_sha256": raw_files,
                "fixed_dataset_sha256": fixed_inputs.hexdigest() if raw_files else None,
                "v2_parameter_file_sha256": hashlib.sha256(PARAMS_PATH.read_bytes()).hexdigest()}
    report = {"split": split, "seeds": seeds, "dataset_sha256": manifest["sha256"],
              "parameters": {label: params[label] for label in labels}, "metrics": metric_sets,
              "fixed_metrics": fixed_metric_sets,
              "comparisons": {backend: compare_scenarios(metric_sets[backend], paired, seeds)
                              for backend, paired in pairing.items() if paired}}
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "dataset.json", manifest)
    write_json(output / "metrics.json", report)
    (output / "summary.md").write_text(render_summary(report), encoding="utf-8")
    print(f"{split}: {count} paired runs per scenario, dataset sha256 {manifest['sha256']}")
    for backend, assessment in report["comparisons"].items():
        print(f"{backend}: score={assessment['score']:.12g}, CI={assessment['score_ci95']}, "
              f"violations={assessment['regression_violations']}")


def benchmark_heldout(output):
    """Load the final-cycle extension only for the explicitly requested split."""
    from importlib.util import module_from_spec, spec_from_file_location

    root = Path(__file__).resolve().parents[2]
    implementation = root / "research/experiments/EXP-0007/final_eval.py"
    spec = spec_from_file_location("final_eval", implementation)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.evaluate_final(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--filters", default="v1,v2")
    parser.add_argument("--split", choices=(*SPLITS, "heldout"), required=True)
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    labels = args.filters.split(",")
    if len(set(labels)) != len(labels) or not set(labels) <= {"v1", "v2"}:
        parser.error("--filters must select v1, v2, or both")
    if args.split == "heldout":
        if args.n != 100 or labels != ["v1", "v2"]:
            parser.error("the final HELD-OUT evaluation requires --filters v1,v2 --n 100")
        return benchmark_heldout(args.out)
    if not 1 <= args.n <= len(SPLITS[args.split]):
        parser.error("--n must be between 1 and 1000")
    benchmark(labels, args.split, args.n, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
