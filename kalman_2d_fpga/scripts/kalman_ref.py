"""
kalman_ref.py — Mô hình tham chiếu cho lõi Kalman 2D trên FPGA

  kalman_hw_f32()      : mô phỏng ĐÚNG từng phép FP32 và thứ tự cộng của RTL v2 (bit-exact)
  kalman_hw_f32_info() : như trên, trả thêm danh sách cờ gated từng mẫu
  kalman_hw_f32_v1()   : mô hình v1 cũ (Q = 1·I4, x0 = 0, P0 = 100·I4, không gate)
  kalman_f64()         : Kalman chuẩn v1 bằng NumPy float64 (giữ nguyên để tương thích)

Mẫu đo bị mất (vật thể bị che) được biểu diễn bằng NaN -> chỉ chạy bước dự đoán.
"""
import struct
import numpy as np

F = np.float32
DT, QD, RD, P0D = F(1.0), F(1.0), F(50.0), F(100.0)

DEFAULT_V2 = {
    'DT': 1.0,
    'R': 50.0,
    'Q_PP': 0.1875,
    'Q_PV': 0.375,
    'Q_VV': 0.75,
    'PV0': 62.5,
    'GATE': 75.0,
    'MAX_REJ': 2,
}


# ---------------------------------------------------------------- tiện ích hex
def f2h(x):
    """float32 -> chuỗi hex 8 ký tự (IEEE-754)"""
    return '%08x' % struct.unpack('<I', struct.pack('<f', float(F(x))))[0]


def h2f(h):
    """chuỗi hex -> float32"""
    return F(struct.unpack('<f', struct.pack('<I', int(h, 16)))[0])


# ------------------------------------------------- các phép toán của phần cứng
def dot4(a, b):
    """1 lượt của mat_mul chế độ 0: ((a0b0 + a1b1) + (a2b2 + a3b3))"""
    p = [F(F(a[k]) * F(b[k])) for k in range(4)]
    return F(F(p[0] + p[1]) + F(p[2] + p[3]))


def dot2(a0, b0, a1, b1):
    """nửa lượt của mat_mul chế độ 1/2: (a0b0 + a1b1)"""
    return F(F(F(a0) * F(b0)) + F(F(a1) * F(b1)))


def matmul_hw(A, B):
    """4x4 · 4x4 (hoặc 4x4 · 4x1 khi B có 1 cột) theo từng lượt dot4"""
    rows, cols = len(A), len(B[0])
    return [[dot4(A[i], [B[k][j] for k in range(4)]) for j in range(cols)] for i in range(rows)]


def kalman_hw_f32_info(meas, params=None):
    """
    Mô phỏng bit-exact RTL v2.
    meas   : danh sách (zx, zy); tọa độ không hữu hạn = mất mẫu.
    params : dict tham số (mặc định DEFAULT_V2).
    Trả về : (states, gated) với states = list [x, vx, y, vy] (float32), gated = list bool.
    """
    p = dict(DEFAULT_V2)
    if params is not None:
        p.update(params)

    dt   = F(p['DT'])
    rd   = F(p['R'])
    q_pp = F(p['Q_PP'])
    q_pv = F(p['Q_PV'])
    q_vv = F(p['Q_VV'])
    pv0  = F(p['PV0'])
    gate_raw = p['GATE']
    gate = F(0.0) if gate_raw is None else F(gate_raw)
    max_rej = max(0, min(65535, int(p['MAX_REJ'])))
    gate_en = (not np.isnan(gate)) and (not np.isinf(gate)) and (float(gate) > 0.0)

    A = [[F(1), dt, F(0), F(0)], [F(0), F(1), F(0), F(0)],
         [F(0), F(0), F(1), dt], [F(0), F(0), F(0), F(1)]]
    At = [[A[j][i] for j in range(4)] for i in range(4)]
    Q = [[q_pp, q_pv, F(0), F(0)],
         [q_pv, q_vv, F(0), F(0)],
         [F(0), F(0), q_pp, q_pv],
         [F(0), F(0), q_pv, q_vv]]

    x = [F(0)] * 4
    P = [[(rd if i in (0, 2) else pv0) if i == j else F(0) for j in range(4)] for i in range(4)]
    trk = False
    rej_cnt = 0

    out = []
    gated_list = []

    for zx, zy in meas:
        zx, zy = F(zx), F(zy)
        mv = np.isfinite(zx) and np.isfinite(zy)

        if not trk:
            if mv:
                x = [zx, F(0), zy, F(0)]
                P = [[(rd if i in (0, 2) else pv0) if i == j else F(0) for j in range(4)] for i in range(4)]
                trk = True
                rej_cnt = 0
            out.append(list(x))
            gated_list.append(False)
            continue

        # Bước 1: x̂⁻ = A·x̂ ; A·P
        xp = [dot4(A[i], x) for i in range(4)]
        AP = matmul_hw(A, P)
        # Bước 2: P⁻ = (AP)·Aᵀ + Q
        APAt = matmul_hw(AP, At)
        Pp = [[F(APAt[i][j] + Q[i][j]) for j in range(4)] for i in range(4)]

        if not mv:
            x, P = xp, Pp
            out.append(list(x))
            gated_list.append(False)
            continue

        # Bước 3: S = HP⁻Hᵀ + R ; e = z − Hx̂⁻
        S00 = F(Pp[0][0] + rd)
        S11 = F(Pp[2][2] + rd)
        ex = F(zx - xp[0])
        ey = F(zy - xp[2])

        # Bước 4: S⁻¹ = diag(1/S00, 1/S11) ; ex², ey² qua mm1 mode 0
        Si0 = F(F(1.0) / S00)
        Si1 = F(F(1.0) / S11)
        ex2 = dot4([ex, F(0), F(0), F(0)], [ex, F(0), F(0), F(0)])
        ey2 = dot4([F(0), ey, F(0), F(0)], [F(0), ey, F(0), F(0)])

        # Bước 5: K = P⁻Hᵀ · S⁻¹ (chế độ 1) ; d² = ex²·Si0 + ey²·Si1 (mm1 chế độ 0)
        PHt = [[Pp[i][0], Pp[i][2]] for i in range(4)]
        K = [[dot2(PHt[i][0], Si0, PHt[i][1], F(0)),
              dot2(PHt[i][0], F(0), PHt[i][1], Si1)] for i in range(4)]
        d2 = dot4([ex2, ey2, F(0), F(0)], [Si0, Si1, F(0), F(0)])

        d2_invalid = not np.isfinite(d2)
        do_gate = not d2_invalid and gate_en and d2 > gate and rej_cnt < max_rej
        if d2_invalid or do_gate:
            x, P = xp, Pp
            if do_gate:
                rej_cnt += 1
            out.append(list(x))
            gated_list.append(True)
            continue

        # Bước 6: x̂ = x̂⁻ + K·e ; P = P⁻ − (KH)P⁻
        rej_cnt = 0
        Ke = [dot2(K[i][0], ex, K[i][1], ey) for i in range(4)]
        x = [F(xp[i] + Ke[i]) for i in range(4)]
        KH = [[K[i][0], F(0), K[i][1], F(0)] for i in range(4)]
        KHP = matmul_hw(KH, Pp)
        P = [[F(Pp[i][j] - KHP[i][j]) for j in range(4)] for i in range(4)]
        out.append(list(x))
        gated_list.append(False)

    return out, gated_list


def kalman_hw_f32(meas, params=None):
    """Trả trạng thái float32 [x, vx, y, vy] theo mẫu; tọa độ không hữu hạn là mất mẫu."""
    return kalman_hw_f32_info(meas, params)[0]


def kalman_hw_f32_v1(meas):
    """Phiên bản v1 cũ: Q = 1·I4, x0 = 0, P0 = 100·I4, không gate."""
    A = [[F(1), DT, F(0), F(0)], [F(0), F(1), F(0), F(0)],
         [F(0), F(0), F(1), DT], [F(0), F(0), F(0), F(1)]]
    At = [[A[j][i] for j in range(4)] for i in range(4)]
    x = [F(0)] * 4
    P = [[P0D if i == j else F(0) for j in range(4)] for i in range(4)]
    out = []
    for zx, zy in meas:
        zx, zy = F(zx), F(zy)
        xp = [dot4(A[i], x) for i in range(4)]
        AP = matmul_hw(A, P)
        APAt = matmul_hw(AP, At)
        Pp = [[F(APAt[i][j] + (QD if i == j else F(0))) for j in range(4)] for i in range(4)]
        if np.isnan(zx):
            x, P = xp, Pp
            out.append(list(x))
            continue
        S00, S11 = F(Pp[0][0] + RD), F(Pp[2][2] + RD)
        det = dot4([S00, 0, 0, 0], [S11, 0, 0, 0])
        Si0, Si1 = F(S11 / det), F(S00 / det)
        PHt = [[Pp[i][0], Pp[i][2]] for i in range(4)]
        K = [[dot2(PHt[i][0], Si0, PHt[i][1], F(0)),
              dot2(PHt[i][0], F(0), PHt[i][1], Si1)] for i in range(4)]
        Kz = [dot2(K[i][0], zx, K[i][1], zy) for i in range(4)]
        Hx = [xp[0], xp[2]]
        KHx = [dot2(K[i][0], Hx[0], K[i][1], Hx[1]) for i in range(4)]
        KH = [[K[i][0], F(0), K[i][1], F(0)] for i in range(4)]
        KHP = matmul_hw(KH, Pp)
        P = [[F(Pp[i][j] - KHP[i][j]) for j in range(4)] for i in range(4)]
        dz = [F(Kz[i] - KHx[i]) for i in range(4)]
        x = [F(xp[i] + dz[i]) for i in range(4)]
        out.append(list(x))
    return out


def kalman_f64(meas):
    """Kalman chuẩn float64 (công thức 1–5 của bài báo)."""
    A = np.array([[1, 1, 0, 0], [0, 1, 0, 0], [0, 0, 1, 1], [0, 0, 0, 1]], float)
    H = np.array([[1, 0, 0, 0], [0, 0, 1, 0]], float)
    Q, R = np.eye(4) * 1.0, np.eye(2) * 50.0
    x, P = np.zeros(4), np.eye(4) * 100.0
    out = []
    for zx, zy in meas:
        x = A @ x
        P = A @ P @ A.T + Q
        if not np.isnan(zx):
            K = P @ H.T @ np.linalg.inv(H @ P @ H.T + R)
            x = x + K @ (np.array([zx, zy]) - H @ x)
            P = P - K @ H @ P
        out.append(x.copy())
    return out
