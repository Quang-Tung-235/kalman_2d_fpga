"""Cross-check the independent full-matrix implementation against the tuner."""
import argparse
import json
from pathlib import Path

import numpy as np

from scenarios import CASES, SPLITS, fixed_cases, monte_carlo
from kf_model_v2 import PARAMS_V1, _filter, load_params_v2, kalman_f64_v2
from ref_fullmatrix import run

TOLERANCE = 1e-9


def compare(measurements, params):
    public = [kalman_f64_v2(track, params) for track in measurements]
    expected, expected_gate = (np.stack(items) for items in zip(*public))
    batch_state, batch_gate = _filter(measurements.astype(np.float64), params)
    np.testing.assert_array_equal(batch_state, expected)
    np.testing.assert_array_equal(batch_gate, expected_gate)
    actual = run(measurements, params)
    diff = np.abs(actual["x_post"] - expected)
    gate_changed = actual["gated"] != expected_gate
    return diff, gate_changed


def check_case(name, measurements, run_ids, params, split):
    diff, gate_changed = compare(measurements, params)
    maximum = float(diff.max())
    result = {"scenario": name, "split": split, "runs": len(run_ids),
              "max_abs_state_diff": maximum if np.isfinite(maximum) else None,
              "gate_mismatches": int(gate_changed.sum())}
    if not maximum <= TOLERANCE or result["gate_mismatches"]:
        bad = np.argwhere((diff > TOLERANCE).any(axis=-1) | ~np.isfinite(diff).all(axis=-1)
                          | gate_changed)[0]
        run_index, sample = map(int, bad)
        prefix = measurements[run_index, :sample + 1]
        result["first_discrepancy"] = {"run": run_ids[run_index], "sample": sample,
                                       "prefix_measurements": [
                                           [float(x) if np.isfinite(x) else None for x in row]
                                           for row in prefix
                                       ]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    params = {"v1": PARAMS_V1, "v2": load_params_v2()}
    fixed = list(fixed_cases())
    results = {}
    for label, configuration in params.items():
        rows = []
        for name, track, _ in fixed:
            rows.append(check_case(name, track.measurements[None, ...], ["fixed"], configuration, "dev-fixed"))
        for split, limits in SPLITS.items():
            seeds = list(limits)[:100]
            for name in CASES:
                measurements = np.stack([monte_carlo(name, seed, split).measurements for seed in seeds])
                rows.append(check_case(name, measurements, seeds, configuration, split))
        results[label] = rows
        for split in ("dev-fixed", "dev", "valid"):
            subset = [row for row in rows if row["split"] == split]
            maximum = max(row["max_abs_state_diff"] if row["max_abs_state_diff"] is not None
                          else float("inf") for row in subset)
            mismatches = sum(row["gate_mismatches"] for row in subset)
            print(f"{label} {split}: runs={sum(row['runs'] for row in subset)} "
                  f"max_abs_state_diff={maximum:.17g} gate_mismatches={mismatches}")
    if args.out:
        args.out.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for rows in results.values():
        for row in rows:
            if "first_discrepancy" in row:
                print(json.dumps(row))
    passed = all("first_discrepancy" not in row for rows in results.values() for row in rows)
    print("cross-check PASS" if passed else "cross-check FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
