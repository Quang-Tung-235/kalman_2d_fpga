"""Quét một bộ tham số DWNA chung và đánh giá trên seed độc lập."""

import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np

import sys
from pathlib import Path as _P
sys.path[:0] = [str(_P(__file__).resolve().parents[2] / d) for d in ("model", "scripts")]   # model/, scripts/
from gen_vectors import ALL, TURN_OCCLUSIONS, fixed_scenarios, scenario
from kalman_ref import f2h
from kf_model_v2 import PARAMS_PATH, PARAMS_V1, RESULTS, _filter, metric_masks

Q_GRID = (0.125, 0.25, 0.375, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5,
          3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0, 64.0)
PV0_GRID = (12.5, 25.0, 37.5, 50.0, 62.5, 75.0, 100.0, 125.0, 150.0,
            200.0, 300.0, 400.0, 800.0, 1600.0)
GATE_GRID = (9.25, 13.75, 20.0, 30.0, 50.0, 75.0)
MAX_REJ_GRID = (1, 2, 3, 4)
TUNE_SEEDS = range(3000, 3024)
TEST_SEEDS = range(4000, 4024)
TURN_STARTS = {"tc03_zigzag": (20, 40, 60),
               "tc08_turn_occl": tuple(end for _, end in TURN_OCCLUSIONS)}


def candidates():
    # Làm tròn sang đúng giá trị phần cứng trước khi đánh giá float64.
    dt = 1.0
    gate_pairs = [(0.0, 0), *product(GATE_GRID, MAX_REJ_GRID)]
    for q, pv0, (gate, max_rej) in product(Q_GRID, PV0_GRID, gate_pairs):
        params = {"DT": dt, "R": 50.0, "Q_PP": q * dt**4 / 4,
                  "Q_PV": q * dt**3 / 2, "Q_VV": q * dt**2, "PV0": pv0,
                  "GATE": gate, "MAX_REJ": max_rej}
        yield {key: float(np.float32(value)) if key != "MAX_REJ" else value
               for key, value in params.items()}


def monte_carlo(name, seeds):
    truth, meas = zip(*(scenario(name, np.random.default_rng(seed)) for seed in seeds))
    return np.stack(truth), np.stack(meas)


def evaluate(param_sets, truth, meas, turn_starts):
    """Tính sai số theo từng candidate và từng seed."""
    meas = meas.astype(np.float64)
    valid, tracked = metric_masks(meas)
    n_valid = np.count_nonzero(valid, axis=-1)
    n_tracked = np.count_nonzero(tracked, axis=-1)
    squared_raw = np.sum((meas - truth) ** 2, axis=-1)
    raw_mse = masked_mse(squared_raw, valid, n_valid)
    raw_peak = masked_peak(squared_raw, valid)
    errors = []
    for start in range(0, len(param_sets), 64):
        chunk = param_sets[start:start + 64]
        params = {key: np.array([p[key] for p in chunk])[:, None] for key in chunk[0]
                  if key != "LEGACY_INIT"}
        params["LEGACY_INIT"] = chunk[0].get("LEGACY_INIT", False)
        states, gated = _filter(meas, params)
        delta = states[..., 0::2] - truth
        squared = np.einsum("...d,...d->...", delta, delta)
        # Khoá tại góc nếu cả hai phép đo đầu tiên sau góc/mất đo đều bị loại.
        locked = np.zeros(gated.shape[:2], dtype=bool)
        for k in turn_starts:
            locked |= gated[..., k:k + 2].all(axis=-1)
        errors.append((masked_mse(squared, tracked, n_tracked),
                       masked_mse(squared, valid, n_valid), masked_peak(squared, tracked),
                       gated.sum(axis=-1), locked))
    mse, mse_valid, peak, gated, locked = (np.concatenate(group) for group in zip(*errors))
    return {"raw_mse": raw_mse, "raw_peak": raw_peak, "mse": mse, "mse_valid": mse_valid,
            "peak": peak, "gated": gated, "locked": locked,
            "pre_track": meas.shape[-2] - n_tracked}


def masked_mse(squared, mask, count):
    total = squared.sum(axis=-1, where=mask)
    return np.divide(total, count, out=np.full_like(total, np.nan), where=count > 0)


def masked_peak(squared, mask):
    peak = squared.max(axis=-1, where=mask, initial=0.0)
    return np.where(mask.any(axis=-1), np.sqrt(peak), np.nan)


def score(result):
    raw_mse = result["raw_mse"].mean()
    valid_ratio = np.sqrt(result["mse_valid"].mean(axis=-1) / raw_mse)
    ratio = np.sqrt(result["mse"].mean(axis=-1) / raw_mse)
    peak_ratio = result["peak"].mean(axis=-1) / result["raw_peak"].mean()
    return valid_ratio, ratio + 0.25 * peak_ratio


def format_report(params, cases, grid_size, feasible, loss, gate_off_loss,
                  violations, holdout):
    selection = f"{feasible}/{grid_size} tổ hợp đạt mọi điều kiện trên bộ chọn. "
    if not feasible:
        selection += (
            "Chọn tổ hợp có ít điều kiện vi phạm nhất, rồi lấy điểm thấp nhất. "
            "Các điều kiện còn vi phạm được ghi bên dưới. "
        )
    report = [
        "# Tinh chỉnh Kalman 2D v2",
        "",
        f"Chọn **q = {params['Q_VV']:g}, PV0 = {params['PV0']:g}, GATE = {params['GATE']:g}, "
        f"MAX_REJ = {params['MAX_REJ']}**, với DT = 1 và R = 50. "
        f"DWNA cho Q_PP = {params['Q_PP']:g}, Q_PV = {params['Q_PV']:g}, "
        f"Q_VV = {params['Q_VV']:g}. Khóa R trong JSON tương ứng R_DIAG trong RTL.",
        "",
        f"Quét {grid_size} tổ hợp bằng float64 sau khi lượng tử hóa tham số sang FP32. "
        f"Mỗi kịch bản có một bộ vector cố định và {len(TUNE_SEEDS)} seed quét "
        f"({TUNE_SEEDS.start}–{TUNE_SEEDS.stop - 1}). "
        f"Bảng kiểm tra độc lập dùng {len(TEST_SEEDS)} seed "
        f"({TEST_SEEDS.start}–{TEST_SEEDS.stop - 1}) mỗi kịch bản. "
        "tc11 sinh lại quỹ đạo, mất đo và ngoại lai theo mỗi seed.",
        "",
        "Mỗi kịch bản có trọng số bằng nhau. Điểm của mỗi bộ vector cố định và nhóm seed quét "
        "là tỷ lệ RMSE lọc toàn bộ/đo + 0,25 × tỷ lệ đỉnh lỗi lọc/đo. "
        "Với Monte-Carlo, RMSE là căn bậc hai của MSE trung bình theo seed. "
        "Đỉnh lỗi trong điểm chọn là trung bình của max từng seed. "
        "Vector cố định và nhóm seed quét có trọng số bằng nhau khi chọn. "
        "Ở từng kịch bản, RMSE v2 trên mẫu có đo phải ≤ RMSE đo thô, xét riêng cho vector cố định "
        "và nhóm seed quét. Bộ lọc phải cập nhật ít nhất một lần trong hai phép đo đầu sau mỗi góc "
        "ở tc03 hoặc sau mỗi đoạn che góc ở tc08.",
        "",
        selection +
        f"Điểm bộ chọn là {loss:.4f}, so với {gate_off_loss:.4f} khi tắt gate "
        "với cùng q và PV0.",
    ]
    if violations:
        report.extend([
            "",
            "| Kịch bản và nhóm | Điều kiện vi phạm | Tỷ lệ RMSE trên mẫu có đo thấp nhất trong lưới |",
            "|---|---|---:|",
            *(f"| {label} | {reason} | {best_ratio:.3f} |"
              for label, reason, best_ratio in violations),
        ])
    columns = (
        "| Kịch bản | RMSE đo | RMSE lọc có đo v1 → v2 | RMSE lọc toàn bộ v1 → v2 | "
        "Max v1 → v2 | pre_track | "
    )
    for index, title, extra_column in (
        (0, "Vector cố định", "Số mẫu gate v2"),
        (1, "Monte-Carlo kiểm tra độc lập", "Seed v2 có RMSE trên mẫu có đo > đo thô"),
    ):
        report.extend(["", f"## {title}", "", f"{columns}{extra_column} |",
                       "|---|---:|---:|---:|---:|---:|---:|"])
        for name, pair in cases.items():
            result = pair[index]
            raw = np.sqrt(result["raw_mse"].mean())
            valid1, valid2 = np.sqrt(result["mse_valid"].mean(axis=-1))
            v1, v2 = np.sqrt(result["mse"].mean(axis=-1))
            peak1, peak2 = result["peak"].max(axis=-1)
            if index == 0:
                extra = result["gated"][1, 0]
            else:
                worse = np.count_nonzero(result["mse_valid"][1] > result["raw_mse"])
                extra = f"{worse}/{len(TEST_SEEDS)}"
            report.append(f"| {name} | {raw:.2f} | {valid1:.2f} → {valid2:.2f} | "
                          f"{v1:.2f} → {v2:.2f} | {peak1:.2f} → {peak2:.2f} | "
                          f"{result['pre_track'].sum()} | {extra} |")
    report.extend([
        "",
        "Sai số vị trí tính theo khoảng cách Euclid (px). RMSE lọc toàn bộ và max tính từ "
        "phép đo hợp lệ đầu tiên, kể cả các mẫu mất đo sau đó. RMSE đo và RMSE lọc có đo "
        "dùng cùng tập mẫu có hai tọa độ đo hữu hạn. Cột pre_track đếm số mẫu trước "
        "phép đo hợp lệ đầu tiên cho cả hai phiên bản. Cột max và pre_track trên tập kiểm tra "
        "lần lượt là đỉnh lỗi và tổng số mẫu trên mọi seed.",
        "",
        "tc07_uart chỉ có 16 mẫu. Vật xuất phát gần gốc tại (20, 40), nên khởi tạo x̂₀ = 0 "
        "của v1 tình cờ thuận lợi. tc08_turn_occl mất đo đúng lúc vật đổi hướng. "
        "Với mô hình vận tốc không đổi, sai số do đổi hướng trong đoạn che là bất khả kháng "
        "vì bộ lọc chỉ có thể ngoại suy theo vận tốc đã ước lượng.",
        "",
        f"Trên tập kiểm tra độc lập, {holdout[0]}/{len(ALL)} kịch bản có RMSE v2 trên mẫu có đo ≤ đo thô. "
        f"Có {holdout[1]}/{2 * len(TEST_SEEDS)} lượt chạy tc03/tc08 từ chối cả hai phép đo đầu "
        "ở ít nhất một góc. q lớn cho phép đổi vận tốc nhanh hơn nhưng cũng bám nhiễu "
        "mạnh hơn khi vật chuyển động đều. MAX_REJ giới hạn thời gian từ chối liên tiếp và "
        "có thể buộc nhận ngoại lai nếu chúng đến thành cụm. Phép đo hợp lệ đầu tiên luôn dùng "
        "để khởi tạo v2, kể cả khi nó là ngoại lai.",
        "",
    ])
    return "\n".join(report)


def tune(out):
    grid = list(candidates())
    loss = np.zeros(len(grid))
    failures = np.zeros(len(grid), dtype=int)
    failed_checks = {}
    fixed_cases = list(fixed_scenarios())
    for name, truth, meas in fixed_cases:
        turn_starts = TURN_STARTS.get(name, ())
        mc_truth, mc_meas = monte_carlo(name, TUNE_SEEDS)
        result = evaluate(grid, np.concatenate((truth[None], mc_truth)),
                          np.concatenate((meas[None], mc_meas)), turn_starts)
        for group, label in ((slice(0, 1), "cố định"), (slice(1, None), "seed quét")):
            subset = {key: values[..., group] for key, values in result.items()}
            ratio, group_loss = score(subset)
            loss += group_loss / (2 * len(ALL))
            locked = subset["locked"].any(axis=-1)
            failed_checks[f"{name} ({label})"] = (ratio, locked)
            failures += (ratio > 1) | locked
        print(f"Đã quét {name} | pre_track cố định {result['pre_track'][0]} "
              f"| pre_track seed quét {result['pre_track'][1:].sum()}", flush=True)

    winner = np.lexsort((loss, failures))[0]
    params = grid[winner]
    gate_off = grid.index({**params, "GATE": 0.0, "MAX_REJ": 0})
    feasibility = int(np.count_nonzero(failures == 0))

    cases = {}
    holdout_good = holdout_locked = 0
    for name, truth, meas in fixed_cases:
        mc_truth, mc_meas = monte_carlo(name, TEST_SEEDS)
        pairs = []
        for actual, measured in ((truth[None], meas[None]), (mc_truth, mc_meas)):
            v1 = evaluate([PARAMS_V1], actual, measured, TURN_STARTS.get(name, ()))
            v2 = evaluate([params], actual, measured, TURN_STARTS.get(name, ()))
            pairs.append({**v2, **{key: np.concatenate((v1[key], v2[key]))
                                   for key in ("mse", "mse_valid", "peak", "gated", "locked")}})
        cases[name] = pairs
        holdout_good += pairs[1]["mse_valid"][1].mean() <= pairs[1]["raw_mse"].mean()
        holdout_locked += np.count_nonzero(pairs[1]["locked"][1])

    out.mkdir(parents=True, exist_ok=True)
    data = {"params": params, "fp32_hex": {key: f2h(value) for key, value in params.items()
                                          if key != "MAX_REJ"},
            "dwna_q": params["Q_VV"]}
    (out / PARAMS_PATH.name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    violations = []
    for label, (ratio, locked) in failed_checks.items():
        reasons = []
        if ratio[winner] > 1:
            reasons.append("RMSE lọc trên mẫu có đo vượt đo thô")
        if locked[winner]:
            reasons.append("khóa gate ở góc")
        if reasons:
            violations.append((label, ", ".join(reasons), ratio.min()))
    report = format_report(params, cases, len(grid), feasibility, loss[winner], loss[gate_off],
                           violations, (holdout_good, holdout_locked))
    report_dir = RESULTS if out == PARAMS_PATH.parent else out   # tham số -> config/, báo cáo -> results/v2/
    (report_dir / "tuning.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PARAMS_PATH.parent)
    tune(parser.parse_args().out)
