"""Tạo bảng sai số và hai biểu đồ tổng hợp từ compare.py --json."""

import json
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "model"))   # model/: kalman_ref, kf_model_v2
from gen_vectors import ALL, OUT as VEC
from kf_model_v2 import FIGURES, RESULTS

OUT = RESULTS
COMPARE = Path(__file__).with_name("compare.py")


def read_metrics(tc):
    command = [sys.executable, "-B", str(COMPARE), tc, str(VEC), "--json"]
    if tc == "tc07_uart":
        command.append("--exp")
    result = json.loads(subprocess.check_output(command, text=True))
    if result["samples"] != result["expected_samples"]:
        raise ValueError(f"{tc}: đầu ra thiếu mẫu")
    gate_source = "fp32_model" if tc == "tc07_uart" else "hw"
    if result["gate_source"] != gate_source:
        raise ValueError(f"{tc}: nguồn cờ gated phải là {gate_source}")
    return result


def fmt(value):
    return "—" if value is None else f"{value:.2f}"


def write_table(metrics):
    lines = [
        "# Chỉ số sai số Kalman 2D FP32 v2",
        "",
        "Bảng được tạo bằng `scripts/report_v2.py` từ JSON của `scripts/compare.py`.",
        "v1 dùng mô hình float64 với `PARAMS_V1`. v2 dùng `*_hw.txt` từ mô phỏng RTL.",
        "`tc07_uart` dùng vector kỳ vọng FP32 `*_exp.hex` vì bộ test UART",
        "không xuất `hw.txt` của lõi. Cột gated lấy từ RTL cho 9 ca core và từ",
        "mô hình FP32 đã so khớp trạng thái với `exp.hex` cho `tc07_uart`.",
        "",
        "Mỗi cặp số theo thứ tự **v1 / v2**. Sai số vị trí là khoảng cách",
        "Euclid (px). Các cột «có đo» và «Tệ hơn đo» chỉ tính mẫu có hai tọa độ",
        "đo hữu hạn. «Toàn bộ», max và p95 tính từ phép đo hợp lệ đầu tiên,",
        "kể cả đoạn mất đo sau đó. «Bỏ 10» bỏ 10 mẫu đầu theo chỉ số thời gian",
        "và áp dụng cùng quy tắc. RMSE vận tốc (px/khung) dùng sai phân lùi của",
        "quỹ đạo thật trên các mẫu có track và có mẫu trước để tính sai phân.",
        "`pre_track` đếm số mẫu trước phép đo hợp lệ đầu tiên.",
        "",
        "| Kịch bản | Nguồn v2 | Mẫu | RMSE đo | RMSE lọc có đo | RMSE lọc toàn bộ |"
        " RMSE lọc bỏ 10 | Max | P95 v2 | Tệ hơn đo (%) | RMSE vận tốc | Gated v2 | Pre-track |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in metrics:
        def pair(key):
            return f"{fmt(row['v1_metrics'][key])} / {fmt(row[key])}"

        source = "RTL `hw.txt`" if row["source"] == "hw" else "FP32 `exp.hex`"
        cells = [
            row["tc"], source, row["samples"], fmt(row["rmse_meas"]),
            pair("rmse_filter_valid"), pair("rmse_filter"), pair("rmse_filter_skip10"),
            pair("max_error"), fmt(row["p95_error"]), pair("pct_filter_worse"),
            pair("rmse_velocity"), row["gated"], row["pre_track"],
        ]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    (OUT / "metrics_v2.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_summary(metrics, series, title, ylabel, filename):
    fig, ax = plt.subplots(figsize=(13, 5.5), layout="constrained")
    groups = np.arange(len(metrics))
    width = 0.72 / len(series)
    for index, (label, color, values) in enumerate(series):
        ax.bar(groups + (index - (len(series) - 1) / 2) * width,
               [np.nan if value is None else value for value in values],
               width=width, color=color, label=label)
    labels = [row["tc"] + (" *" if row["source"] == "exp" else "") for row in metrics]
    ax.set_xticks(groups, labels, rotation=28, ha="right")
    ax.set(xlabel="* tc07_uart dùng exp.hex, các ca còn lại dùng hw.txt từ RTL",
           ylabel=ylabel, title=title)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / filename, dpi=150)
    plt.close(fig)


def main():
    metrics = [read_metrics(tc) for tc in ALL]
    OUT.mkdir(parents=True, exist_ok=True)
    write_table(metrics)
    for key, title, ylabel, filename in (
        ("rmse_filter_valid", "RMSE vị trí trên các mẫu có đo", "RMSE (px)", "summary_rmse.png"),
        ("max_error", "Sai số vị trí lớn nhất từ khi có track", "Sai số lớn nhất (px)",
         "summary_max_error.png"),
    ):
        series = [
            ("Kalman v1 (float64)", "tab:green", [row["v1_metrics"][key] for row in metrics]),
            ("Kalman v2 (FP32)", "tab:blue", [row[key] for row in metrics]),
        ]
        if key == "rmse_filter_valid":
            series.insert(0, ("Đo", "tab:orange", [row["rmse_meas"] for row in metrics]))
        plot_summary(metrics, series, title, ylabel, filename)


if __name__ == "__main__":
    main()
