"""Cross-check TASK-0003 FP32 behavior on targeted inputs."""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kalman_2d_fpga/scripts"))
from kalman_ref import kalman_hw_f32, kalman_hw_f32_info


def main():
    with np.errstate(invalid="ignore", over="ignore", divide="ignore"):
        singular_params = dict(R=0, Q_PP=0, Q_PV=0, Q_VV=0, PV0=0, GATE=0, MAX_REJ=0)
        singular_states, singular_gates = kalman_hw_f32_info([(0, 0), (1, 0)], singular_params)
        np.testing.assert_array_equal(singular_states, np.zeros((2, 4)))
        np.testing.assert_array_equal(singular_gates, [False, True])
        params = dict(GATE=1e-6, MAX_REJ=256)
        stream = [(0, 0)] + [(1000, 0)] * 256 + [(1e20, 0), (1000, 0)]
        states, gates = kalman_hw_f32_info(stream, params)
        np.testing.assert_array_equal(states[:-1], np.zeros((258, 4)))
        np.testing.assert_array_equal(gates, [False] + [True] * 257 + [False])
        assert np.isfinite(states[-1]).all() and states[-1][0] > 0
        np.testing.assert_array_equal(kalman_hw_f32(stream, params), states)
    print("PASS FP32 NaN NIS with gate disabled and Inf NIS with exhausted MAX_REJ=256")


if __name__ == "__main__":
    main()
