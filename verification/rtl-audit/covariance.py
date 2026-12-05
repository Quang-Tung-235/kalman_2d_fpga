"""Observe the live FP32 reference's covariance and innovation variances."""
import hashlib
import inspect
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kalman_2d_fpga/scripts"))
from kalman_ref import DEFAULT_V2, kalman_hw_f32, kalman_hw_f32_info

SEED = 20261204


def covariance_trace(measurements):
    source, first_line = inspect.getsourcelines(kalman_hw_f32_info)
    covariance_lines = {
        first_line + index for index, line in enumerate(source)
        if line.strip() == "out.append(list(x))"
    }
    s_line, = [
        first_line + index for index, line in enumerate(source)
        if line.strip() == "ex = F(zx - xp[0])"
    ]
    assert len(covariance_lines) == 4
    covariance = []
    innovation = []

    def trace(frame, event, _):
        if event == "line":
            if frame.f_lineno in covariance_lines:
                covariance.append(frame.f_locals["P"])
            if frame.f_lineno == s_line:
                local = frame.f_locals
                innovation.append((local["S00"], local["S11"]))
        return trace

    def trace_reference(frame, event, _):
        if event == "call" and frame.f_code == kalman_hw_f32_info.__code__:
            return trace
        return None

    previous_trace = sys.gettrace()
    sys.settrace(trace_reference)
    try:
        states = kalman_hw_f32(measurements)
    finally:
        sys.settrace(previous_trace)
    assert len(covariance) == len(states) == len(measurements)
    return np.asarray(covariance, dtype=np.float32), np.asarray(innovation, dtype=np.float32)


def metrics(name, measurements):
    cov, innovation = covariance_trace(measurements)
    count_missing = int(np.isnan(measurements[:, 0]).sum())
    first_valid = int(np.flatnonzero(np.isfinite(measurements).all(axis=1))[0])
    assert len(innovation) == len(measurements) - count_missing - 1
    assert np.isfinite(cov).all() and np.isfinite(innovation).all()
    assert not cov[:, :2, 2:].any() and not cov[:, 2:, :2].any()
    checksum = hashlib.sha256(measurements.astype("<f4").tobytes()).hexdigest()
    print(f"{name} samples={len(measurements)} missing={count_missing} first_valid={first_valid} "
          f"measurements_sha256_le_f32={checksum} max_abs_measurement={np.nanmax(np.abs(measurements)):.9g}")
    for axis, offset in (("x", 0), ("y", 2)):
        block = cov[first_valid:, offset:offset + 2, offset:offset + 2].astype(np.float64)
        diff = np.abs(block[:, 0, 1] - block[:, 1, 0])
        # The symmetric part gives the eigenvalues relevant for the covariance quadratic form.
        symmetric = (block + block.transpose(0, 2, 1)) * 0.5
        minimum = np.linalg.eigvalsh(symmetric)[:, 0]
        s = innovation[:, offset // 2]
        print(f"  {axis} max_abs_P01_minus_P10={diff.max():.9g} "
              f"at_sample={diff.argmax() + first_valid} nonzero_asymmetry={np.count_nonzero(diff)} "
              f"min_eigenvalue={minimum.min():.9g} at_sample={minimum.argmin() + first_valid} "
              f"nonpositive_eigenvalues={np.count_nonzero(minimum <= 0)}")
        print(f"  {axis} S_count={s.size} min_S={s.min():.9g} max_S={s.max():.9g} "
              f"nonpositive_S={np.count_nonzero(s <= 0)}")
        assert np.all(minimum > 0) and np.all(s > 0)


def main():
    print(f"NumPy {np.__version__} reference defaults {DEFAULT_V2}")
    tc11_path = ROOT / "kalman_2d_fpga/tb/vectors/tc11_long_meas.hex"
    data = tc11_path.read_bytes()
    print(f"tc11 source SHA-256 {hashlib.sha256(data).hexdigest()}")
    words = np.array([[int(word, 16) for word in row.split()] for row in data.splitlines() if row.strip()],
                     dtype=np.uint32)
    metrics("tc11_long", words.view(np.float32))

    rng = np.random.default_rng(SEED)
    truth = np.cumsum(rng.normal(0, 1, size=(20_000, 2)), axis=0)
    measured = (truth + rng.normal(0, np.sqrt(DEFAULT_V2["R"]), size=truth.shape)).astype(np.float32)
    dropout = rng.choice(len(measured), size=2_000, replace=False)
    measured[dropout] = np.array(0x7FC00000, dtype=np.uint32).view(np.float32)
    print(f"random walk seed={SEED} PCG64 unit Gaussian steps, independent Gaussian noise sigma=sqrt(R), "
          "2000 uniformly selected dropout indices without replacement")
    metrics("random_walk", measured)


if __name__ == "__main__":
    main()
