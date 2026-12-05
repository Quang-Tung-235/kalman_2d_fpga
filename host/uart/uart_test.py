"""
uart_test.py — Test toàn bộ hệ thống Kalman trên DE2i-150 qua USB-UART (CP2102), tự động

  python host/uart/uart_test.py [COMx]          (bỏ trống -> tự tìm CP210x)

  Dùng (chỉ đọc) từ project KF: fpga/de2i150/uart_top/output_files/kalman_de2i_150.sof, model/kalman_ref.py,
  tb/vectors/*. Reset lõi giữa các bài bằng cách NẠP LẠI .sof qua USB-Blaster (thay cho nhấn KEY0).

  T1  Khói (smoke): 1 mẫu bit-exact, gói sai checksum bị bỏ, byte rác + header lặp vẫn đồng bộ,
      NaN -> chỉ dự đoán; trạng thái lõi không bị ảnh hưởng bởi gói lỗi.
  T2  5 kịch bản (400 mẫu): bit-exact vs mô hình FP32 + ModelSim, sai lệch float64, RMSE, thời gian vòng.
  T3  Stress 2000 mẫu ngẫu nhiên (có ~5 % NaN): bit-exact vs mô hình FP32.
  T4  Streaming (gửi liên tục không chờ trả lời): thông lượng tối đa của đường UART, bit-exact.
  Ghi kết quả vào results/: report_uart.md, <tc>_board.txt, <tc>_board.png
"""
import os
import random
import shutil
import struct
import subprocess
import sys
import time
from functools import reduce
from operator import xor

sys.dont_write_bytecode = True                       # không ghi __pycache__ vào project KF
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))   # host/
KF = os.path.abspath(os.path.join(ROOT, '..'))         # gốc repo (file này ở host/uart/)
sys.path[:0] = [os.path.join(KF, 'model'), os.path.join(KF, 'scripts')]

import numpy as np                                   # noqa: E402
import serial                                        # noqa: E402
import serial.tools.list_ports                       # noqa: E402
from kalman_ref import h2f, kalman_f64, kalman_hw_f32   # noqa: E402

SOF = os.path.join(KF, 'fpga', 'de2i150', 'uart_top', 'output_files', 'kalman_de2i_150.sof')
VEC = os.path.join(KF, 'tb', 'vectors')
RES = os.path.join(KF, 'results', 'v2', 'board_uart')
TCS = ['tc02_cv', 'tc03_zigzag', 'tc04_occlusion', 'tc05_outlier', 'tc06_circle']
BAUD = 115200
T_BIT = 1.0 / BAUD
CORE_CYC, CORE_CYC_LOST = 152, 56                    # đo trên chip bằng JTAG (host/jtag, v1)

QBIN = next((p for p in (os.environ.get('QUARTUS_BIN', ''), r'C:\altera\13.0sp1\quartus\bin64',
                         r'C:\altera\13.0sp1\quartus\bin')
             if p and os.path.exists(os.path.join(p, 'quartus_pgm.exe'))), None)

log_lines = []


def log(s=''):
    print(s, flush=True)
    log_lines.append(s)


# ------------------------------------------------------------------ tiện ích
def find_port():
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x10C4:
            return p.device
    sys.exit('Không thấy CP210x (VID 10C4). Kiểm tra cáp USB / driver.')


def f2b(v):
    return struct.unpack('<I', struct.pack('<f', float(np.float32(v))))[0]


def pkt_bits(xb, yb, bad=False):
    pay = struct.pack('<II', xb, yb)
    return b'\xAA\x55' + pay + bytes([reduce(xor, pay) ^ (0xFF if bad else 0)])


def pkt(x, y, bad=False):
    return pkt_bits(f2b(x), f2b(y), bad)


def parse(r):
    if len(r) != 19 or r[0] != 0x55 or r[1] != 0xAA or reduce(xor, r[2:18]) != r[18]:
        return None
    return list(struct.unpack('<4I', r[2:18]))


def model_bits(seq):
    return [[f2b(v) for v in row] for row in kalman_hw_f32(seq)]


class Board:
    def __init__(self, port):
        self.port = port
        self.ser = serial.Serial(port, BAUD, timeout=0.5)
        self.n_prog = 0
        self.t_prog = 0.0

    def reset(self):
        """Nạp lại .sof qua JTAG = reset toàn bộ (x̂ = 0, P = 100·I)."""
        t0 = time.time()
        r = subprocess.run([os.path.join(QBIN, 'quartus_pgm'), '-c', 'USB-Blaster [USB-0]', '-m', 'JTAG',
                            '-o', 'p;%s@1' % SOF], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors='replace')
        if r.returncode:
            print(r.stdout)
            sys.exit('Nạp FPGA thất bại')
        time.sleep(0.3)
        self.ser.reset_input_buffer()
        self.n_prog += 1
        self.t_prog += time.time() - t0

    def xfer(self, data):
        """Gửi 1 gói, chờ 19 byte. -> (4 từ 32 bit | None, thời gian vòng µs)"""
        t0 = time.perf_counter()
        self.ser.write(data)
        r = self.ser.read(19)
        return parse(r), (time.perf_counter() - t0) * 1e6

    def silent(self, data, wait=0.3):
        self.ser.write(data)
        old = self.ser.timeout
        self.ser.timeout = wait
        r = self.ser.read(19)
        self.ser.timeout = old
        return len(r) == 0


def stats(v):
    v = np.asarray(v, float)
    return 'min %.2f | TB %.2f | trung vị %.2f | p99 %.2f | max %.2f' % (
        v.min(), v.mean(), np.median(v), np.percentile(v, 99), v.max())


# ------------------------------------------------------------------ T1
def t1_smoke(b):
    log('## T1. Kiểm tra khói: liên kết, giao thức, xử lý lỗi\n')
    b.reset()
    seq, rows, ok = [], [], True

    def check(name, data, z):
        nonlocal ok
        seq.append(z)
        got, rt = b.xfer(data)
        exp = model_bits(seq)[-1]
        good = got == exp
        ok &= good
        rows.append('| %s | %s | %.2f ms | %s |' % (
            name, ' '.join('%08x' % v for v in got) if got else '(không trả lời)', rt / 1000,
            'ĐẠT' if good else 'LỖI'))

    check('z = (320, 240)', pkt(320, 240), (320.0, 240.0))
    bad_ok = b.silent(pkt(100, 100, bad=True))
    ok &= bad_ok
    rows.append('| gói sai checksum | %s | — | %s |' % ('FPGA bỏ qua (không trả lời)' if bad_ok else 'VẪN TRẢ LỜI',
                                                       'ĐẠT' if bad_ok else 'LỖI'))
    check('rác `00 13 AA` + gói (330, 250)', b'\x00\x13\xAA' + pkt(330, 250), (330.0, 250.0))
    check('NaN (mất vật thể)', pkt(float('nan'), float('nan')), (float('nan'), float('nan')))
    check('z = (345, 262) sau NaN', pkt(345, 262), (345.0, 262.0))
    log('| Bước | 19 byte trả về (x̂ vx ŷ vy, hex) | Vòng | Kết quả |')
    log('|---|---|---|---|')
    for r in rows:
        log(r)
    log('\nMọi kết quả so **từng bit** với mô hình FP32 (`kalman_hw_f32`) chạy đúng chuỗi gói hợp lệ: '
        'gói sai checksum và byte rác không làm thay đổi trạng thái lõi.\n')
    return ok


# ------------------------------------------------------------------ T2
def load(path, n):
    return [l.split()[:n] for l in open(path) if l.strip()]


def t2_scenarios(b):
    log('## T2. 5 kịch bản test (400 mẫu) — PC ⇄ FPGA qua UART\n')
    vdir = os.path.join(RES, 'vectors')
    os.makedirs(vdir, exist_ok=True)
    log('| Kịch bản | Mẫu | Bit-exact vs FP32 | Bit-exact vs ModelSim | Lệch tương đối max vs float64 '
        '| RMSE đo → lọc (px) | Vòng TB (ms) | KQ |')
    log('|---|---|---|---|---|---|---|---|')
    all_rt, ok_all, tot, tot_same = [], True, 0, 0
    for tc in TCS:
        meas = load(os.path.join(VEC, tc + '_meas.hex'), 2)
        exp = load(os.path.join(VEC, tc + '_exp.hex'), 4)
        sim = load(os.path.join(VEC, tc + '_hw.txt'), 4)
        b.reset()
        hw, rts = [], []
        for xh, yh in meas:
            got, rt = b.xfer(pkt_bits(int(xh, 16), int(yh, 16)))
            if got is None:
                log('  %s: mất gói trả về ở mẫu %d' % (tc, len(hw)))
                break
            hw.append(['%08x' % v for v in got])
            rts.append(rt)
        n = len(meas)
        same = sum(a == [s.lower() for s in e] for a, e in zip(hw, exp))
        same_sim = sum(a == [s.lower() for s in e] for a, e in zip(hw, sim))
        # sai lệch float64 + RMSE (như compare.py)
        z = np.array([[float(h2f(a)), float(h2f(c))] for a, c in meas])
        hwf = np.array([[float(h2f(v)) for v in r] for r in hw])
        ref = np.array(kalman_f64([tuple(r) for r in z]))[:len(hw)]
        rel = (np.abs(hwf - ref) / np.maximum(np.abs(ref), 1.0)).max()
        truth = np.loadtxt(os.path.join(VEC, tc + '_truth.csv'), delimiter=',', skiprows=1)[:, 1:3]
        k = 10
        okz = ~np.isnan(z[k:, 0])
        rmse_z = np.sqrt(np.mean(np.sum((z[k:][okz] - truth[k:n][okz]) ** 2, axis=1)))
        rmse_f = np.sqrt(np.mean(np.sum((hwf[k:, [0, 2]] - truth[k:n]) ** 2, axis=1)))
        ok = len(hw) == n and same == n and rel < 1e-4
        ok_all &= ok
        tot += n
        tot_same += same
        all_rt += rts
        log('| %s | %d | %d/%d | %d/%d | %.1e | %.2f → %.2f | %.2f | %s |' % (
            tc, n, same, n, same_sim, n, rel, rmse_z, rmse_f, np.mean(rts) / 1000, 'ĐẠT' if ok else 'LỖI'))
        with open(os.path.join(RES, tc + '_board.txt'), 'w') as f:
            for a, rt in zip(hw, rts):
                f.write(' '.join(a) + ' %.0f\n' % rt)
        for suf in ('_meas.hex', '_truth.csv'):
            shutil.copy(os.path.join(VEC, tc + suf), vdir)
        shutil.copy(os.path.join(RES, tc + '_board.txt'), vdir)
    log('\n**Tổng: bit-exact %d/%d mẫu.**\n' % (tot_same, tot))
    return ok_all, all_rt


# ------------------------------------------------------------------ T3
def rand_seq(n, seed, p_nan=0.05):
    rng = random.Random(seed)
    x, y, vx, vy, seq = 320.0, 240.0, 2.0, -1.0, []
    for _ in range(n):
        vx += rng.gauss(0, 0.3); vy += rng.gauss(0, 0.3)
        x = min(max(x + vx, 0), 640); y = min(max(y + vy, 0), 480)
        if x in (0, 640): vx = -vx
        if y in (0, 480): vy = -vy
        if rng.random() < p_nan:
            seq.append((float('nan'), float('nan')))
        else:
            seq.append((float(np.float32(x + rng.gauss(0, 7))), float(np.float32(y + rng.gauss(0, 7)))))
    return seq


def t3_stress(b, n=2000):
    log('## T3. Stress: %d mẫu ngẫu nhiên liên tục (≈5 %% NaN), không reset giữa chừng\n' % n)
    seq = rand_seq(n, 2026)
    exp = model_bits(seq)
    b.reset()
    same, lost, rts = 0, 0, []
    for (x, y), e in zip(seq, exp):
        got, rt = b.xfer(pkt(x, y))
        if got is None:
            lost += 1
            break
        same += got == e
        rts.append(rt)
    nn = sum(np.isnan(x) for x, _ in seq)
    ok = same == n and lost == 0
    log('- Bit-exact vs mô hình FP32: **%d/%d** (trong đó %d mẫu NaN), mất gói: %d → %s' % (
        same, n, nn, lost, 'ĐẠT' if ok else 'LỖI'))
    log('- Thời gian vòng (ms): %s\n' % stats(np.array(rts) / 1000))
    return ok, rts


# ------------------------------------------------------------------ T4
def t4_stream(b, n=1000, pad=9):
    log('## T4. Streaming: PC gửi liên tục %d gói không chờ trả lời\n' % n)
    seq = rand_seq(n, 7)
    exp = model_bits(seq)
    b.reset()
    data = b''.join(pkt(x, y) + b'\x00' * pad for x, y in seq)    # đệm 9 byte 0x00 / gói
    b.ser.timeout = 10
    t0 = time.perf_counter()
    b.ser.write(data)
    r = b.ser.read(19 * n)
    dt = time.perf_counter() - t0
    b.ser.timeout = 0.5
    got = [parse(r[i:i + 19]) for i in range(0, len(r) - 18, 19)]
    same = sum(g == e for g, e in zip(got, exp))
    ok = len(got) == n and same == n
    t_line = n * 19 * 10 * T_BIT
    log('- Mỗi gói vào 11 byte + 9 byte đệm = 20 byte (1,74 ms) > gói ra 19 byte (1,65 ms) '
        '→ FPGA trả lời kịp mọi gói (đệm 0x00 bị bộ tách gói bỏ qua).')
    log('- Nhận %d/%d gói, bit-exact **%d/%d** → %s' % (len(got), n, same, n, 'ĐẠT' if ok else 'LỖI'))
    log('- Thời gian %.3f s → **%.0f mẫu/s** (giới hạn lý thuyết đường TX 115200 baud: %.0f mẫu/s, '
        'đạt %.1f %%)\n' % (dt, n / dt, BAUD / 190, (t_line / dt) * 100))
    return ok, n / dt


# ------------------------------------------------------------------ T6
def t6_breakdown(rts_ms):
    """Phân rã 1 vòng PC -> FPGA -> PC. Phần FPGA tính đúng theo RTL (chu kỳ 20 ns)."""
    clk = 20e-3                                       # µs / chu kỳ
    bit_rx = 1e6 / BAUD                               # µs / bit do CP2102 phát (danh định)
    # uart_rx: 2 FF đồng bộ + 1 chu kỳ phát hiện start, giữa start bit = 8 tick, 8 bit dữ liệu
    # = 8·16 tick, đến giữa stop bit = 16 tick; 1 tick = 27 chu kỳ  -> 'valid' trước khi hết khung
    rx_valid_clk = 3 + 27 * (8 + 8 * 16 + 16)
    rx_early = 10 * bit_rx - rx_valid_clk * clk
    t_line_in = 11 * 10 * bit_rx                      # 11 byte trên dây
    t_rx_done = t_line_in - rx_early                  # FPGA đã có đủ gói
    t_parse = 1 * clk                                 # packet_parser: kiểm CS -> pkt_valid
    t_core = CORE_CYC * clk                           # kalman_core: start -> done
    t_build = 3 * clk                                 # builder chốt -> tx_start -> start bit ra chân
    tx_clk = 19 * 10 * 434 + 18 * 3                   # uart_tx: 19 khung x 434 chu kỳ/bit + khe 3 chu kỳ/byte
    t_line_out = tx_clk * clk
    t_fpga = t_rx_done + t_parse + t_core + t_build + t_line_out
    r = np.asarray(rts_ms) * 1000                     # µs
    over = r - t_fpga
    med = np.median(r)

    log('## T6. Phân rã thời gian một vòng PC → FPGA → PC\n')
    log('Phần dây UART và FPGA tính chính xác theo RTL (clock 50 MHz = 20 ns/chu kỳ). '
        'Phần USB/hệ điều hành = thời gian đo − phần đó (gồm cả chiều đi và chiều về).\n')
    log('| # | Chặng | Thời gian | % của vòng (trung vị) | Cách xác định |')
    log('|---|---|---|---|---|')
    rows = [
        ('1', 'PC: `ser.write()` → driver CP210x → USB OUT → CP2102', None, 'nằm trong phần USB/OS (dòng 8)'),
        ('2', 'CP2102 phát 11 byte lên dây (110 bit @ 115200)', t_line_in, '110 / 115200'),
        ('3', 'uart_rx chốt byte cuối ở **giữa** stop bit (sớm hơn hết khung)', -rx_early,
         '3 + 27·(8 + 128 + 16) = %d chu kỳ sau cạnh start' % rx_valid_clk),
        ('4', 'packet_parser kiểm checksum → `pkt_valid`', t_parse, '1 chu kỳ'),
        ('5', '**kalman_core** start → done (7 bước)', t_core, '%d chu kỳ, đo trên chip qua JTAG' % CORE_CYC),
        ('6', 'packet_builder chốt kết quả → bit start đầu tiên ra chân TX', t_build, '3 chu kỳ'),
        ('7', 'uart_tx phát 19 byte (190 bit, khe 3 chu kỳ giữa các byte)', t_line_out,
         '19·10·434 + 18·3 = %d chu kỳ' % tx_clk),
    ]
    for n, name, t, how in rows:
        if t is None:
            log('| %s | %s | — | — | %s |' % (n, name, how))
        else:
            log('| %s | %s | %s µs | %.2f %% | %s |' % (n, name, ('%.2f' % t).rstrip('0').rstrip('.'),
                                                        t / med * 100, how))
    log('| | **Tổng phần dây + FPGA (2 → 7)** | **%.2f µs** | %.1f %% | cố định, không dao động |' % (
        t_fpga, t_fpga / med * 100))
    log('| 8 | CP2102 → USB IN → driver → `ser.read()` trả về, cộng dòng 1 | trung vị **%.0f µs** '
        '(min %.0f, p99 %.0f, max %.0f) | %.1f %% | đo − (2…7) |' % (
            np.median(over), over.min(), np.percentile(over, 99), over.max(), np.median(over) / med * 100))
    log('| | **Vòng đo được (%d mẫu)** | min %.0f · trung vị **%.0f** · TB %.0f · p99 %.0f · max %.0f µs | 100 %% | '
        '`time.perf_counter()` |\n' % (len(r), r.min(), med, r.mean(), np.percentile(r, 99), r.max()))
    log('Nhận xét:')
    log('- Dây UART (dòng 2 + 7) chiếm **%.1f %%**, USB + Windows (dòng 1 + 8) chiếm **%.1f %%**, '
        'lõi Kalman chỉ **%.2f %%**.' % ((t_line_in + t_line_out) / med * 100, np.median(over) / med * 100,
                                          t_core / med * 100))
    log('- Phần dây + FPGA cố định %.3f ms (khớp con số 2,6 ms của mô phỏng `tb_kalman_top`). '
        'Toàn bộ dao động của vòng đến từ USB: CP2102 là thiết bị USB full-speed, dữ liệu đi theo '
        'khung 1 ms, nên phần USB thay đổi từ %.2f đến %.2f ms (p99); các giá trị max lớn hơn là do Windows '
        'lập lịch tiến trình.' % (t_fpga / 1000, over.min() / 1000, np.percentile(over, 99) / 1000))
    log('- Muốn giảm thời gian vòng: tăng baud (921600 baud → phần dây còn ≈ %.2f ms) có tác dụng '
        'lớn nhất; tối ưu lõi Kalman gần như không đổi được gì.\n' % ((t_line_in + t_line_out) * 115200 / 921600 / 1000))

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={'width_ratios': [3, 2]})
    a1.hist(np.clip(r / 1000, 0, 8), bins=np.arange(2.5, 8.05, 0.1), color='tab:blue')
    a1.axvline(t_fpga / 1000, color='tab:red', ls='--', label='dây UART + FPGA = %.3f ms' % (t_fpga / 1000))
    a1.axvline(med / 1000, color='k', ls=':', label='trung vị đo = %.2f ms' % (med / 1000))
    a1.set_xlabel('thời gian vòng PC → FPGA → PC (ms, >8 ms gộp vào cột cuối)')
    a1.set_ylabel('số mẫu'); a1.set_title('Phân bố thời gian vòng (%d mẫu)' % len(r))
    a1.legend(); a1.grid(alpha=0.3)
    parts = [t_line_in - rx_early, t_core + t_parse + t_build, t_line_out, np.median(over)]
    labels = ['dây vào 11 B\n%.3f ms' % (parts[0] / 1000), 'lõi + logic\n%.2f µs' % parts[1],
              'dây ra 19 B\n%.3f ms' % (parts[2] / 1000), 'USB + OS\n%.3f ms' % (parts[3] / 1000)]
    a2.barh([0], [parts[0]], color='tab:orange')
    left = parts[0]
    for p, c in zip(parts[1:], ['tab:red', 'tab:green', 'tab:gray']):
        a2.barh([0], [p], left=left, color=c)
        left += p
    a2.set_yticks([]); a2.set_xlabel('µs (vòng trung vị)')
    a2.set_title('Thành phần của một vòng (trung vị)')
    a2.legend(labels, loc='upper center', bbox_to_anchor=(0.5, -0.25), ncol=2, fontsize=9)
    fig.tight_layout()
    f = os.path.join(RES, 'roundtrip_breakdown.png')
    fig.savefig(f, dpi=150)
    plt.close(fig)
    log('Hình: `roundtrip_breakdown.png` (histogram thời gian vòng + thanh phân rã).\n')


# ------------------------------------------------------------------ main
def plots():
    import importlib
    pr = importlib.import_module('plot_results')
    pr.VEC = os.path.join(RES, 'vectors')
    pr.OUT = RES
    for tc in TCS:
        pr.plot(tc, 'board')


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    if not QBIN:
        sys.exit('Không tìm thấy quartus_pgm (đặt QUARTUS_BIN)')
    if not os.path.exists(SOF):
        sys.exit('Không có %s' % SOF)
    os.makedirs(RES, exist_ok=True)
    b = Board(port)
    t_start = time.time()
    log('# Kết quả test lõi Kalman 2D trên DE2i-150 qua USB-UART\n')
    log('- Ngày: %s | Cổng: %s (CP2102), %d baud 8N1 | Bitstream: `kalman_de2i_150.sof` (project KF)' % (
        time.strftime('%Y-%m-%d %H:%M'), port, BAUD))
    log('- Dây: CP2102 TXD → JP3 chân 1 (GPIO[0], PIN_G16) · RXD ← JP3 chân 2 (GPIO[1], PIN_F17) · GND chung\n')

    ok1 = t1_smoke(b)
    ok2, rt2 = t2_scenarios(b)
    ok3, rt3 = t3_stress(b)
    ok4, thr = t4_stream(b)

    rts = np.array(rt2 + rt3) / 1000
    wire = (11 + 19) * 10 * T_BIT * 1e3
    log('## T5. Phân tích độ trễ và tốc độ\n')
    log('| Thành phần | Giá trị | Nguồn |')
    log('|---|---|---|')
    log('| Lõi Kalman, có mẫu đo | %d chu kỳ = **%.2f µs** @ 50 MHz | đo trên chip qua JTAG (400/400 khớp mô phỏng) |' % (
        CORE_CYC, CORE_CYC * 0.02))
    log('| Lõi Kalman, mất mẫu đo | %d chu kỳ = %.2f µs | như trên |' % (CORE_CYC_LOST, CORE_CYC_LOST * 0.02))
    log('| Thông lượng tối đa của lõi | %.0f mẫu/s | 50 MHz / %d chu kỳ |' % (50e6 / CORE_CYC, CORE_CYC))
    log('| Truyền trên dây UART (11 + 19 byte, 8N1) | %.3f ms | lý thuyết 300 bit / 115200 |' % wire)
    log('| Vòng PC → FPGA → PC đo được (%d mẫu) | %s ms | T2 + T3 |' % (len(rts), stats(rts)))
    log('| Phần chênh do USB/driver CP2102 + hệ điều hành | ≈ %.2f ms (trung vị) | đo − lý thuyết |' % (
        np.median(rts) - wire))
    log('| Thông lượng ping-pong (chờ trả lời từng mẫu) | %.0f mẫu/s | 1 / vòng TB |' % (1000 / rts.mean()))
    log('| Thông lượng streaming | **%.0f mẫu/s** | T4 |' % thr)
    log('\nTỉ lệ thời gian: lõi Kalman chiếm %.2f %% thời gian một vòng; phần còn lại là UART + USB. '
        'Với camera 30 fps (33,3 ms/khung), một vòng UART chiếm ≈ %.0f %% ngân sách thời gian.\n' % (
            CORE_CYC * 0.02e-3 / np.median(rts) * 100, np.median(rts) / 33.33 * 100))
    t6_breakdown(rts)

    plots()
    allok = ok1 and ok2 and ok3 and ok4
    log('## Tổng kết\n')
    log('| Bài | Kết quả |')
    log('|---|---|')
    for name, o in (('T1 khói / giao thức / xử lý lỗi', ok1), ('T2 5 kịch bản 400 mẫu', ok2),
                    ('T3 stress 2000 mẫu', ok3), ('T4 streaming 1000 mẫu', ok4)):
        log('| %s | %s |' % (name, 'ĐẠT' if o else 'LỖI'))
    log('\n**KẾT QUẢ CHUNG: %s** · %d lần nạp lại để reset · tổng thời gian %.0f s' % (
        'ĐẠT' if allok else 'CHƯA ĐẠT', b.n_prog, time.time() - t_start))
    with open(os.path.join(RES, 'report_uart.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(log_lines) + '\n')
    b.ser.close()
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
