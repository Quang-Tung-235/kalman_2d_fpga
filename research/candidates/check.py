"""Directed checks for the causal candidate extensions."""
import numpy as np

from study import V2, BASE, config, fixed_mse_many, one_step_mse, predict
from filters import run, two_point
from metrics import scoring_masks
from ref_fullmatrix import matrices


def test_baseline():
    data = np.array([[[0, 0], [5, 6], [np.nan, np.nan], [200, -200], [9, 3], [2, 4]],
                     [[np.nan, 2], [2, 3], [4, 5], [6, 7], [8, 9], [10, 11]]], dtype=float)
    existing = predict(config(BASE), data)
    candidate = run(data, V2)
    for key in ("x_post", "x_prior", "nis"):
        np.testing.assert_allclose(candidate[key], existing[key], atol=1e-12, rtol=0)
    np.testing.assert_array_equal(candidate["gated"], existing["gated"])
    truth = np.nan_to_num(data)
    after = scoring_masks(data)[2]
    expected = one_step_mse(existing["x_prior"], truth, after)
    np.testing.assert_allclose(fixed_mse_many([BASE], data, truth, after), [expected], atol=1e-13, rtol=1e-15)


def test_two_point():
    params = {**V2, "DT": 2, "GATE": 0.001}
    samples = np.array([[np.nan, np.nan], [2, 1], [np.nan, np.nan], [np.nan, np.nan], [10, 9],
                        [np.nan, np.nan]], dtype=float)
    result = run(samples, params, two_point_init=True)
    expected_v = np.array([8. / 6, 8. / 6])
    np.testing.assert_allclose(result["x_prior"][4], [2, 0, 1, 0], rtol=0, atol=1e-12)
    np.testing.assert_allclose(result["x_post"][4, 1::2], expected_v, rtol=0, atol=1e-12)
    np.testing.assert_allclose(result["x_prior"][5, ::2], samples[4] + 2 * expected_v, rtol=0, atol=1e-12)
    assert not result["gated"][4] and np.isnan(result["nis"][4])
    _, pv, vv = two_point(samples[1:2], samples[4:5], np.array([6.]), params["R"])
    np.testing.assert_allclose([pv[0], vv[0]], [50. / 6, 100. / 36], rtol=0, atol=1e-12)
    assert params["R"] * vv[0] - pv[0]**2 > 0


def test_adaptation():
    samples = np.array([[0, 0], [30, 0], [np.nan, np.nan], [60, 8]], dtype=float)
    F, Q, H, R = matrices(V2)
    p0 = np.diag([V2["R"], V2["PV0"], V2["R"], V2["PV0"]])
    p1minus = F @ p0 @ F.T + Q
    s1 = H @ p1minus @ H.T + R
    k1 = np.linalg.solve(s1, H @ p1minus).T
    p1 = p1minus - k1 @ H @ p1minus
    p2 = F @ p1 @ F.T + 8 * Q  # Adaptive bit applies on this missing sample.
    p3 = F @ p2 @ F.T + Q
    x1 = k1 @ samples[1]
    x3prior = F @ F @ x1
    residual = samples[3] - H @ x3prior
    expected_nis = residual @ np.linalg.solve(H @ p3 @ H.T + R, residual)
    result = run(samples, V2, alpha=8, tau=1)
    assert result["nis"][1] > 1 and not result["gated"][1]
    np.testing.assert_allclose(result["nis"][3], expected_nis, atol=1e-12, rtol=0)

    narrow = {**V2, "GATE": 1}
    rejected = run(samples, narrow, alpha=8, tau=0.5)
    plain = run(samples, narrow)
    assert rejected["gated"][1]
    np.testing.assert_array_equal(rejected["nis"], plain["nis"])
    altered = samples.copy()
    altered[3] *= 100
    changed = run(altered, V2, alpha=8, tau=1)
    np.testing.assert_array_equal(changed["x_post"][:3], result["x_post"][:3])
    np.testing.assert_array_equal(changed["x_prior"][:4], result["x_prior"][:4])


if __name__ == "__main__":
    test_baseline()
    print("PASS unmodified V2 equivalence and vectorized sweep's causal M1")
    test_two_point()
    print("PASS gap-aware velocity, covariance formula and gate bypass on second valid pair")
    test_adaptation()
    print("PASS accepted-update trigger, one-predict lifetime over dropout, rejected-update and causality checks")
