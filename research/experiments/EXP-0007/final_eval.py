"""Single EXP-0007 final evaluation, called by the benchmark's heldout mode."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shlex
import sys

import numpy as np

from scenarios import HELD_FAMILIES, HELD_SEEDS, ROOT, add_to_digest, held_out
from kalman_ref import kalman_hw_f32
from kf_model_v2 import PARAMS_PATH, PARAMS_V1, load_params_v2
from metrics import evaluate, rmse, scoring_masks, squared_error
from run_bench import BACKENDS, compare_scenarios, write_json


FINAL_SEEDS = range(9000, 9100)
FP32_SEEDS = range(9000, 9010)
TOLERANCE = 1e-9


def log_access():
    path = ROOT / "research/heldout-access.log"
    if path.exists() and any("cycle=EXP-0007 " in line for line in path.read_text().splitlines()):
        raise RuntimeError("EXP-0007 already accessed HELD-OUT. Use its saved results for review.")
    command = shlex.join(sys.orig_argv)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} cycle=EXP-0007 "
                     f"purpose='final evaluation, no tuning' command={command}\n")


def verified_inputs():
    registered = json.loads((ROOT / "research/experiments/EXP-0001/held-out.json").read_text())
    all_hash = hashlib.sha256()
    subset_hash = hashlib.sha256()
    families = {}
    subset_hashes = {}
    samples = {}
    for name in HELD_FAMILIES:
        all_family = hashlib.sha256()
        final_family = hashlib.sha256()
        samples[name] = []
        for seed in HELD_SEEDS:
            track = held_out(name, seed)
            add_to_digest(all_hash, name, seed, track)
            add_to_digest(all_family, name, seed, track)
            if seed in FINAL_SEEDS:
                samples[name].append(track)
                add_to_digest(subset_hash, name, seed, track)
                add_to_digest(final_family, name, seed, track)
        families[name] = all_family.hexdigest()
        subset_hashes[name] = final_family.hexdigest()
    verified = (registered["sha256"] == all_hash.hexdigest() and registered["families"] == families
                and registered["seed_start"] == HELD_SEEDS.start
                and registered["seed_end_inclusive"] == HELD_SEEDS.stop - 1
                and registered["runs_per_family"] == len(HELD_SEEDS))
    if not verified:
        raise ValueError("generated HELD-OUT inputs differ from the registered manifest")
    return samples, {
        "numpy": np.__version__, "registered_sha256": all_hash.hexdigest(),
        "registered_family_sha256": families, "registered_seeds": [HELD_SEEDS.start, HELD_SEEDS.stop - 1],
        "manifest_match": True, "evaluation_sha256": subset_hash.hexdigest(),
        "evaluation_family_sha256": subset_hashes, "evaluation_seeds": list(FINAL_SEEDS),
        "fp32_seeds": list(FP32_SEEDS),
        "v2_parameter_file_sha256": hashlib.sha256(PARAMS_PATH.read_bytes()).hexdigest(),
    }


def fp32_gap(tracks, reference, params):
    count = len(FP32_SEEDS)
    measurements = np.stack([track.measurements for track in tracks[:count]])
    truth = np.stack([track.position for track in tracks[:count]])
    _, tracked, after_init = scoring_masks(measurements)
    posterior32 = np.asarray([kalman_hw_f32(track, params) for track in measurements], dtype=np.float32)
    posterior64 = reference["x_post"][:count]
    difference = squared_error(posterior32[..., (0, 2)].astype(np.float64), posterior64[..., (0, 2)])
    # Apply the CV transition to the FP32 output with separate FP32 multiply
    # and sum; H selects the resulting two position components.
    projected = posterior32[:, :-1, (0, 2)] + np.float32(params["DT"]) * posterior32[:, :-1, (1, 3)]
    prior64 = reference["x_prior"][:count, 1:, (0, 2)]
    m1_32 = rmse(squared_error(projected, truth[:, 1:]), after_init[:, 1:])
    m1_64 = rmse(squared_error(prior64, truth[:, 1:]), after_init[:, 1:])
    return {"post_position_max_px": float(np.sqrt(difference[tracked].max())),
            "post_position_rms_px": rmse(difference, tracked), "position_samples": int(tracked.sum()),
            "prediction_samples": int(after_init.sum()), "M1_fp32_px": m1_32, "M1_fp64_px": m1_64,
            "M1_fp32_minus_fp64_px": m1_32 - m1_64}


def evaluate_final(output):
    params = {"v1": PARAMS_V1, "v2": load_params_v2()}
    current = json.loads((ROOT / "research/best-configuration.json").read_text())
    if current["parameters"] != params["v2"]:
        raise ValueError("current best and V2 parameter file disagree")
    log_access()
    inputs, manifest = verified_inputs()
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "dataset.json", manifest)
    metrics = {name: {} for name in BACKENDS}
    pairings = {name: {} for name in BACKENDS}
    comparison = {}
    reference_rmse = {}
    fp32 = {}
    for name, tracks in inputs.items():
        measurements = np.stack([track.measurements for track in tracks])
        truth = np.stack([track.position for track in tracks])
        visible, tracked, _ = scoring_masks(measurements)
        reference_rmse[name] = rmse(squared_error(measurements, truth), visible & tracked)
        comparison[name] = {}
        for backend in BACKENDS:
            metrics[backend][name] = {}
        tallies = {backend: {} for backend in BACKENDS}
        for label, configuration in params.items():
            result = {backend: run(measurements, configuration) for backend, run in BACKENDS.items()}
            tuner, full = result["kf_model_v2"], result["ref_fullmatrix"]
            errors = {key: float(np.max(np.abs(tuner[key] - full[key]))) for key in ("x_post", "x_prior")}
            errors["gate_mismatches"] = int(np.count_nonzero(tuner["gated"] != full["gated"]))
            comparison[name][label] = errors
            for backend, states in result.items():
                scores, tally = evaluate(tracks, states, configuration)
                metrics[backend][name][label] = scores
                tallies[backend][label] = tally
            if label == "v2":
                fp32[name] = fp32_gap(tracks, full, configuration)
        for backend in BACKENDS:
            pairings[backend][name] = (tallies[backend]["v1"], tallies[backend]["v2"])
        print(f"{name}: backend agreement {comparison[name]}, FP32 gap {fp32[name]}", flush=True)

    max_error = max(max(values["x_post"], values["x_prior"])
                    for family in comparison.values() for values in family.values())
    gate_diff = sum(values["gate_mismatches"] for family in comparison.values() for values in family.values())
    passed = max_error <= TOLERANCE and gate_diff == 0
    report = {"split": "heldout", "parameters": params, "seeds": list(FINAL_SEEDS),
              "dataset_sha256": manifest["evaluation_sha256"], "metrics": metrics,
              "measurement_rmse_px": reference_rmse, "fp32_vs_fp64_v2": fp32,
              "float64_agreement": {"max_state_abs": max_error, "gate_mismatches": gate_diff,
                                    "tolerance": TOLERANCE, "pass": passed, "families": comparison},
              "comparisons": {backend: compare_scenarios(metrics[backend], paired, FINAL_SEEDS)
                              for backend, paired in pairings.items()}}
    write_json(output / "metrics.json", report)
    print(f"Registered digest {manifest['registered_sha256']}")
    print(f"Evaluation subset digest {manifest['evaluation_sha256']}")
    print(f"Float64 max state difference {max_error:.17g}, gate mismatches {gate_diff}, pass={passed}")
    return 0 if passed else 1
