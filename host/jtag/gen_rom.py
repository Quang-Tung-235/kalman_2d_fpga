"""
gen_rom.py — Tạo nội dung ROM cho chế độ tự kiểm tra trên chip (kf_jtag_top.v)

  python host/jtag/gen_rom.py

  Đọc (chỉ đọc) từ project KF:  tb/vectors/<tc>_meas.hex, <tc>_exp.hex, <tc>_hw.txt
  Ghi:  fpga/de2i150/jtag_selftest/rom_meas.hex   mỗi dòng 84 bit = {2'b0, last, rst, lat_sim[15:0], z_y, z_x}
        fpga/de2i150/jtag_selftest/rom_exp.hex    mỗi dòng 128 bit = {vy, y, vx, x}  (mô hình FP32 Python)
"""
import os
import sys

from common import KF_VEC, PROJ, TCS, load_rows


def main():
    out_dir = PROJ['kf'][1]
    os.makedirs(out_dir, exist_ok=True)
    meas_lines, exp_lines = [], []
    total = sum(len(load_rows(os.path.join(KF_VEC, tc + '_meas.hex'), 2)) for tc in TCS)
    k = 0
    lats = []
    for tc in TCS:
        meas = load_rows(os.path.join(KF_VEC, tc + '_meas.hex'), 2)
        exp = load_rows(os.path.join(KF_VEC, tc + '_exp.hex'), 4)
        sim = load_rows(os.path.join(KF_VEC, tc + '_hw.txt'), 5)
        if not (len(meas) == len(exp) == len(sim)):
            sys.exit('%s: số dòng meas/exp/hw không khớp' % tc)
        for i, (m, e, s) in enumerate(zip(meas, exp, sim)):
            rst = 1 if i == 0 else 0
            last = 1 if k == total - 1 else 0
            top = (last << 1) | rst
            lat = int(s[4])
            lats.append(lat)
            meas_lines.append('%01x%04x%s%s' % (top, lat, m[1], m[0]))
            exp_lines.append('%s%s%s%s' % (e[3], e[2], e[1], e[0]))
            k += 1
    if total > 512:
        sys.exit('Quá 512 mẫu, cần tăng độ sâu ROM trong kf_jtag_top.v')
    with open(os.path.join(out_dir, 'rom_meas.hex'), 'w') as f:
        f.write('\n'.join(meas_lines) + '\n')
    with open(os.path.join(out_dir, 'rom_exp.hex'), 'w') as f:
        f.write('\n'.join(exp_lines) + '\n')
    print('ROM: %d mẫu (%s), chu kỳ [%d..%d] -> %s' % (total, ', '.join(TCS), min(lats), max(lats), out_dir))


if __name__ == '__main__':
    main()
