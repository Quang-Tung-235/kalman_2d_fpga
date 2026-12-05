"""So kết quả lõi Kalman từ mô phỏng hoặc board với FP32 và float64."""

import argparse
import json
from pathlib import Path

import numpy as np

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "model"))   # model/: kalman_ref, kf_model_v2
import kalman_ref
from gen_vectors import OUT as VEC
from kf_model_v2 import PARAMS_V1, kalman_f64_v2, load_params_v2, metric_masks


def load_hex_rows(path, ncol):
    rows = []
    with Path(path).open() as f:
        for line in f:
            cols = line.split()
            if cols:
                if len(cols) < ncol:
                    raise ValueError(f"{path} có dòng thiếu cột")
                rows.append(cols[:ncol])
    return rows


def decode_hex(rows, ncol):
    return np.array([[kalman_ref.h2f(value) for value in row] for row in rows],
                    dtype=np.float64).reshape(-1, ncol)


def load_case(tc, directory):
    directory = Path(directory)
    meas = decode_hex(load_hex_rows(directory / f"{tc}_meas.hex", 2), 2)
    truth = np.loadtxt(directory / f"{tc}_truth.csv", delimiter=",", skiprows=1,
                       usecols=(1, 2), ndmin=2)
    if len(truth) != len(meas):
        raise ValueError(f"{tc} có số mẫu truth và meas khác nhau")
    return meas, truth


def gate_flags(meas, hex_rows, reference, recorded=None, *, v1=False):
    """Ưu tiên cờ ghi từ RTL, sau đó so khớp cờ FP32 với dữ liệu đầu ra."""
    if recorded is not None:
        return np.array(recorded, dtype=bool), "hw"
    model = getattr(kalman_ref, "kalman_hw_f32_info", None)
    if not v1 and model is not None:
        states, gated = model(list(map(tuple, meas)))
        model_rows = [[kalman_ref.f2h(value) for value in row] for row in states]
        if len(gated) == len(hex_rows) and hex_equal(hex_rows, model_rows):
            return np.asarray(gated, dtype=bool), "fp32_model"
    return reference, "float64_reference"


def hex_equal(first, second):
    return len(first) == len(second) and all(
        [word.lower() for word in a] == [word.lower() for word in b]
        for a, b in zip(first, second)
    )


def read_output(path, src):
    with Path(path).open() as f:
        rows = [line.split() for line in f if line.strip()]
    if not rows or any(len(row) < 5 for row in rows):
        raise ValueError(f"{path} cần ít nhất một mẫu với bốn trạng thái và cột thời gian")
    timing = [float(row[4]) for row in rows]
    recorded = None
    if src == "hw" and all(len(row) >= 6 and row[5] in ("0", "1") for row in rows):
        recorded = [int(row[5]) for row in rows]
    return [row[:4] for row in rows], timing, recorded


def rmse(errors):
    return float(np.sqrt(np.mean(errors**2))) if errors.size else None


def position_metrics(states, meas, truth, dt):
    good, tracked = metric_masks(meas)
    raw_error = np.linalg.norm(meas - truth, axis=1)
    filtered_error = np.linalg.norm(states[:, 0::2] - truth, axis=1)
    tracked_error = filtered_error[tracked]
    velocity_error = np.linalg.norm(states[1:, 1::2] - np.diff(truth, axis=0) / dt, axis=1)
    return {
        "pre_track": int(np.count_nonzero(~tracked)),
        "rmse_meas": rmse(raw_error[good]),
        "rmse_filter_valid": rmse(filtered_error[good]),
        "rmse_filter": rmse(tracked_error),
        "rmse_meas_skip10": rmse(raw_error[10:][good[10:]]),
        "rmse_filter_skip10": rmse(filtered_error[10:][tracked[10:]]),
        "max_error": float(tracked_error.max()) if tracked_error.size else None,
        "p95_error": float(np.percentile(tracked_error, 95)) if tracked_error.size else None,
        "pct_filter_worse": (float(100 * np.mean(filtered_error[good] > raw_error[good]))
                             if good.any() else None),
        "rmse_velocity": rmse(velocity_error[tracked[1:]]),
    }


def main(tc, d, src="hw", *, v1=False, as_json=False):
    d = Path(d)
    meas, truth = load_case(tc, d)
    expected = load_hex_rows(d / f"{tc}_exp.hex", 4)
    if src == "exp":
        hw_hex, timing, recorded = expected, None, None
    else:
        hw_hex, timing, recorded = read_output(d / f"{tc}_{src}.txt", src)
    n = len(hw_hex)
    if not 0 < n <= len(meas):
        raise ValueError(f"{tc} có số mẫu đầu ra không hợp lệ: {n}")
    same = sum(hex_equal([a], [b]) for a, b in zip(hw_hex, expected))

    hw = decode_hex(hw_hex, 4)
    meas, truth = meas[:n], truth[:n]
    params = PARAMS_V1 if v1 else load_params_v2()
    ref, ref_gated = kalman_f64_v2(meas, params)
    err = np.abs(hw - ref)
    rel = err / np.maximum(np.abs(ref), 1.0)
    gated, gate_source = gate_flags(meas, hw_hex, ref_gated, recorded, v1=v1)
    metrics = {
        "tc": tc, "source": src, "reference": "v1" if v1 else "v2",
        "samples": n, "expected_samples": len(expected), "bit_exact": same,
        "max_abs_f64": float(err.max()), "max_rel_f64": float(rel.max()),
        **position_metrics(hw, meas, truth, params["DT"]),
        "gated": int(np.count_nonzero(gated)), "gate_source": gate_source,
    }
    if src == "hw":
        metrics["median_cycles"] = int(np.median(timing))
        tail = f"chu kỳ {metrics['median_cycles']}"
    elif src == "board":
        metrics["mean_round_trip_ms"] = float(np.mean(timing) / 1000)
        tail = f"vòng TB {metrics['mean_round_trip_ms']:.2f} ms"
    else:
        tail = "vector FP32 kỳ vọng"

    if as_json:
        baseline = ref if v1 else kalman_f64_v2(meas, PARAMS_V1)[0]
        metrics["v1_metrics"] = position_metrics(baseline, meas, truth, PARAMS_V1["DT"])
        clean = {key: None if isinstance(value, float) and not np.isfinite(value) else value
                 for key, value in metrics.items()}
        print(json.dumps(clean, allow_nan=False))
    else:
        def fmt(key):
            value = metrics[key]
            return "n/a" if value is None else f"{value:.2f}"

        print(f"{tc:18} [{src}] mẫu={n:4} | bit-exact FP32: {same:4}/{n:4} "
              f"| lệch float64 {metrics['reference']}: max {err.max():.2e} "
              f"(tương đối {rel.max():.2e}) | {tail}")
        print(f"  RMSE đo → lọc trên mẫu có đo {fmt('rmse_meas')} → "
              f"{fmt('rmse_filter_valid')} px | RMSE lọc toàn bộ {fmt('rmse_filter')} px "
              f"| pre_track {metrics['pre_track']} "
              f"| bỏ 10 mẫu {fmt('rmse_meas_skip10')} → {fmt('rmse_filter_skip10')} px "
              f"| max {fmt('max_error')} px | p95 {fmt('p95_error')} px "
              f"| tệ hơn đo {fmt('pct_filter_worse')}% | RMSE vận tốc {fmt('rmse_velocity')} px/khung "
              f"| gate {metrics['gated']} ({gate_source})")
    return same == n and rel.max() < 1e-4


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tc")
    parser.add_argument("directory", nargs="?", type=Path, default=VEC)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--board", action="store_const", const="board", dest="src")
    sources.add_argument("--exp", action="store_const", const="exp", dest="src",
                         help="Đọc trạng thái FP32 từ *_exp.hex")
    parser.set_defaults(src="hw")
    parser.add_argument("--v1", action="store_true", help="Dùng tham chiếu float64 v1")
    parser.add_argument("--json", action="store_true", help="In một dòng JSON")
    args = parser.parse_args()
    raise SystemExit(0 if main(args.tc, args.directory, args.src,
                               v1=args.v1, as_json=args.json) else 1)
