"""common.py — Đường dẫn và hàm dùng chung cho các script test qua JTAG."""
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.dirname(__file__))                          # host/jtag/
KF_ROOT = os.path.abspath(os.path.join(ROOT, '..', '..'))                 # gốc repo: rtl/, tb/, scripts/ (chỉ đọc)
KF_VEC = os.path.join(KF_ROOT, 'tb', 'vectors')
QDIR = os.path.join(KF_ROOT, 'fpga', 'de2i150')                           # project Quartus
TCL = os.path.join(ROOT, 'tcl')
RES = os.path.join(KF_ROOT, 'results', 'v2', 'board_jtag')              # kết quả chạy trên kit

TCS = ['tc02_cv', 'tc03_zigzag', 'tc04_occlusion', 'tc05_outlier', 'tc06_circle']

PROJ = {
    'io': ('io_test', os.path.join(QDIR, 'io_test')),
    'kf': ('kf_jtag', os.path.join(QDIR, 'jtag_selftest')),
}


def quartus_bin():
    """Thư mục chứa quartus_*.exe (ưu tiên biến môi trường QUARTUS_BIN)."""
    cands = [os.environ.get('QUARTUS_BIN', ''),
             r'C:\altera\13.0sp1\quartus\bin64', r'C:\altera\13.0sp1\quartus\bin']
    for c in cands:
        if c and os.path.exists(os.path.join(c, 'quartus_sh.exe')):
            return c
    w = shutil.which('quartus_sh')
    if w:
        return os.path.dirname(w)
    sys.exit('Không tìm thấy Quartus. Đặt biến môi trường QUARTUS_BIN=<...>\\quartus\\bin64')


def qexe(tool):
    return os.path.join(quartus_bin(), tool + '.exe')


def run(cmd, cwd=None, capture=False):
    """Chạy lệnh; capture=True -> trả về (mã thoát, text), ngược lại in trực tiếp."""
    if capture:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors='replace')
        return p.returncode, p.stdout
    return subprocess.call(cmd, cwd=cwd), ''


def load_rows(path, ncol):
    rows = []
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) >= ncol:
                rows.append([s.lower() for s in p])
    return rows
