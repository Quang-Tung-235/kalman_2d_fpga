"""
run_diag.py — Chẩn đoán dây CP2102 <-> JP3 (cần cả USB-Blaster và CP2102 cắm vào PC)

  python diag/run_diag.py [COMx]
  1) Nạp uart_diag.sof (mọi GPIO là ngõ vào)
  2) Đo nhiễu nền (không gửi gì)          -> chân nào tự dao động (thả nổi)
  3) PC gửi 4000 byte 0x00 qua CP2102     -> chân nào nhận tín hiệu TXD của CP2102
  4) FPGA phát 0x55 lần lượt trên GPIO[1], [0], [2], [3] (trừ chân TXD) -> CP2102 có nhận không
"""
import os
import subprocess
import sys
import time

import serial
import serial.tools.list_ports

HERE = os.path.dirname(os.path.abspath(__file__))
Q = r'C:\altera\13.0sp1\quartus\bin64'
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SOF = os.path.join(REPO, 'fpga', 'de2i150', 'uart_diag', 'output_files', 'uart_diag.sof')
HDR = {i: (i + 1 if i < 8 else i + 3 if i < 24 else i + 5) for i in range(36)}   # GPIO[i] -> chân JP3


def stp(*a):
    r = subprocess.run([os.path.join(Q, 'quartus_stp'), '-t', os.path.join(HERE, 'diag.tcl')] + list(a),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    for line in r.stdout.splitlines():
        if line.startswith('RESULT'):
            d = dict(kv.split('=') for kv in line.split()[1:])
            return int(d['seen'], 16), int(d['level'], 16), int(d['c0']), int(d['c1'])
        if line.startswith('LOI'):
            sys.exit(line)
    return None


def pins(mask):
    return ['GPIO[%d](JP3-%d)' % (i, HDR[i]) for i in range(36) if mask >> i & 1]


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else next(
        p.device for p in serial.tools.list_ports.comports() if p.vid == 0x10C4)
    r = subprocess.run([os.path.join(Q, 'quartus_pgm'), '-c', 'USB-Blaster [USB-0]', '-m', 'JTAG',
                        '-o', 'p;%s@1' % SOF], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        sys.exit(r.stdout)
    print('Nạp uart_diag.sof: OK')
    ser = serial.Serial(port, 115200, timeout=0.2)

    stp('clear'); time.sleep(1.0)
    noise, lvl, _, _ = stp('read')
    print('[1] Mức hiện tại GPIO[0]=%d GPIO[1]=%d (TXD CP2102 rảnh phải = 1)' % (lvl & 1, lvl >> 1 & 1))
    print('    Chân tự dao động khi không gửi gì (thả nổi/nhiễu):', pins(noise) or 'không có')

    stp('clear')
    ser.write(b'\x00' * 4000); ser.flush(); time.sleep(0.6)
    seen, lvl, c0, c1 = stp('read')
    act = seen & ~noise
    print('[2] PC gửi 4000 byte 0x00 (mỗi byte 1 cạnh xuống):')
    print('    Chân nhận được tín hiệu TXD:', pins(act) or 'KHÔNG CÓ CHÂN NÀO')
    print('    Số cạnh xuống: GPIO[0] = %d, GPIO[1] = %d (kỳ vọng ~4000 trên GPIO[0])' % (c0, c1))

    txd = [i for i in range(36) if act >> i & 1]
    found = None
    for p in (1, 0, 2, 3):
        if p in txd:
            continue
        stp('tx', str(p)); time.sleep(0.2)
        ser.reset_input_buffer(); time.sleep(0.5)
        d = ser.read(4000)
        stp('txoff')
        n55 = d.count(0x55)
        print('[3] FPGA phát 0x55 trên GPIO[%d](JP3-%d): CP2102 nhận %d byte, %d byte = 0x55'
              % (p, HDR[p], len(d), n55))
        if n55 > 20 and n55 > 0.9 * len(d):
            found = p
            break
    ser.close()

    print('\n=== KẾT LUẬN ===')
    if txd == [0] and found == 1:
        print('Dây ĐÚNG: TXD -> GPIO[0] (JP3-1), RXD <- GPIO[1] (JP3-2). Lỗi nằm ở chỗ khác.')
    else:
        print('TXD của CP2102 đang nối tới:', pins(act) or 'không chân nào (lỏng dây / sai chân TXD / thiếu GND)')
        print('RXD của CP2102 nhận được từ:', ('GPIO[%d](JP3-%d)' % (found, HDR[found])) if found is not None
              else 'không chân nào trong GPIO[0..3]')


if __name__ == '__main__':
    main()
