"""In kết quả kiểm tra độ nhạy GATE của Kalman 2D v2 dưới dạng Markdown."""

import argparse
from itertools import product
import json

import numpy as np

import sys
from pathlib import Path as _P
sys.path[:0] = [str(_P(__file__).resolve().parents[2] / d) for d in ("model", "scripts")]   # model/, scripts/
from tune_v2 import (  # noqa: E402
    ALL, GATE_GRID, PARAMS_PATH, PV0_GRID, Q_GRID, TEST_SEEDS, TUNE_SEEDS,
    TURN_STARTS, evaluate, f2h, fixed_scenarios, monte_carlo, score,
)


GATES = (50.0, 75.0, 100.0, 150.0, 200.0, 300.0)
EXTENDED_GATES = tuple(sorted(set(GATE_GRID) | set(GATES)))
MAX_REJECTIONS = (1, 2, 3)
Q_VALUES = tuple(q for q in Q_GRID if 0.5 <= q <= 1.25)
PV0_VALUES = tuple(pv0 for pv0 in PV0_GRID if 37.5 <= pv0 <= 100)
OUTLIER_CASES = ("tc05_outlier", "tc09_circle_outlier", "tc11_long")
MIN_IMPROVEMENT = 1.0


def parameters(q, pv0, gate, max_rej, baseline):
    dt = baseline["DT"]
    values = {
        "DT": dt, "R": baseline["R"], "Q_PP": q * dt**4 / 4,
        "Q_PV": q * dt**3 / 2, "Q_VV": q * dt**2, "PV0": pv0, "GATE": gate,
    }
    return {**{key: float(np.float32(value)) for key, value in values.items()},
            "MAX_REJ": max_rej}


def run_sweeps(grid):
    loss = np.zeros(len(grid))
    select_checks = []
    test_checks = []
    outlier_errors = {}
    for name, truth, meas in fixed_scenarios():
        tune_truth, tune_meas = monte_carlo(name, TUNE_SEEDS)
        test_truth, test_meas = monte_carlo(name, TEST_SEEDS)
        turn_starts = TURN_STARTS.get(name, ())
        selection = evaluate(grid, np.concatenate((truth[None], tune_truth)),
                             np.concatenate((meas[None], tune_meas)), turn_starts)
        test = evaluate(grid, test_truth, test_meas, turn_starts)

        # tune() đếm một lần cho mỗi cặp kịch bản và nhóm có ít nhất một lỗi.
        for group in (slice(0, 1), slice(1, None)):
            subset = {key: values[..., group] for key, values in selection.items()}
            ratio, group_loss = score(subset)
            loss += group_loss / (2 * len(ALL))
            select_checks.append((ratio > 1, subset["locked"].any(axis=-1)))
        ratio, _ = score(test)
        test_checks.append((ratio > 1, test["locked"].any(axis=-1)))

        if name in OUTLIER_CASES:
            outlier_errors[name] = [
                (np.sqrt(selection["mse_valid"][:, 1:].mean(axis=-1)),
                 selection["peak"][:, 1:].max(axis=-1)),
                (np.sqrt(test["mse_valid"].mean(axis=-1)), test["peak"].max(axis=-1)),
            ]
    return loss, np.array(select_checks), np.array(test_checks), outlier_errors


def markdown_table(indices, grid, loss, select_failures, test_failures, errors):
    yield ("| q | PV0 | GATE | MAX_REJ | Điểm chọn | Vi phạm chọn | Vi phạm KT | "
           "RMSE quét | Max quét | RMSE KT | Max KT |")
    yield "|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|"
    for i in indices:
        params = grid[i]
        metrics = [" / ".join(f"{errors[name][group][metric][i]:.2f}"
                              for name in OUTLIER_CASES)
                   for group, metric in product(range(2), repeat=2)]
        yield (f"| {params['Q_VV']:g} | {params['PV0']:g} | {params['GATE']:g} | "
               f"{params['MAX_REJ']} | {loss[i]:.6f} | {select_failures[i]} | "
               f"{test_failures[i]} | " + " | ".join(metrics) + " |")


def report(full_grid):
    baseline = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))["params"]
    grid = [parameters(q, pv0, gate, max_rej, baseline)
            for gate, max_rej, q, pv0 in product(
                EXTENDED_GATES, MAX_REJECTIONS, Q_VALUES, PV0_VALUES)]
    baseline_index = grid.index(baseline)
    loss, select_checks, test_checks, errors = run_sweeps(grid)
    select_failures = select_checks.any(axis=1).sum(axis=0)
    test_failures = test_checks.any(axis=1).sum(axis=0)
    ranking = np.lexsort((loss, select_failures))
    winner = ranking[0]
    fixed = [grid.index(parameters(0.75, 62.5, gate, max_rej, baseline))
             for gate, max_rej in product(GATES, MAX_REJECTIONS)]
    extended = {}
    for i in ranking:
        params = grid[i]
        extended.setdefault((params["GATE"], params["MAX_REJ"]), i)

    improvement = 100 * (loss[baseline_index] - loss[winner]) / loss[baseline_index]
    new_violations = any(np.any(checks[..., winner] & ~checks[..., baseline_index])
                         for checks in (select_checks, test_checks))
    best = grid[winner]
    lines = [
        "## Kiểm tra độ nhạy GATE (biên lưới)",
        "",
        f"Quét {len(fixed)} tổ hợp với q = 0.75 và PV0 = 62.5. Lưới mở rộng có "
        f"{len(grid)} tổ hợp với q ∈ {{{', '.join(f'{q:g}' for q in Q_VALUES)}}}, "
        f"PV0 ∈ {{{', '.join(f'{pv0:g}' for pv0 in PV0_VALUES)}}}, "
        f"GATE ∈ {{{', '.join(f'{gate:g}' for gate in EXTENDED_GATES)}}} "
        "và MAX_REJ ∈ {1, 2, 3}. DT = 1, R = 50 và tham số được làm tròn sang FP32 "
        "trước khi mô phỏng bằng float64.",
        "",
        "Điểm chọn dùng vector cố định và seed 3000–3023 với trọng số bằng nhau như "
        "lần tinh chỉnh ban đầu. Kiểm tra độc lập (KT) dùng seed 4000–4023. "
        "Mỗi cặp kịch bản và nhóm được tính một vi phạm nếu RMSE lọc trên mẫu có đo "
        "vượt RMSE đo thô hoặc có ít nhất một lượt khóa gate ở góc. "
        "Bộ chọn có 20 cặp, còn tập kiểm tra có 10 cặp.",
        "",
        "Mỗi ô RMSE và Max ghi lần lượt tc05 / tc09 / tc11 (px). RMSE dùng căn của "
        "MSE trung bình theo seed trên mẫu có đo. Max là đỉnh lỗi lớn nhất qua mọi seed "
        "kể từ phép đo hợp lệ đầu tiên, gồm cả mẫu mất đo.",
        "",
        "### Quét GATE và MAX_REJ với q, PV0 cố định",
        "",
        *markdown_table(fixed, grid, loss, select_failures, test_failures, errors),
        "",
        "### Quét mở rộng quanh q và PV0",
        "",
    ]
    if full_grid:
        indices = ranking
    else:
        lines.extend([
            "Mỗi cặp GATE và MAX_REJ hiển thị bộ có ít vi phạm nhất trên tập chọn, "
            "sau đó xét điểm chọn thấp nhất. Chạy script với `--full-grid` "
            "để in toàn bộ lưới mở rộng.",
            "",
        ])
        indices = [extended[pair] for pair in sorted(extended)]
    lines.extend(markdown_table(indices, grid, loss, select_failures, test_failures, errors))
    lines.extend([
        "",
        f"Bộ tốt nhất trong lưới mở rộng có **q = {best['Q_VV']:g}, PV0 = {best['PV0']:g}, "
        f"GATE = {best['GATE']:g}, MAX_REJ = {best['MAX_REJ']}**, với điểm chọn "
        f"**{loss[winner]:.6f}** so với **{loss[baseline_index]:.6f}** của bộ hiện tại "
        f"(giảm **{improvement:.2f}%**). Số vi phạm chọn/KT của bộ tốt nhất là "
        f"**{select_failures[winner]}/{test_failures[winner]}**, so với "
        f"**{select_failures[baseline_index]}/{test_failures[baseline_index]}** của bộ hiện tại.",
        "",
    ])
    above_baseline = next(i for i in ranking if grid[i]["GATE"] > baseline["GATE"])
    above = grid[above_baseline]
    lines.extend([
        f"Bộ tốt nhất với GATE > {baseline['GATE']:g} có q = {above['Q_VV']:g}, "
        f"PV0 = {above['PV0']:g}, GATE = {above['GATE']:g}, MAX_REJ = {above['MAX_REJ']} "
        f"và điểm chọn **{loss[above_baseline]:.6f}**, với "
        f"**{select_failures[above_baseline]}/{test_failures[above_baseline]}** vi phạm chọn/KT.",
        "",
    ])
    if improvement > MIN_IMPROVEMENT and not new_violations:
        fp32 = ", ".join(f"{key} = {best[key]:g} (`0x{f2h(best[key])}`)"
                         for key in ("Q_PP", "Q_PV", "Q_VV", "PV0", "GATE"))
        lines.append(f"**Đề xuất đổi sang bộ trên.** Điểm chọn giảm hơn 1% và số điều kiện "
                     f"vi phạm giữ nguyên hoặc giảm trên cả hai tập. Giá trị FP32 gồm {fp32}.")
    else:
        reasons = []
        if improvement <= MIN_IMPROVEMENT:
            reasons.append("mức giảm điểm chọn chưa vượt 1%")
        if new_violations:
            reasons.append("bộ tốt nhất phát sinh điều kiện vi phạm")
        lines.append(f"**Giữ bộ hiện tại với GATE = {baseline['GATE']:g}** vì "
                     + " và ".join(reasons) + ".")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-grid", action="store_true",
                        help="In mọi tổ hợp trong lưới mở rộng.")
    print(report(parser.parse_args().full_grid))
