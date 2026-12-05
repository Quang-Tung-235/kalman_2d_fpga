"""
gen_fp_vectors.py — Vector kiểm tra từng khối số thực (TC-01, bit-exact với NumPy float32)

  Mỗi dòng: "OP AAAAAAAA BBBBBBBB YYYYYYYY"   OP: 0 nhân, 1 cộng, 2 trừ, 3 chia
  Kết quả mong đợi tính bằng NumPy float32 (IEEE-754, round-to-nearest-even),
  rồi ép subnormal về 0 cho giống phần cứng (flush-to-zero).
"""
import os
import struct
import numpy as np

OUT = os.path.join(os.path.dirname(__file__), '..', 'tb', 'vectors', 'fp_vectors.hex')
rng = np.random.default_rng(7)
TINY = np.float32(2.0 ** -126)


def u32(x):
    return struct.unpack('<I', struct.pack('<f', float(x)))[0]


def ftz(x):
    x = np.float32(x)
    if x != 0 and abs(x) < TINY and np.isfinite(x):
        return np.float32(np.copysign(0.0, x))
    return x


def rnd(n, emin, emax):
    """n số float32 bình thường: dấu ngẫu nhiên, mũ trong [emin, emax], phân số ngẫu nhiên"""
    s = rng.integers(0, 2, n)
    e = rng.integers(emin, emax + 1, n) + 127
    f = rng.integers(0, 1 << 23, n)
    bits = (s << 31) | (e << 23) | f
    return bits.astype(np.uint32).view(np.float32)


def main():
    rows = []
    N = 40000
    with np.errstate(all='ignore'):
        # nhân, chia: mũ [-60, 60] -> kết quả không tràn, không subnormal
        for op in (0, 3):
            a, b = rnd(N, -60, 60), rnd(N, -60, 60)
            for x, y in zip(a, b):
                r = x * y if op == 0 else x / y
                rows.append((op, x, y, ftz(r)))
        # cộng, trừ: mũ ngẫu nhiên + các ca khó (cùng mũ, lệch 1, 2, gần triệt tiêu, lệch > 27)
        for op in (1, 2):
            a, b = rnd(N, -30, 30), rnd(N, -30, 30)
            c = rnd(N, 0, 0)
            near = (c.view(np.uint32) ^ rng.integers(0, 4, N).astype(np.uint32)).view(np.float32)
            d1 = rnd(N, 0, 2)
            far = rnd(N, -40, -28)
            pairs = list(zip(a, b)) + list(zip(c, near)) + list(zip(c, -near)) \
                + list(zip(c, d1)) + list(zip(c, far))
            for x, y in pairs:
                r = x + y if op == 1 else x - y
                rows.append((op, x, y, ftz(r)))
        # giá trị đặc biệt
        sp = np.array([0.0, -0.0, 1.0, -1.0, 2.0, 0.5, np.inf, -np.inf, np.nan,
                       3.4e38, -3.4e38, 1.2e-38], np.float32)
        for op in range(4):
            for x in sp:
                for y in sp:
                    if op == 0:
                        r = x * y
                    elif op == 1:
                        r = x + y
                    elif op == 2:
                        r = x - y
                    else:
                        r = x / y if y != 0 or x != 0 or np.isnan(x) else np.float32(np.nan)
                        if y == 0 and x != 0 and not np.isnan(x):
                            r = np.float32(np.copysign(np.inf, x) * np.copysign(1.0, y))
                    rows.append((op, x, y, ftz(r)))
    with open(OUT, 'w') as f:
        for op, x, y, r in rows:
            f.write('%d %08x %08x %08x\n' % (op, u32(x), u32(y), u32(r)))
    print('%d vector -> %s' % (len(rows), OUT))


if __name__ == '__main__':
    main()
