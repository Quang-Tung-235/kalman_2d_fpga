"""
board_run.py — Chạy các bộ test vector (tc02..tc06, tc08..tc11) trên BOARD THẬT qua UART

  python board_run.py COM8 tc02_cv tc04_occlusion     (một vài kịch bản)
  python board_run.py COM8 all                        (cả 9 kịch bản; tc11_long 1000 mẫu)

  Mỗi kịch bản: nhắc nhấn KEY0 (reset: v2 khởi tạo track từ phép đo hợp lệ đầu tiên), gửi từng mẫu đo đúng bit
  như file <tc>_meas.hex, nhận 19 byte, đo thời gian vòng PC -> FPGA -> PC.
  Ghi  tb/vectors/<tc>_board.txt  mỗi dòng "x vx y vy rt_us"  rồi so bằng compare.py --board.

  Lưu ý: thời gian vòng đo trên PC gồm cả độ trễ USB của mạch USB-UART (vài ms),
  nên lớn hơn con số 2,6 ms của mô phỏng (chỉ tính thời gian truyền trên dây).
"""
import os
import struct
import sys
import time
from functools import reduce
from operator import xor

from pathlib import Path as _P

import serial

sys.path[:0] = [str(_P(__file__).resolve().parents[2] / d) for d in ("model", "scripts")]   # model/, scripts/
import compare  # noqa: E402

VEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tb', 'vectors')   # <repo>/tb/vectors
ALL = ['tc02_cv', 'tc03_zigzag', 'tc04_occlusion', 'tc05_outlier', 'tc06_circle',
       'tc08_turn_occl', 'tc09_circle_outlier', 'tc10_accel', 'tc11_long']


def packet_raw(xb, yb):
    """Gói 11 byte từ 2 số 32 bit dạng thô (giữ nguyên bit, kể cả NaN)"""
    pay = struct.pack('<II', xb, yb)
    return b'\xAA\x55' + pay + bytes([reduce(xor, pay)])


def read_reply(ser):
    r = ser.read(19)
    if len(r) != 19 or r[0] != 0x55 or r[1] != 0xAA or reduce(xor, r[2:18]) != r[18]:
        return None
    return ['%08x' % v for v in struct.unpack('<4I', r[2:18])]


def run(ser, tc):
    meas = [l.split() for l in open(os.path.join(VEC, tc + '_meas.hex')) if l.strip()]
    input('\n[%s] Nhấn KEY0 trên board để reset, rồi nhấn Enter...' % tc)
    ser.reset_input_buffer()
    rows, lost = [], 0
    for xh, yh in meas:
        t0 = time.perf_counter()
        ser.write(packet_raw(int(xh, 16), int(yh, 16)))
        got = read_reply(ser)
        rt = (time.perf_counter() - t0) * 1e6
        if got is None:
            lost += 1
            print('  mẫu %d: không nhận được gói trả về hợp lệ' % len(rows))
            break                                   # mất đồng bộ -> các mẫu sau vô nghĩa
        rows.append(got + ['%.0f' % rt])
    with open(os.path.join(VEC, tc + '_board.txt'), 'w') as f:
        for r in rows:
            f.write(' '.join(r) + '\n')
    rts = [float(r[4]) / 1000 for r in rows]
    if rts:
        print('  %d/%d mẫu nhận đủ | vòng PC->FPGA->PC: min %.2f, TB %.2f, max %.2f ms'
              % (len(rows), len(meas), min(rts), sum(rts) / len(rts), max(rts)))
    return lost == 0 and compare.main(tc, VEC, 'board')


def main(port, tcs):
    ser = serial.Serial(port, 115200, timeout=0.5)
    ok = [run(ser, tc) for tc in tcs]
    ser.close()
    print('\nKẾT QUẢ BOARD:', 'ĐẠT' if all(ok) else 'CHƯA ĐẠT')
    return all(ok)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    tcs = ALL if sys.argv[2] == 'all' else sys.argv[2:]
    sys.exit(0 if main(sys.argv[1], tcs) else 1)
