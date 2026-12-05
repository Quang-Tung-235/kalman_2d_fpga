"""Bảng MSE và RMSE cho mọi kịch bản tc02–tc11 (v1 và v2), ghi vào results/v2/.

Định nghĩa (đơn vị px, px²):
  e(k)  = ‖p̂(k) − p_true(k)‖₂ (khoảng cách Euclid 2D)
  MSE   = mean(e(k)²),  RMSE = sqrt(MSE)
  MSE_x = mean((x̂ − x)²), MSE_y = mean((ŷ − y)²), nên MSE = MSE_x + MSE_y
Tập mẫu:
  «có đo»  : mẫu có cả hai tọa độ đo hữu hạn (cùng tập với phép đo thô)
  «toàn bộ»: mọi mẫu từ phép đo hợp lệ đầu tiên, kể cả đoạn mất đo
  «dự đoán 1 bước» (M1): p̂(k|k−1) = H·F·x̂(k−1|k−1) so với truth(k), k > mẫu khởi tạo
Nguồn: v2 = đầu ra RTL `*_hw.txt` (tc07_uart dùng `*_exp.hex` FP32); v1 = float64 PARAMS_V1.
Bảng Monte-Carlo lấy M1/M2 từ research/experiments/EXP-0001/valid/metrics.json
(100 seed/kịch bản, seed 5000–5099). MSE = RMSE² vì RMSE ở đó là RMSE gộp.
Chạy: make report-all   (từ thư mục gốc repo)
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "model"))   # model/: kalman_ref, kf_model_v2
import kalman_ref
from compare import decode_hex, load_case, load_hex_rows, read_output
from gen_vectors import ALL, OUT as VEC
from kf_model_v2 import FIGURES, PARAMS_V1, RESULTS, kalman_f64_v2, metric_masks

ROOT = Path(__file__).resolve().parents[1]
OUT = RESULTS
MC = ROOT / "research/experiments/EXP-0001/valid/metrics.json"
HELD = ROOT / "research/experiments/EXP-0007/metrics.json"
COLORS = {"Đo": "tab:orange", "Kalman v1": "tab:green", "Kalman v2": "tab:blue"}
DT = 1.0
F = np.array([[1, DT, 0, 0], [0, 1, 0, 0], [0, 0, 1, DT], [0, 0, 0, 1]])


def v2_states(tc):
    if tc == "tc07_uart":
        return decode_hex(load_hex_rows(VEC / f"{tc}_exp.hex", 4), 4), "FP32 exp.hex"
    rows, _, _ = read_output(VEC / f"{tc}_hw.txt", "hw")
    return np.array([[kalman_ref.h2f(v) for v in r] for r in rows]), "RTL hw.txt"


def sq_errors(states, meas, truth):
    good, tracked = metric_masks(meas)
    d = states[:, 0::2] - truth
    k0 = int(np.argmax(tracked)) if tracked.any() else len(meas)
    pred = (states @ F.T)[:, 0::2]
    dp = pred[k0:-1] - truth[k0 + 1:]
    return {"valid": d[good], "all": d[tracked], "pred": dp}


def stats(d):
    """d: N×2 sai số theo trục. Trả MSE, RMSE, MSE_x, MSE_y."""
    if len(d) == 0:
        return None
    mse = float(np.mean(np.sum(d**2, axis=1)))
    return {"mse": mse, "rmse": mse**0.5,
            "mse_x": float(np.mean(d[:, 0]**2)), "mse_y": float(np.mean(d[:, 1]**2)), "n": len(d)}


def bars(ax, labels, series, ylabel, title, log=False):
    """Biểu đồ cột nhóm; series = [(tên, giá trị)], ghi giá trị trên đỉnh cột."""
    x = np.arange(len(labels))
    w = 0.8 / len(series)
    for i, (name, vals) in enumerate(series):
        b = ax.bar(x + (i - (len(series) - 1) / 2) * w, vals, w, label=name, color=COLORS[name])
        ax.bar_label(b, fmt="%.3g", fontsize=6.5, padding=1, rotation=90)
    ax.set_xticks(x, labels, rotation=28, ha="right")
    ax.set(ylabel=ylabel, title=title)
    if log:
        ax.set_yscale("log")
    ax.margins(y=0.25)
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)
    ax.legend(fontsize=8)


def plot_all(rows, data):
    tcs = [r["tc"] for r in rows]
    fig, ax = plt.subplots(1, 2, figsize=(15, 5.5), layout="constrained")
    bars(ax[0], tcs, [("Đo", [r["meas"]["mse"] for r in rows]),
                      ("Kalman v1", [r["v1_all"]["mse"] for r in rows]),
                      ("Kalman v2", [r["v2_all"]["mse"] for r in rows])],
         "MSE (px², thang log)", "MSE vị trí, lọc trên toàn bộ mẫu (vector cố định, v2 = RTL)", log=True)
    bars(ax[1], tcs, [("Đo", [r["meas"]["rmse"] for r in rows]),
                      ("Kalman v1", [r["v1_all"]["rmse"] for r in rows]),
                      ("Kalman v2", [r["v2_all"]["rmse"] for r in rows])],
         "RMSE (px)", "RMSE vị trí, lọc trên toàn bộ mẫu")
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "summary_mse_rmse_all_tc.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(15, 5.5), layout="constrained")
    bars(ax[0], tcs, [("Kalman v1", [r["v1_pred"]["rmse"] for r in rows]),
                      ("Kalman v2", [r["v2_pred"]["rmse"] for r in rows])],
         "RMSE (px)", "Dự đoán 1 bước — vector cố định (1 lần chạy nhiễu)")
    if data["mc_valid"]:
        mc = data["mc_valid"]
        bars(ax[1], tcs, [("Kalman v1", [mc[t]["v1"]["M1"] for t in tcs]),
                          ("Kalman v2", [mc[t]["v2"]["M1"] for t in tcs])],
             "RMSE (px)", "Dự đoán 1 bước — Monte-Carlo 100 seed/kịch bản (VALID)")
    fig.savefig(FIGURES / "summary_pred_rmse_all_tc.png", dpi=150)
    plt.close(fig)

    if HELD.is_file():
        h = json.loads(HELD.read_text(encoding="utf-8"))
        m, meas = h["metrics"]["kf_model_v2"], h["measurement_rmse_px"]
        fam = list(m)
        fig, ax = plt.subplots(1, 2, figsize=(15, 5.5), layout="constrained")
        for a, key, title in ((ax[0], "M2", "Lọc (có đo)"), (ax[1], "M1", "Dự đoán 1 bước")):
            series = [("Kalman v1", [m[f]["v1"][key] for f in fam]),
                      ("Kalman v2", [m[f]["v2"][key] for f in fam])]
            if key == "M2":
                series.insert(0, ("Đo", [meas[f] for f in fam]))
            bars(a, fam, series, "RMSE (px, thang log)",
                 f"HELD-OUT 9 họ quỹ đạo mới, 100 seed — {title}", log=True)
        fig.savefig(FIGURES / "heldout_rmse.png", dpi=150)
        plt.close(fig)


def main():
    rows, pooled = [], {}
    for tc in ALL:
        meas, truth = load_case(tc, VEC)
        good, _ = metric_masks(meas)
        s2, src = v2_states(tc)
        s1, _ = kalman_f64_v2(meas, PARAMS_V1)
        e1, e2 = sq_errors(s1, meas, truth), sq_errors(s2, meas, truth)
        r = {"tc": tc, "source_v2": src, "samples": len(meas),
             "meas": stats((meas - truth)[good])}
        for key in ("valid", "all", "pred"):
            r[f"v1_{key}"], r[f"v2_{key}"] = stats(e1[key]), stats(e2[key])
            for tag, e in (("v1", e1), ("v2", e2)):
                pooled.setdefault(f"{tag}_{key}", []).append(e[key])
        pooled.setdefault("meas", []).append((meas - truth)[good])
        rows.append(r)
    total = {k: stats(np.concatenate(v)) for k, v in pooled.items()}

    mc = json.loads(MC.read_text(encoding="utf-8"))["metrics"]["kf_model_v2"] if MC.is_file() else None
    data = {"per_tc": rows, "pooled_all_tc": total,
            "mc_valid": {tc: {f: {m: mc[tc][f][m] for m in ("M1", "M2")} for f in ("v1", "v2")}
                         for tc in ALL} if mc else None}
    (OUT / "metrics_all_tc.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    plot_all(rows, data)

    f = lambda s, k="mse": "—" if s is None else (f"{s[k]:.1f}" if k.startswith("mse") else f"{s[k]:.2f}")
    pair = lambda r, key, k: f"{f(r['v1_' + key], k)} → **{f(r['v2_' + key], k)}**"
    L = ["# MSE và RMSE cho mọi kịch bản tc02–tc11 (v1 → v2)", "",
         "Tạo bằng `scripts/report_all_tc.py`. Đơn vị: MSE px², RMSE px. e(k) là sai số vị trí",
         "Euclid 2D; MSE = mean(e²) = MSE_x + MSE_y; RMSE = √MSE. v2 = đầu ra RTL `*_hw.txt`",
         "(tc07_uart: FP32 `exp.hex`), v1 = float64 `PARAMS_V1`. «Có đo» = mẫu có phép đo;",
         "«toàn bộ» = mọi mẫu từ khi có track (kể cả mất đo); «dự đoán 1 bước» = H·F·x̂(k−1|k−1)",
         "so với vị trí thật tại k.", "",
         "## 1. Vector cố định (mô phỏng RTL)", "",
         "| Kịch bản | Mẫu | Đo MSE / RMSE | Lọc có đo MSE v1 → v2 | Lọc có đo RMSE v1 → v2 |"
         " Lọc toàn bộ MSE v1 → v2 | Lọc toàn bộ RMSE v1 → v2 | Dự đoán 1 bước MSE v1 → v2 |"
         " Dự đoán 1 bước RMSE v1 → v2 |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows + [dict(total, tc="**Gộp 10 kịch bản**", samples=sum(x["samples"] for x in rows))]:
        L.append(f"| {r['tc']} | {r['samples']} | {f(r['meas'])} / {f(r['meas'], 'rmse')} | "
                 + " | ".join(pair(r, key, k) for key in ("valid", "all", "pred") for k in ("mse", "rmse")) + " |")
    L += ["", "## 2. MSE theo trục của v2 (lọc, toàn bộ mẫu từ khi có track)", "",
          "| Kịch bản | MSE_x | MSE_y | MSE = MSE_x + MSE_y | RMSE |", "|---|---:|---:|---:|---:|"]
    for r in rows:
        s = r["v2_all"]
        L.append(f"| {r['tc']} | {s['mse_x']:.1f} | {s['mse_y']:.1f} | {s['mse']:.1f} | {s['rmse']:.2f} |")
    if mc:
        L += ["", "## 3. Monte-Carlo VALID (100 seed/kịch bản, float64, EXP-0001)", "",
              "| Kịch bản | Lọc có đo MSE v1 → v2 | Lọc có đo RMSE v1 → v2 |"
              " Dự đoán 1 bước MSE v1 → v2 | Dự đoán 1 bước RMSE v1 → v2 |", "|---|---:|---:|---:|---:|"]
        for tc in ALL:
            a, b = data["mc_valid"][tc]["v1"], data["mc_valid"][tc]["v2"]
            L.append(f"| {tc} | {a['M2']**2:.1f} → **{b['M2']**2:.1f}** | {a['M2']:.2f} → **{b['M2']:.2f}** | "
                     f"{a['M1']**2:.1f} → **{b['M1']**2:.1f}** | {a['M1']:.2f} → **{b['M1']:.2f}** |")
    L += ["", "## 4. Trên board (UART)",
          "Chỉ tc02–tc06 đã chạy trên board, với bitstream **v1** (`results/v1/board_uart/report_uart.md`,",
          "19/11/2026). tc07–tc11 và mọi kịch bản với bitstream v2: **NOT_RUN**, cần chạy",
          "`python board_run.py COMx all` (docs/BAO_CAO_V2.md §8.4). Số board phải khớp từng bit với bảng 1."]
    (OUT / "metrics_all_tc.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
