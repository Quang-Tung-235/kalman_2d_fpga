"""Vẽ quỹ đạo và sai số từ đầu ra FPGA hoặc vector FP32 mong đợi."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "model"))   # model/: kalman_ref, kf_model_v2
from compare import decode_hex, gate_flags, load_case, load_hex_rows, read_output
from gen_vectors import ALL, OUT as VEC
from kf_model_v2 import FIGURES, PARAMS_V1, kalman_f64_v2, load_params_v2

OUT = FIGURES


def plot(tc, src, *, directory=VEC, out=OUT, compare=False):
    directory, out = Path(directory), Path(out)
    meas, truth = load_case(tc, directory)
    output = directory / f"{tc}_{src}.txt"
    if src == "hw" and not output.is_file():
        src = "exp"
    if src == "exp":
        hex_rows = load_hex_rows(directory / f"{tc}_exp.hex", 4)
        recorded = None
    else:
        hex_rows, _, recorded = read_output(output, src)
    n = len(hex_rows)
    if not 0 < n <= len(meas):
        raise ValueError(f"{tc} có số mẫu đầu ra không hợp lệ: {n}")
    meas, truth = meas[:n], truth[:n]
    pos = decode_hex(hex_rows, 4)[:, 0::2]
    lost = ~np.isfinite(meas).all(axis=1)
    _, ref_gated = kalman_f64_v2(meas, load_params_v2())
    gated, gate_source = gate_flags(meas, hex_rows, ref_gated, recorded)
    source_label = {"hw": "mô phỏng FPGA", "board": "board", "exp": "exp.hex"}[src]
    filtered_label = f"Kalman v2 ({source_label})" if compare else f"Kalman ({source_label})"

    fig, (trajectory, errors) = plt.subplots(1, 2, figsize=(12, 4.8))
    trajectory.plot(*truth.T, "k-", lw=1.5, label="quỹ đạo thật")
    trajectory.plot(*meas[~lost].T, "o", ms=3.5, color="tab:orange", alpha=0.7,
                    label="đo nhiễu")
    trajectory.plot(*pos.T, color="tab:blue", lw=1.8, label=filtered_label)
    trajectory.set(xlabel="x (px)", ylabel="y (px)", title=tc)
    trajectory.invert_yaxis()

    k = np.arange(n)
    raw_error = np.linalg.norm(meas - truth, axis=1)
    filtered_error = np.linalg.norm(pos - truth, axis=1)
    edges = np.flatnonzero(np.diff(np.r_[False, lost, False]))
    for start, stop in edges.reshape(-1, 2):
        errors.axvspan(start - 0.5, stop - 0.5, color="0.88", lw=0)
    errors.plot(k, raw_error, ".-", color="tab:orange", lw=0.8, label="đo nhiễu")
    errors.plot(k, filtered_error, color="tab:blue", lw=1.8, label=filtered_label)
    if compare:
        v1, _ = kalman_f64_v2(meas, PARAMS_V1)
        pos1 = v1[:, 0::2]
        trajectory.plot(*pos1.T, "--", color="tab:green", lw=1.3, label="Kalman v1 (float64)")
        errors.plot(k, np.linalg.norm(pos1 - truth, axis=1), "--", color="tab:green", lw=1.3,
                    label="Kalman v1 (float64)")
    if gated.any():
        label = {"hw": "gate (RTL)", "fp32_model": "gate (mô hình FP32)",
                 "float64_reference": "gate (tham chiếu float64)"}[gate_source]
        errors.scatter(k[gated], filtered_error[gated], marker="x", color="tab:red",
                       s=34, zorder=4, label=label)
    errors.set(xlabel="mẫu k", ylabel="sai số vị trí (px)",
               title="sai số theo thời gian (xám là mất mẫu đo)")
    for axis in (trajectory, errors):
        axis.legend()
        axis.grid(alpha=0.3)

    fig.tight_layout()
    out.mkdir(parents=True, exist_ok=True)
    suffix = "_v1_vs_v2" if compare else ""
    path = out / f"{tc}_{src}{suffix}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("->", path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tc", nargs="+", choices=[*ALL, "all"])
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--board", action="store_const", const="board", dest="src")
    source.add_argument("--exp", action="store_const", const="exp", dest="src")
    parser.set_defaults(src="hw")
    parser.add_argument("--vectors", type=Path, default=VEC)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--compare", action="store_true", help="Vẽ cả đường Kalman v1 và v2")
    args = parser.parse_args()
    for tc in (ALL if "all" in args.tc else args.tc):
        if args.src == "board" and not (args.vectors / f"{tc}_board.txt").exists():
            print(f"bỏ qua {tc}: chưa có {tc}_board.txt (chạy host/uart/board_run.py)")
            continue
        plot(tc, args.src, directory=args.vectors, out=args.out, compare=args.compare)
