"""Causal float64 extensions of the V2 constant-velocity filter."""
import numpy as np


def two_point(first, second, elapsed, variance):
    """Position and velocity from two noisy positions, plus one axis' P block."""
    velocity = (second - first) / elapsed[:, None]
    cross = variance / elapsed
    return velocity, cross, 2 * cross / elapsed


def run(measurements, params, *, two_point_init=False, alpha=1.0, tau=np.inf):
    """Return the TASK-0001 scoring fields for a batch of measurement tracks."""
    measurements = np.asarray(measurements, dtype=np.float64)
    single = measurements.ndim == 2
    if single:
        measurements = measurements[None]
    if measurements.ndim != 3 or measurements.shape[-1] != 2:
        raise ValueError("measurements must have shape (N, 2) or (batch, N, 2)")
    batch, length, _ = measurements.shape
    dt, r, pv0 = (params[key] for key in ("DT", "R", "PV0"))
    qpp, qpv, qvv = (params[key] for key in ("Q_PP", "Q_PV", "Q_VV"))
    threshold, limit = (params[key] for key in ("GATE", "MAX_REJ"))
    gate_enabled = np.isfinite(threshold) and threshold > 0 and limit > 0

    # The axes have equal covariances and the same gate decision, so a
    # single 2×2 covariance block applies to both.
    position = np.zeros((batch, 2))
    velocity = np.zeros_like(position)
    pp, pv, vv = [np.full(batch, value) for value in (r, 0., pv0)]
    first_frame = np.full(batch, -1)
    second_pending = np.full(batch, two_point_init)
    inflate_next = np.zeros(batch, dtype=bool)
    reject_count = np.zeros(batch, dtype=int)
    outputs = {"x_post": np.zeros((batch, length, 4)),
               "x_prior": np.zeros((batch, length, 4)),
               "nis": np.full((batch, length), np.nan),
               "gated": np.zeros((batch, length), dtype=bool)}

    for k, z in enumerate(measurements.transpose(1, 0, 2)):
        visible = np.isfinite(z).all(axis=1)
        active = first_frame >= 0
        initial = visible & ~active
        second = visible & active & second_pending
        ordinary = visible & active & ~second
        outputs["x_prior"][:, k, ::2] = position + dt * velocity
        outputs["x_prior"][:, k, 1::2] = velocity
        position += dt * velocity

        # Propagate the axis block through F, then add the selected DWNA Q.
        scale = np.where(inflate_next, alpha, 1.)
        pp_prior = pp + dt * (2 * pv + dt * vv) + scale * qpp
        pv_prior = pv + dt * vv + scale * qpv
        vv_prior = vv + scale * qvv
        observed = np.flatnonzero(ordinary)
        residual = z[observed] - position[observed]
        s_inv = np.reciprocal(pp_prior[observed] + r)
        nis = np.sum(residual**2, axis=1) * s_inv
        outputs["nis"][observed, k] = nis

        rejected = ((nis > threshold) & (reject_count[observed] < limit)
                    if gate_enabled else np.zeros(len(observed), dtype=bool))
        reject_count[observed[rejected]] += 1
        accepted = observed[~rejected]
        reject_count[accepted] = 0
        outputs["gated"][observed[rejected], k] = True

        pp[active], pv[active], vv[active] = pp_prior[active], pv_prior[active], vv_prior[active]
        gp = pp_prior[accepted] * s_inv[~rejected]
        gv = pv_prior[accepted] * s_inv[~rejected]
        position[accepted] += gp[:, None] * residual[~rejected]
        velocity[accepted] += gv[:, None] * residual[~rejected]
        pp[accepted] -= gp * pp_prior[accepted]
        pv[accepted] -= gv * pp_prior[accepted]
        vv[accepted] -= gv * pv_prior[accepted]

        position[initial] = z[initial]
        first_frame[initial] = k
        if second.any():
            # Velocity is zero up to this sample, including across dropouts,
            # so position[second] still equals the first measured position.
            elapsed = (k - first_frame[second]) * dt
            velocity[second], pv[second], vv[second] = two_point(position[second], z[second], elapsed, r)
            position[second] = z[second]
            pp[second] = r
            second_pending[second] = False

        # Consume the arm on the very next prediction, including a dropout.
        # Only an ordinary accepted update can arm it for one further frame.
        inflate_next.fill(False)
        inflate_next[accepted] = nis[~rejected] > tau
        outputs["x_post"][:, k, ::2] = position
        outputs["x_post"][:, k, 1::2] = velocity

    return {name: values[0] for name, values in outputs.items()} if single else outputs
