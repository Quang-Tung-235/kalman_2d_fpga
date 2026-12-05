"""
run_tests.py — Điều phối toàn bộ bài test DE2i-150 chỉ qua USB-Blaster (không cần USB-UART)

  python host/jtag/run_tests.py check             kiểm tra driver USB-Blaster + chuỗi JTAG
  python host/jtag/run_tests.py build [io|kf|all] tạo ROM + project Quartus + biên dịch (.sof)
  python host/jtag/run_tests.py io [--sec 40] [--no-visual]
                                                nạp io_test.sof, test LED/HEX/SW/KEY/clock
  python host/jtag/run_tests.py kf                nạp kf_jtag.sof, chạy 400 mẫu qua JTAG + tự kiểm tra
  python host/jtag/run_tests.py all               check -> io -> kf
  Thêm --no-program để bỏ bước nạp (khi board đã có sẵn đúng file .sof).
"""
import os
import re
import sys
import time
from collections import Counter

from common import KF_VEC, PROJ, QDIR, RES, TCL, TCS, load_rows, qexe, run


# ------------------------------------------------------------------ check
def usb_blaster_status():
    """Trạng thái thiết bị USB-Blaster trong Windows (Code 39 = driver bị chặn)."""
    ps = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_09FB' } | "
          "ForEach-Object { $c = ($_ | Get-PnpDeviceProperty -KeyName DEVPKEY_Device_ProblemCode).Data; "
          "\"$($_.Status)|$c|$($_.FriendlyName)\" }")
    _, out = run(['powershell', '-NoProfile', '-Command', ps], capture=True)
    return [l.split('|') for l in out.splitlines() if l.count('|') == 2]


def jtag_chain():
    """-> (tên cáp, chỉ số EP4CGX150 trên chuỗi) hoặc (None, None)."""
    code, out = run([qexe('jtagconfig')], capture=True)
    cable, idx, n = None, None, 0
    for line in out.splitlines():
        m = re.match(r'^\s*\d+\)\s*(.+?)\s*$', line)
        if m and cable is None:
            cable = m.group(1)
            continue
        if cable and re.match(r'^\s+[0-9A-Fa-f]{8}\s+\S', line):
            n += 1
            if 'EP4CGX150' in line.upper() and idx is None:
                idx = n
    return cable, idx, out


def check(verbose=True):
    print('== Kiểm tra USB-Blaster ==')
    devs = usb_blaster_status()
    if not devs:
        print('  Windows không thấy USB-Blaster: kiểm tra cáp USB và nguồn board.')
    for st, code, name in devs:
        print('  %s: trạng thái %s, mã lỗi %s' % (name, st, code or '0'))
        if code == '39':
            print('  -> Windows 11 đang CHẶN driver USB-Blaster cũ (Quartus 13.0, 2013).\n'
                  '     Xem README.md mục "Sửa driver USB-Blaster" để cài driver mới.')
    cable, idx, out = jtag_chain()
    if verbose:
        print('  jtagconfig:\n    ' + '\n    '.join(out.strip().splitlines()))
    if cable and idx:
        print('  OK: cáp "%s", FPGA EP4CGX150 ở vị trí @%d' % (cable, idx))
        return cable, idx
    print('  CHƯA SẴN SÀNG: chưa thấy chip EP4CGX150 qua JTAG.')
    return None, None


# ------------------------------------------------------------------ build
def build(which):
    import gen_rom
    targets = ['io', 'kf'] if which == 'all' else [which]
    if 'kf' in targets:
        gen_rom.main()
    for t in targets:
        name, d = PROJ[t]
        if run([qexe('quartus_sh'), '-t', 'create_project.tcl'], cwd=d)[0]:
            sys.exit('Lỗi tạo project %s' % name)
        print('\n== Biên dịch %s (vài phút) ==' % name)
        t0 = time.time()
        code, out = run([qexe('quartus_sh'), '--flow', 'compile', name], cwd=d, capture=True)
        print('\n'.join(l for l in out.splitlines()
                        if l.startswith(('Error', 'Critical Warning')) or 'were successful' in l
                        or 'was successful' in l or 'unsuccessful' in l))
        if code:
            sys.exit('Biên dịch %s THẤT BẠI (xem %s\\output_files\\*.rpt)' % (name, d))
        print('  -> %s (%.0f s)' % (sof_path(t), time.time() - t0))
        print_summary(t)


def sof_path(t):
    name, d = PROJ[t]
    return os.path.join(d, 'output_files', name + '.sof')


def print_summary(t):
    name, d = PROJ[t]
    try:
        fit = open(os.path.join(d, 'output_files', name + '.fit.summary')).read()
        sta = open(os.path.join(d, 'output_files', name + '.sta.summary')).read()
    except OSError:
        return
    for key in ('Total logic elements', 'Total memory bits', 'Embedded Multiplier'):
        m = re.search(key + r'.*', fit)
        if m:
            print('  ' + m.group(0).strip())
    m = re.search(r"Slow 1200mV 85C Model Setup 'CLOCK_50'\s*\nSlack : (\S+)", sta)
    if m:
        print('  Slack setup CLOCK_50 (50 MHz): %s ns %s' % (m.group(1), '(đạt)' if float(m.group(1)) >= 0 else '(KHÔNG ĐẠT)'))


# ------------------------------------------------------------------ program
def program(t, cable, idx):
    sof = sof_path(t)
    if not os.path.exists(sof):
        sys.exit('Chưa có %s -> chạy: python host/jtag/run_tests.py build %s' % (sof, t))
    print('== Nạp %s ==' % os.path.basename(sof))
    code, out = run([qexe('quartus_pgm'), '-c', cable, '-m', 'JTAG', '-o', 'p;%s@%d' % (sof, idx)],
                    capture=True)
    if code:
        print(out)
        sys.exit('Nạp FPGA thất bại')
    print('  OK')
    time.sleep(0.5)


def stp(script, *args):
    return run([qexe('quartus_stp'), '-t', os.path.join(TCL, script)] + list(args))[0]


# ------------------------------------------------------------------ test io
def test_io(sec, visual):
    print('\n== BÀI TEST 1: phần cứng board qua JTAG ==')
    print('  Chuẩn bị nhìn board. Ở bước [4] hãy gạt LÊN-XUỐNG cả 18 SW và nhấn từng KEY0..KEY3.')
    out = os.path.join(RES, 'io_test.txt')
    code = stp('io_test.tcl', str(sec), '0' if visual else '1', out)
    print('  Ghi kết quả: %s' % out)
    return code == 0


# ------------------------------------------------------------------ test kf
def test_kf():
    print('\n== BÀI TEST 2A: PC gửi 400 mẫu qua JTAG -> lõi Kalman trên chip -> PC ==')
    job = os.path.join(RES, 'kf_job.txt')
    out = os.path.join(RES, 'kf_host_out.txt')
    spans = []
    with open(job, 'w') as f:
        for tc in TCS:
            meas = load_rows(os.path.join(KF_VEC, tc + '_meas.hex'), 2)
            spans.append((tc, len(meas)))
            for i, (zx, zy) in enumerate(m[:2] for m in meas):
                f.write('%d %s %s\n' % (1 if i == 0 else 0, zx, zy))
    t0 = time.time()
    if stp('kf_host.tcl', job, out):
        return False
    wall = time.time() - t0
    rows = load_rows(out, 7)

    lines, ok_all, k = [], True, 0
    tot_same = tot_lat = tot_n = 0
    lat_hist, rts = Counter(), []
    for tc, n in spans:
        hw = rows[k:k + n]
        k += n
        exp = load_rows(os.path.join(KF_VEC, tc + '_exp.hex'), 4)
        sim = load_rows(os.path.join(KF_VEC, tc + '_hw.txt'), 5)
        same = sum(1 for a, b in zip(hw, exp) if a[:4] == b[:4])
        same_sim = sum(1 for a, b in zip(hw, sim) if a[:4] == b[:4])
        lat_ok = sum(1 for a, b in zip(hw, sim) if int(a[4]) == int(b[4]))
        lat_hist.update(int(a[4]) for a in hw)
        rts += [int(a[6]) for a in hw]
        tot_same += same; tot_lat += lat_ok; tot_n += n
        ok = len(hw) == n and same == n and lat_ok == n
        ok_all &= ok
        lines.append('%-15s mẫu=%3d | bit-exact so mô hình FP32: %3d/%3d | so ModelSim: %3d/%3d '
                     '| số chu kỳ khớp mô phỏng: %3d/%3d | %s'
                     % (tc, n, same, n, same_sim, n, lat_ok, n, 'ĐẠT' if ok else 'LỖI'))
        with open(os.path.join(RES, tc + '_jtag.txt'), 'w') as f:
            for a in hw:
                f.write(' '.join(a[:5]) + '\n')
    hist = ', '.join('%d chu kỳ (%.2f µs) x %d mẫu' % (c, c * 0.02, m) for c, m in sorted(lat_hist.items()))
    lines.append('TỔNG: bit-exact %d/%d | số chu kỳ khớp mô phỏng %d/%d' % (tot_same, tot_n, tot_lat, tot_n))
    lines.append('Độ trễ đo bằng phần cứng @50 MHz: ' + hist)
    if rts:
        lines.append('Vòng PC->FPGA->PC qua JTAG: TB %.1f ms/mẫu (tổng %.1f s; giới hạn bởi USB-Blaster, '
                     'không phải lõi)' % (sum(rts) / len(rts) / 1000, wall))
    print('\n'.join('  ' + l for l in lines))

    print('\n== BÀI TEST 2B: tự kiểm tra trên chip (ROM 400 mẫu, chạy liên tục ở 50 MHz) ==')
    st_out = os.path.join(RES, 'kf_selftest.txt')
    if stp('kf_selftest.tcl', st_out):
        return False
    st = dict(l.split() for l in open(st_out) if l.strip())
    st = {a: int(b) for a, b in st.items()}
    st_ok = st['pass'] == 1 and st['n_match'] == st['n_done'] == tot_n
    tclk = st['total_clk']
    st_lines = [
        'Mẫu chạy: %d | khớp bit: %d/%d | số chu kỳ khớp mô phỏng: %d/%d | %s'
        % (st['n_done'], st['n_match'], st['n_done'], st['n_latok'], st['n_done'], 'ĐẠT' if st_ok else 'LỖI'),
        'Độ trễ/mẫu: min %d, max %d chu kỳ | tổng %d clock = %.1f µs cho %d mẫu (%.0f mẫu/s)'
        % (st['lat_min'], st['lat_max'], tclk, tclk * 0.02, st['n_done'], st['n_done'] / (tclk * 20e-9)),
    ]
    if st['first_bad'] != 0xFFFF:
        st_lines.append('Mẫu lỗi đầu tiên: #%d' % st['first_bad'])
    print('\n'.join('  ' + l for l in st_lines))

    with open(os.path.join(RES, 'report_kf.txt'), 'w', encoding='utf-8') as f:
        f.write('Lõi Kalman trên DE2i-150, giao tiếp qua USB-Blaster (JTAG) — %s\n\n' % time.strftime('%Y-%m-%d %H:%M'))
        f.write('[2A] PC điều khiển từng mẫu\n' + '\n'.join(lines) + '\n\n')
        f.write('[2B] Tự kiểm tra trên chip\n' + '\n'.join(st_lines) + '\n')
    print('\n  Báo cáo: %s' % os.path.join(RES, 'report_kf.txt'))
    return ok_all and st_ok


# ------------------------------------------------------------------ main
def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('check', 'build', 'io', 'kf', 'all'):
        print(__doc__)
        return 2
    os.makedirs(RES, exist_ok=True)
    cmd, prog = a[0], '--no-program' not in a
    if cmd == 'build':
        build(a[1] if len(a) > 1 and a[1] in ('io', 'kf', 'all') else 'all')
        return 0
    cable, idx = check(verbose=(cmd == 'check'))
    if cmd == 'check':
        return 0 if cable else 1
    if not cable:
        return 1
    ok = True
    if cmd in ('io', 'all'):
        sec = int(a[a.index('--sec') + 1]) if '--sec' in a else 40
        if prog:
            program('io', cable, idx)
        ok &= test_io(sec, '--no-visual' not in a)
    if cmd in ('kf', 'all'):
        if prog:
            program('kf', cable, idx)
        ok &= test_kf()
    print('\nKẾT QUẢ:', 'ĐẠT' if ok else 'CHƯA ĐẠT')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
