"""Render DEV sensitivity evidence and verify the published VALID baselines."""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS = ROOT / "research/experiments"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def render_sensitivity(dev):
    lines = ["# DEV sensitivity", "",
             "One parameter varies at a time. Score is geometric mean M1 ratio vs V2, on seeds 0–99.", "",
             "Continuous parameters use factors 0.75, 0.875, 1, 1.125, 1.25. "
             "For MAX_REJ, the nearest integers bracketing the interval are shown when fractional values "
             "are unavailable. H2 continuous α/τ perturbations are diagnostic and do not expand the registered grid.", ""]
    for name, settings in dev["sensitivity"].items():
        lines.extend([f"## {name}", "", "| Parameter | Value → score | Score range |",
                      "| --- | --- | ---: |"])
        for key, rows in settings.items():
            values = ", ".join(f"{row['value']:g} → {row['score']:.6f}" for row in rows)
            scores = [row["score"] for row in rows]
            lines.append(f"| {key} | {values} | {min(scores):.6f}–{max(scores):.6f} |")
        lines.append("")
    return "\n".join(lines)


def main():
    baseline = read(EXPERIMENTS / "EXP-0001/valid/metrics.json")
    dev_baseline = read(EXPERIMENTS / "EXP-0001/dev/dataset.json")
    for number in (4, 5, 6):
        folder = EXPERIMENTS / f"EXP-{number:04d}"
        metrics = read(folder / "metrics.json")
        dev = read(folder / "dev.json")
        assert metrics["data"]["seeds"] == baseline["seeds"] == list(range(5000, 5100))
        assert metrics["data"]["dataset_sha256"] == baseline["dataset_sha256"]
        assert dev["data"]["dataset_sha256"] == dev_baseline["sha256"]
        assert dev["data"]["seeds"] == list(range(100))
        for result in metrics["variants"].values():
            for name, metrics_per_case in result["metrics"].items():
                original = baseline["metrics"]["kf_model_v2"][name]["v2"]
                actual = metrics_per_case["v2_baseline"]
                np.testing.assert_allclose([actual["M1"], actual["M2"]], [original["M1"], original["M2"]],
                                           rtol=0, atol=1e-12)
            compare = result["comparison"]
            assert compare["resamples"] == 2000
            assert compare["regression_pass"] == all(all(row["passes"].values())
                                                    for row in compare["per_scenario"].values())
            assert compare["meaningful_improvement"] == (compare["score"] <= 0.97
                                                         and compare["score_ci95"][1] < 1.)
        (folder / "sensitivity.md").write_text(render_sensitivity(dev), encoding="utf-8")
        print(f"EXP-{number:04d} PASS paired DEV/VALID hashes, V2 M1/M2, and selection checks "
              f"({len(metrics['variants'])} variants)")


if __name__ == "__main__":
    main()
