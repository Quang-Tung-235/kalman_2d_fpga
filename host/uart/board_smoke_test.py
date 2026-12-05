"""
board_smoke_test.py — Kiểm tra nhanh board sau khi nạp (không cần webcam)

  pip install pyserial numpy
  python board_smoke_test.py COM5          (Windows)   |   python board_smoke_test.py /dev/ttyUSB0

  Nhấn KEY0 (reset) trên board trước khi chạy. Script làm 3 việc:
    1) gửi z = (320, 240)  -> so 19 byte trả về với mô hình FP32 (phải khớp từng bit)
    2) gửi 1 gói sai checksum -> FPGA không được trả lời (LEDR[15] sáng)
    3) gửi NaN (mất vật thể) -> FPGA chỉ dự đoán (LEDR[14] sáng)
"""
import struct
import sys
import time
from functools import reduce
from operator import xor

from pathlib import Path as _P

import serial

sys.path[:0] = [str(_P(__file__).resolve().parents[2] / d) for d in ("model", "scripts")]   # model/, scripts/
from kalman_ref import kalman_hw_f32  # noqa: E402


def packet(x, y, bad=False):
    pay = struct.pack('<ff', x, y)
    cs = reduce(xor, pay) ^ (0xFF if bad else 0)
    return b'\xAA\x55' + pay + bytes([cs])


def read_reply(ser):
    r = ser.read(19)
    if len(r) != 19:
        return None
    if r[0] != 0x55 or r[1] != 0xAA or reduce(xor, r[2:18]) != r[18]:
        print('  header/checksum trả về SAI:', r.hex(' '))
        return None
    return struct.unpack('<4f', r[2:18])


def main(port):
    ser = serial.Serial(port, 115200, timeout=0.1)
    ser.reset_input_buffer()
    seq = [(320.0, 240.0), (float('nan'), float('nan'))]
    exp = kalman_hw_f32(seq)

    print('1) Gửi z = (320, 240)')
    t0 = time.perf_counter()
    ser.write(packet(*seq[0]))
    got = read_reply(ser)
    dt = (time.perf_counter() - t0) * 1e3
    print('  FPGA  :', got, ' (vòng %.2f ms)' % dt)
    print('  Python:', tuple(float(v) for v in exp[0]))
    ok1 = got is not None and all(struct.pack('<f', a) == struct.pack('<f', float(b))
                                  for a, b in zip(got, exp[0]))
    print('  ->', 'KHỚP TỪNG BIT' if ok1 else 'KHÔNG KHỚP')

    print('2) Gửi gói sai checksum')
    ser.write(packet(100.0, 100.0, bad=True))
    ok2 = len(ser.read(19)) == 0
    print('  ->', 'FPGA bỏ qua, đúng (xem LEDR[15] sáng)' if ok2 else 'SAI: FPGA vẫn trả lời')

    print('3) Gửi NaN (mất vật thể)')
    ser.write(packet(*seq[1]))
    got = read_reply(ser)
    print('  FPGA  :', got)
    print('  Python:', tuple(float(v) for v in exp[1]))
    ok3 = got is not None and all(struct.pack('<f', a) == struct.pack('<f', float(b))
                                  for a, b in zip(got, exp[1]))
    print('  ->', 'KHỚP (xem LEDR[14] sáng, LEDR[11:0] = 56)' if ok3 else 'KHÔNG KHỚP')
    print('KẾT QUẢ:', 'ĐẠT' if (ok1 and ok2 and ok3) else 'CHƯA ĐẠT')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'COM5')
