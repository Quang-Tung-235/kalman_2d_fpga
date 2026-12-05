"""Mô hình Kalman 2D float64, dùng thứ tự trạng thái [x, vx, y, vy]."""

import json
from pathlib import Path

import numpy as np

import kalman_ref

PARAMS_V1 = {
    "DT": 1.0, "R": 50.0, "Q_PP": 1.0, "Q_PV": 0.0, "Q_VV": 1.0,
    "PV0": 100.0, "GATE": 0.0, "MAX_REJ": 0, "LEGACY_INIT": True,
}
ROOT = Path(__file__).resolve().parents[1]
PARAMS_PATH = ROOT / "config/params_v2.json"     # tham số thuật toán v2 (đầu vào)
RESULTS = ROOT / "results/v2"                    # bảng số liệu
FIGURES = RESULTS / "figures"                    # hình


def load_params_v2(path=PARAMS_PATH):
    path = Path(path)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))["params"]
    # Tham số tạm trong khi chưa có kết quả tune hoặc DEFAULT_V2 của RTL.
    return getattr(kalman_ref, "DEFAULT_V2", {
        "DT": 1.0, "R": 50.0, "Q_PP": 0.25, "Q_PV": 0.5, "Q_VV": 1.0,
        "PV0": 100.0, "GATE": 13.8155, "MAX_REJ": 3,
    })


def metric_masks(meas):
    """Tính mặt nạ chấm điểm chung cho v1 và v2 theo trục thời gian."""
    valid = np.isfinite(meas).all(axis=-1)
    return valid, np.logical_or.accumulate(valid, axis=-1)


def kalman_f64_v2(meas, params):
    """Nhận N×2 phép đo, trả trạng thái N×4 và cờ gate N.

    Mẫu v2 hợp lệ khi cả hai tọa độ hữu hạn. Mẫu thiếu sau khởi tạo
    chỉ predict và giữ nguyên bộ đếm reject.
    """
    measurements = np.asarray(meas, dtype=np.float64)
    if measurements.shape == (0,):
        measurements = measurements.reshape(0, 2)
    if measurements.ndim != 2 or measurements.shape[1] != 2:
        raise ValueError("meas phải có kích thước N×2")
    return _filter(measurements, params)


def _filter(meas, params):
    """Cùng phép tính cho từng track và cho lô candidate × seed của tuner."""
    dt, r = params["DT"], params["R"]
    q_pp, q_pv, q_vv = (params[key] for key in ("Q_PP", "Q_PV", "Q_VV"))
    pv0, gate, max_rej = (params[key] for key in ("PV0", "GATE", "MAX_REJ"))
    legacy = params.get("LEGACY_INIT", False)
    gate_enabled = (gate > 0) & np.isfinite(gate)
    batch = np.broadcast_shapes(
        meas.shape[:-2], np.shape(dt), np.shape(r), np.shape(q_pp),
        np.shape(q_pv), np.shape(q_vv), np.shape(pv0), np.shape(gate),
        np.shape(max_rej),
    )
    n = meas.shape[-2]
    states = np.empty((n, *batch, 4))
    decisions = np.empty((n, *batch), dtype=bool)
    position = np.zeros((*batch, 2))
    velocity = np.zeros_like(position)
    pp0 = pv0 if legacy else r
    pp, pv, vv = pp0, 0.0, pv0
    tracked = np.full(batch, legacy)
    reject_count = np.zeros(batch, dtype=int)
    dt_axis = np.expand_dims(dt, -1)

    # Hai trục có cùng P và cùng quyết định update, nên dùng chung khối P 2×2.
    for k, z in enumerate(np.moveaxis(meas, -2, 0)):
        valid = ~np.isnan(z[..., 0]) if legacy else np.isfinite(z).all(axis=-1)
        initialize = ~tracked & valid
        position = position + dt_axis * velocity
        pp_pred = pp + 2 * dt * pv + dt * dt * vv + q_pp
        pv_pred = pv + dt * vv + q_pv
        vv_pred = vv + q_vv
        inv_s = np.reciprocal(pp_pred + r)
        innovation = np.where(valid[..., None], z - position, 0.0)
        d2 = np.sum(innovation * innovation, axis=-1) * inv_s
        gated = tracked & valid & gate_enabled & (d2 > gate) & (reject_count < max_rej)
        update = tracked & valid & ~gated

        kp, kv = pp_pred * inv_s, pv_pred * inv_s
        correction = np.where(update[..., None], innovation, 0.0)
        position = np.where(initialize[..., None], z, position + kp[..., None] * correction)
        velocity = velocity + kv[..., None] * correction
        pp = np.where(tracked, pp_pred - np.where(update, kp * pp_pred, 0.0), pp0)
        pv = np.where(tracked, pv_pred - np.where(update, kv * pp_pred, 0.0), 0.0)
        vv = np.where(tracked, vv_pred - np.where(update, kv * pv_pred, 0.0), pv0)

        tracked |= initialize
        reject_count = np.where(gated, reject_count + 1,
                                np.where(update | initialize, 0, reject_count))
        states[k, ..., 0::2] = position
        states[k, ..., 1::2] = velocity
        decisions[k] = gated
    return np.moveaxis(states, 0, -2), np.moveaxis(decisions, 0, -1)
