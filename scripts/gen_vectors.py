"""Tạo vector cho testbench.

<tc>_meas.hex ghi x y dạng FP32 hex, cặp NaN biểu diễn mẫu bị mất.
<tc>_exp.hex ghi x vx y vy dạng FP32 hex từ kalman_hw_f32.
<tc>_truth.csv ghi t,x,y để tính sai số.
"""

import argparse
from pathlib import Path

import numpy as np

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "model"))   # model/: kalman_ref, kf_model_v2
from kalman_ref import f2h, kalman_hw_f32

OUT = Path(__file__).resolve().parents[1] / "tb/vectors"
SIGMA = np.sqrt(50.0)
SEED_V1 = 2026
SEED_V2 = 2027
LEGACY = ("tc02_cv", "tc03_zigzag", "tc04_occlusion", "tc05_outlier",
          "tc06_circle", "tc07_uart")
ALL = [*LEGACY, "tc08_turn_occl", "tc09_circle_outlier", "tc10_accel", "tc11_long"]
TURN_OCCLUSIONS = ((22, 27), (46, 51), (70, 75))


def tc02_cv(n=60):
    t = np.arange(n)
    return 20 + 10.0 * t, 40 + 5.0 * t


def tc03_zigzag(n=80, leg=20):
    x, y, pts = 100.0, 100.0, []
    dirs = [(8, 0), (0, 8), (8, 0), (0, -8)]
    for k in range(n):
        dx, dy = dirs[(k // leg) % 4]
        x, y = x + dx, y + dy
        pts.append((x, y))
    a = np.array(pts)
    return a[:, 0], a[:, 1]


def tc06_circle(n=120):
    t = np.arange(n)
    w = 2 * np.pi / 120
    return 320 + 150 * np.cos(w * t), 240 + 150 * np.sin(w * t)


def tc10_accel(n=100):
    t = np.arange(n)
    ax = np.select([t < 25, t < 50, t < 75], [0.6, -0.55, 0.45], default=-0.5)
    ay = np.select([t < 25, t < 50, t < 75], [0.15, 0.3, -0.35], default=-0.1)
    vx = 2.0 + np.cumsum(ax)
    vy = -1.0 + np.cumsum(ay)
    return 80.0 + np.cumsum(vx), 240.0 + np.cumsum(vy)


def tc11_long(rng, n=1000):
    # Gia tốc ngẫu nhiên và vận tốc có suy giảm để tốc độ hữu hạn trên track dài.
    acceleration = rng.normal(0, 1.0, (n - 1, 2))
    velocity = np.empty((n, 2))
    velocity[0] = (3.0, -2.0)
    for k, a in enumerate(acceleration, start=1):
        velocity[k] = 0.96 * velocity[k - 1] + a
    return (np.array([320.0, 240.0]) + velocity.cumsum(axis=0)).T


def scenario(name, rng):
    """Dùng chung quy trình lấy mẫu cho vector cố định và Monte-Carlo."""
    drops = ()
    spikes = ()
    if name == "tc02_cv":
        xt, yt = tc02_cv()
    elif name == "tc03_zigzag":
        xt, yt = tc03_zigzag()
    elif name == "tc04_occlusion":
        xt, yt = tc02_cv(80)
        drops = ((40, 55),)
    elif name == "tc05_outlier":
        xt, yt = tc02_cv()
        spikes = (25, 40)
    elif name == "tc06_circle":
        xt, yt = tc06_circle()
    elif name == "tc07_uart":
        xt, yt = tc02_cv(16)
        drops = ((6, 9),)
    elif name == "tc08_turn_occl":
        xt, yt = tc03_zigzag(96, leg=24)
        drops = TURN_OCCLUSIONS
    elif name == "tc09_circle_outlier":
        xt, yt = tc06_circle()
        spikes = (19, 54, 55, 92)
    elif name == "tc10_accel":
        xt, yt = tc10_accel()
    elif name == "tc11_long":
        xt, yt = tc11_long(rng)
    else:
        raise ValueError(f"Kịch bản không hợp lệ: {name}")

    # Giữ nguyên hai lần gọi rng tách trục và thứ tự gọi của v1.
    zx = xt + rng.normal(0, SIGMA, len(xt))
    zy = yt + rng.normal(0, SIGMA, len(yt))
    for k in spikes:
        zx[k] += 150.0
        zy[k] -= 150.0
    for start, end in drops:
        zx[start:end] = zy[start:end] = np.nan

    truth = np.column_stack((xt, yt))
    meas = np.column_stack((zx, zy))
    if name == "tc11_long":
        lost = rng.random(len(meas)) < 0.08
        valid = np.flatnonzero(~lost)
        outliers = rng.choice(valid, size=round(0.02 * len(valid)), replace=False)
        angle = rng.uniform(0, 2 * np.pi, len(outliers))
        magnitude = rng.uniform(130.0, 180.0, len(outliers))
        meas[outliers] += magnitude[:, None] * np.column_stack((np.cos(angle), np.sin(angle)))
        meas[lost] = np.nan

    return truth, meas.astype(np.float32)


def fixed_scenarios():
    legacy_rng = np.random.default_rng(SEED_V1)
    new_rng = np.random.default_rng(SEED_V2)
    for name in ALL:
        truth, meas = scenario(name, legacy_rng if name in LEGACY else new_rng)
        yield name, truth, meas


def write_vectors(out, name, truth, meas):
    exp = kalman_hw_f32(list(map(tuple, meas)))
    legacy_newline = "\r\n" if name in LEGACY else "\n"
    with (out / f"{name}_meas.hex").open("w", newline=legacy_newline) as f:
        for row in meas:
            f.write(" ".join("7fc00000" if np.isnan(v) else f2h(v) for v in row) + "\n")
    with (out / f"{name}_exp.hex").open("w") as f:
        for row in exp:
            f.write(" ".join(f2h(v) for v in row) + "\n")
    with (out / f"{name}_truth.csv").open("w", newline=legacy_newline) as f:
        f.write("t,x,y\n")
        for k, (x, y) in enumerate(truth):
            f.write(f"{k},{x:.4f},{y:.4f}\n")
    print(f"{name:18} {len(meas):4} mẫu")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="Thư mục chứa vector")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for case in fixed_scenarios():
        write_vectors(args.out, *case)
