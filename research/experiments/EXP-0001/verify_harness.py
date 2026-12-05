"""Directed checks for causal indexing and aggregate metric conventions."""
import json
from pathlib import Path
import sys

import numpy as np

EXPERIMENT = Path(__file__).resolve().parent
sys.path.insert(0, str(EXPERIMENT.parents[1] / "bench"))
from scenarios import CASES, assemble
from kf_model_v2 import load_params_v2
from metrics import evaluate, paired_bootstrap
from ref_fullmatrix import run
from run_bench import tuner_outputs


def causal_checks():
    params = load_params_v2()
    samples = np.array([[1, np.inf], [10, 20], [1000, 1000], [np.nan, 2],
                        [1000, 1000], [1000, 1000], [11, 22]], dtype=float)
    base = run(samples, params)
    np.testing.assert_array_equal(base["tracked"], [False, True, True, True, True, True, True])
    np.testing.assert_array_equal(base["gated"], [False, False, True, False, True, False, True])
    np.testing.assert_array_equal(base["x_post"][1], [10, 0, 20, 0])
    np.testing.assert_array_equal(base["x_prior"][1], [0, 0, 0, 0])
    np.testing.assert_array_equal(base["x_post"][3], base["x_prior"][3])
    np.testing.assert_array_equal(np.isnan(base["nis"]), [True, True, False, True, False, False, False])
    changed = samples.copy()
    changed[5:] = (-400, 700)
    for backend in (lambda m: run(m, params), lambda m: {
        k: v[0] for k, v in tuner_outputs(m[None, ...], params).items()
    }):
        original, perturbed = backend(samples), backend(changed)
        np.testing.assert_array_equal(original["x_post"][:5], perturbed["x_post"][:5])
        np.testing.assert_array_equal(original["x_prior"][:6], perturbed["x_prior"][:6])
    joseph = run(samples, params, joseph=True)
    np.testing.assert_allclose(joseph["x_post"], base["x_post"], atol=1e-10, rtol=0)
    np.testing.assert_allclose(joseph["P_post"], base["P_post"], atol=1e-10, rtol=0)
    assert np.linalg.eigvalsh(joseph["P_post"]).min() > 0
    replay = tuner_outputs(samples[None, ...], params)
    np.testing.assert_allclose(replay["nis"][0], base["nis"], atol=1e-10, rtol=1e-12)
    print("PASS finite-pair validity, initialization, missing data and persistent gate limit")
    print("PASS future-edit causality for both backends, Joseph covariance and replayed NIS")


def metric_checks():
    position = np.column_stack((np.arange(16, dtype=float), np.zeros(16)))
    measurements = position.copy()
    measurements[[0, 4, 5]] = np.nan
    measurements[8] += 150
    track = assemble(position, measurements, (8,))
    post = np.column_stack((position[:, 0], np.ones(16), np.zeros((16, 2))))
    post[[4, 5], 0] += (1, 2)
    prior = post.copy()
    prior[:, 0] = position[:, 0] + 3
    gate = np.isin(np.arange(16), [3, 8])
    nis = np.full(16, 2.0)
    nis[[0, 1, 4, 5]] = np.nan
    nis[8] = 100
    result = {"x_post": post[None], "x_prior": prior[None], "gated": gate[None], "nis": nis[None]}
    metrics, _ = evaluate([track], result, load_params_v2())
    assert metrics["M1"] == 3 and metrics["samples"]["M1"] == 14
    assert metrics["M2"] == 0 and metrics["samples"]["M2"] == 13
    assert metrics["M3"]["5"] == np.sqrt(0.5) and metrics["M3"]["10"] == 1
    assert metrics["M4"]["rmse_px"] == np.sqrt(2.5) and metrics["M4"]["growth_px_per_gap"] == [2]
    assert metrics["M5"]["M1"] == {"max": 3, "p95": 3, "p99": 3}
    assert metrics["M6"]["diverged"] == 0
    prior[2:12, 0] = position[2:12, 0] + 101
    assert evaluate([track], result, load_params_v2())[0]["M6"]["diverged"] == 1
    prior[11, 0] = position[11, 0] + 100
    assert evaluate([track], result, load_params_v2())[0]["M6"]["diverged"] == 0
    assert metrics["M7"]["true_rejection_rate"] == 1 and metrics["M7"]["false_rejection_rate"] == 1 / 12
    assert metrics["M8"]["mean_nis"] == 122 / 12 and metrics["M8"]["outside_95_rate"] == 1 / 12
    assert metrics["M9"] == 0 and metrics["reacquisition"]["samples_per_recovered_gap"] == [3]
    baseline = {"squared_sum": np.array([4, 16]), "samples": np.array([2, 3])}
    candidate = {"squared_sum": np.array([1, 4]), "samples": np.array([2, 3])}
    boot = paired_bootstrap({"synthetic": (baseline, candidate)})
    assert boot["score"] == 0.5 and boot["score_ci95"] == [0.5, 0.5]
    print("PASS hand-computed M1–M9, reacquisition and paired bootstrap")


def artifacts():
    required = {f"M{i}" for i in range(1, 10)} | {"M1_minus_M2", "reacquisition"}
    for split, start in (("dev", 0), ("valid", 5000)):
        summary = json.loads((EXPERIMENT / split / "metrics.json").read_text())
        manifest = json.loads((EXPERIMENT / split / "dataset.json").read_text())
        assert summary["split"] == manifest["split"] == split
        assert summary["seeds"] == manifest["seeds"] == list(range(start, start + 100))
        assert summary["dataset_sha256"] == manifest["sha256"]
        for backend in summary["metrics"].values():
            assert set(backend) == set(CASES)
            for filters in backend.values():
                assert set(filters) == {"v1", "v2"}
                assert all(required <= values.keys() for values in filters.values())
        for comparison in summary["comparisons"].values():
            assert comparison["resamples"] >= 2000
    reserved = json.loads((EXPERIMENT / "held-out.json").read_text())
    assert reserved["filter_runs"] == 0 and len(reserved["families"]) == 9
    print("PASS output coverage, seeds, hash linkage, bootstrap count and HELD-OUT manifest")


if __name__ == "__main__":
    causal_checks()
    metric_checks()
    artifacts()
