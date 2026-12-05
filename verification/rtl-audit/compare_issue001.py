"""Replay the parser/core test's logged measurements through both Python references."""
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "model"), str(ROOT / "scripts")]
from kalman_ref import DEFAULT_V2, kalman_hw_f32
from kf_model_v2 import kalman_f64_v2


def decode(words):
    return np.array([int(word, 16) for word in words], dtype=np.uint32).view(np.float32)


def classify(state):
    return "/".join("NaN" if np.isnan(x) else "+Inf" if np.isposinf(x) else
                    "-Inf" if np.isneginf(x) else "F" for x in state)


def main(log):
    samples = defaultdict(list)
    rtl_states = defaultdict(list)
    for line in Path(log).read_text().splitlines():
        row = line.split()
        if row and row[0] == "INPUT":
            samples[row[1]].append((int(row[2]), decode(row[3:5])))
        if row and row[0] == "STATE":
            rtl_states[row[1]].append(decode(row[3:7]))
    assert len(samples) == 7
    comparison_count = 0
    for label, rows in samples.items():
        indices, measurements = zip(*rows)
        assert len(rtl_states[label]) == len(rows)
        with np.errstate(invalid="ignore"):
            fp32 = kalman_hw_f32(measurements)
        fp64, _ = kalman_f64_v2(measurements, DEFAULT_V2)
        print(f"{label} index RTL[x/vx/y/vy] hw_f32 f64_v2")
        for index, rtl, model32, model64 in zip(indices, rtl_states[label], fp32, fp64):
            print(f"  {index} {classify(rtl)} {classify(model32)} {classify(model64)}")
            same_bits = rtl.view(np.uint32) == np.asarray(model32).view(np.uint32)
            assert (same_bits | (np.isnan(rtl) & np.isnan(model32))).all(), (label, index)
            assert np.isfinite(model64).all(), (label, index)
            comparison_count += 1
    print(f"RTL vs hw_f32: {comparison_count} matching states (NaN payload/sign ignored); f64_v2 all finite")


if __name__ == "__main__":
    main(sys.argv[1])
