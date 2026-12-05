"""Independent float64 implementation of MATH-001 through MATH-006."""
import numpy as np


def matrices(params):
    dt = params["DT"]
    transition = np.array([[1, dt, 0, 0], [0, 1, 0, 0],
                           [0, 0, 1, dt], [0, 0, 0, 1]], dtype=np.float64)
    process_axis = np.array([[params["Q_PP"], params["Q_PV"]],
                             [params["Q_PV"], params["Q_VV"]]], dtype=np.float64)
    process = np.kron(np.eye(2), process_axis)
    observation = np.array([[1, 0, 0, 0], [0, 0, 1, 0]], dtype=np.float64)
    noise = np.eye(2) * params["R"]
    return transition, process, observation, noise


def run(meas, params, joseph=False):
    """Return x_post, x_prior, P_post, nis, gated and tracked in time order.

    Accept (N, 2) or (batch, N, 2) samples. A pair is valid only when both
    coordinates are finite, including when running with V1 parameters.
    NIS is NaN when no measurement innovation is formed. The causal x_prior
    at initialization is the prediction from the previous zero state.
    """
    measurements = np.asarray(meas, dtype=np.float64)
    single = measurements.ndim == 2
    if measurements.ndim not in (2, 3) or measurements.shape[-1] != 2:
        raise ValueError("meas must have shape (N, 2) or (batch, N, 2)")
    if single:
        measurements = measurements[None, ...]

    F, Q, H, R = matrices(params)
    eye = np.eye(4)
    legacy = bool(params.get("LEGACY_INIT", False))
    position_variance = params["PV0"] if legacy else params["R"]
    initial_covariance = np.diag([position_variance, params["PV0"],
                                  position_variance, params["PV0"]])
    gate = params["GATE"]
    limit = params["MAX_REJ"]
    gate_enabled = gate is not None and np.isfinite(gate) and gate > 0 and limit > 0
    batch, length, _ = measurements.shape
    x = np.zeros((batch, 4))
    covariance = np.broadcast_to(initial_covariance, (batch, 4, 4)).copy()
    tracked = np.full(batch, legacy)
    rejections = np.zeros(batch, dtype=int)
    result = {
        "x_post": np.empty((batch, length, 4)),
        "x_prior": np.empty((batch, length, 4)),
        "P_post": np.empty((batch, length, 4, 4)),
        "nis": np.full((batch, length), np.nan),
        "gated": np.zeros((batch, length), dtype=bool),
        "tracked": np.empty((batch, length), dtype=bool),
    }

    for k in range(length):
        measurement = measurements[:, k]
        valid = np.isfinite(measurement).all(axis=1)
        initial = valid & ~tracked
        x_prior = x @ F.T
        result["x_prior"][:, k] = x_prior
        x[tracked] = x_prior[tracked]
        covariance[tracked] = F @ covariance[tracked] @ F.T + Q

        observed = np.flatnonzero(valid & tracked)
        if observed.size:
            prior = covariance[observed]
            residual = measurement[observed] - x_prior[observed] @ H.T
            cross = prior @ H.T
            innovation_covariance = H @ cross + R
            rhs = np.concatenate((residual[..., None], cross.transpose(0, 2, 1)), axis=2)
            solved = np.linalg.solve(innovation_covariance, rhs)
            distances = np.einsum("bi,bi->b", residual, solved[:, :, 0])
            result["nis"][observed, k] = distances

            reject = ((distances > gate) & (rejections[observed] < limit)
                      if gate_enabled else np.zeros(observed.size, dtype=bool))
            rejected, updated = observed[reject], observed[~reject]
            result["gated"][rejected, k] = True
            rejections[rejected] += 1
            rejections[updated] = 0

            gain = solved[~reject, :, 1:].transpose(0, 2, 1)
            prior = prior[~reject]
            x[updated] += (gain @ residual[~reject, :, None])[..., 0]
            adjustment = gain @ H
            if joseph:
                retained = eye - adjustment
                covariance[updated] = (retained @ prior @ retained.transpose(0, 2, 1)
                                       + gain @ R @ gain.transpose(0, 2, 1))
            else:
                covariance[updated] = prior - adjustment @ prior

        x[initial, 0] = measurement[initial, 0]
        x[initial, 2] = measurement[initial, 1]
        tracked |= initial
        result["x_post"][:, k] = x
        result["P_post"][:, k] = covariance
        result["tracked"][:, k] = tracked

    return {key: value[0] for key, value in result.items()} if single else result
