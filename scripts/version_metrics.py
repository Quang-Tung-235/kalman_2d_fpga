"""So sánh độ chính xác giữa các phiên bản Git (tag/commit) mà không cần checkout.

Đọc trực tiếp từ Git (`git show REF:path`) các file đã lưu ở phiên bản đó:
  vector đo/truth  tb/vectors/<tc>_meas.hex, <tc>_truth.csv
  đầu ra           rtl   : tb/vectors/<tc>_hw.txt                     (mô phỏng RTL)
                   board : tb/vectors/<tc>_board.txt                  (đo trên board, do host/uart/board_run.py ghi)
                   exp   : tb/vectors/<tc>_exp.hex                    (mô hình FP32)
Tự nhận bố cục thư mục của từng phiên bản: bố cục hiện tại, hoặc bố cục cũ (≤ v2.0.1-rc.1) với
kalman_2d_fpga/tb/vectors và uart_board_test/results.
Với --src rtl, kịch bản không có *_hw.txt (tc07_uart) tự dùng exp.hex và ghi rõ nguồn.
Không đọc hay ghi archive/. Mọi phiên bản được chấm cùng một định nghĩa (bản hiện tại):
  e(k) = ‖p̂(k) − p(k)‖₂ ; tập «tracked» = từ phép đo hợp lệ đầu tiên trở đi
  MEE  = mean(e) ; RMSE = sqrt(mean(e²)) ; Max, P95 trên tập tracked
  Pred = RMSE dự đoán 1 bước p̂(k|k−1) = H·F·x̂(k−1|k−1), DT = 1
  Occl = RMSE trên các mẫu tracked mà phép đo bị mất (NaN)
Nguồn ghi «(CŨ HƠN RTL)» khi file đầu ra được commit trước lần sửa RTL cuối cùng ở phiên bản
đó: số liệu có thể thuộc RTL cũ (ví dụ kết quả board của V1 còn nằm trong cây V2). Với rtl, chạy
lại mô phỏng ở phiên bản đó; nếu file không đổi thì số liệu vẫn đúng.

Ví dụ (từ thư mục gốc repo):
  .venv/bin/python scripts/version_metrics.py v1.0.0 v2.0.0 main
  .venv/bin/python scripts/version_metrics.py v1.0.0 --src board
"""

import argparse
import io
import json
import struct
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
# (thư mục vector, thư mục kết quả board, các thư mục RTL) — bố cục mới trước, bố cục cũ sau
LAYOUTS = (
    ("tb/vectors", "tb/vectors", (":(glob)rtl/**/*.v", ":(glob)fpga/de2i150/uart_top/rtl/*.v")),     # host/uart/board_run.py ghi <tc>_board.txt cạnh vector
    ("kalman_2d_fpga/tb/vectors", "uart_board_test/results",
     ("kalman_2d_fpga/rtl", "jtag_board_test/rtl", "uart_board_test/rtl")),
)


def layout(ref):
    for lay in LAYOUTS:
        if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{ref}:{lay[0]}"],
                          capture_output=True).returncode == 0:
            return lay
    raise SystemExit(f"{ref}: không tìm thấy thư mục vector")
F = np.array([[1, 1, 0, 0], [0, 1, 0, 0], [0, 0, 1, 1], [0, 0, 0, 1]], dtype=float)


def last_commit(ref, *paths, content_only=False):
    # content_only: bỏ qua commit chỉ đổi tên/chuyển chỗ file (rename 100 %), chỉ tính thay đổi nội dung
    extra = ["-M", "--diff-filter=ACDMT"] if content_only else []
    return subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%H", *extra, ref, "--", *paths],
                          capture_output=True, text=True).stdout.strip()


def is_stale(ref, path):
    """Đầu ra được commit trước lần sửa RTL cuối cùng ở phiên bản này → có thể không còn đúng."""
    out, rtl = last_commit(ref, path), last_commit(ref, *layout(ref)[2], content_only=True)
    if not out or not rtl or out == rtl:
        return False
    r = subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", out, rtl])
    return r.returncode == 0


def git_show(ref, path):
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def h2f(word):
    return struct.unpack(">f", bytes.fromhex(word.zfill(8)))[0]


def hex_rows(text, ncol):
    rows = [line.split()[:ncol] for line in text.splitlines() if line.strip()]
    return np.array([[h2f(w) for w in r] for r in rows], dtype=float)


def scenarios(ref):
    out = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", f"{ref}:{layout(ref)[0]}"],
                         capture_output=True, text=True, check=True).stdout.split()
    return sorted(n[:-len("_meas.hex")] for n in out if n.endswith("_meas.hex"))


def load(ref, tc, src):
    VEC, BOARD, _ = layout(ref)
    meas = hex_rows(git_show(ref, f"{VEC}/{tc}_meas.hex"), 2)
    truth = np.loadtxt(io.StringIO(git_show(ref, f"{VEC}/{tc}_truth.csv")),
                       delimiter=",", skiprows=1, usecols=(1, 2), ndmin=2)
    paths = {"rtl": f"{VEC}/{tc}_hw.txt", "board": f"{BOARD}/{tc}_board.txt",
             "exp": f"{VEC}/{tc}_exp.hex"}
    text, used = git_show(ref, paths[src]), src
    if text is None and src == "rtl":
        text, used = git_show(ref, paths["exp"]), "exp"
    if text is None:
        return None
    states = hex_rows(text, 4)
    n = len(states)
    if is_stale(ref, paths[used]):
        used += " (CŨ HƠN RTL)"
    return meas[:n], truth[:n], states, used


def metrics(meas, truth, states):
    valid = np.isfinite(meas).all(axis=1)
    tracked = np.logical_or.accumulate(valid)
    e = np.linalg.norm(states[:, 0::2] - truth, axis=1)
    et = e[tracked]
    k0 = int(np.argmax(tracked))
    ep = np.linalg.norm((states @ F.T)[k0:-1, 0::2] - truth[k0 + 1:], axis=1)
    occ = tracked & ~valid
    r = lambda x: float(np.sqrt(np.mean(x**2))) if x.size else None
    return {"n": int(tracked.sum()), "mee": float(et.mean()), "rmse": r(et),
            "max": float(et.max()), "p95": float(np.percentile(et, 95)),
            "pred": r(ep), "occl": r(e[occ]), "n_occl": int(occ.sum()),
            "_e": et, "_ep": ep}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs", nargs="+", help="tag/nhánh/commit, ví dụ v1.0.0 v2.0.0 main")
    ap.add_argument("--src", choices=("rtl", "board", "exp"), default="rtl")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    table = {}
    for ref in a.refs:
        sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", f"{ref}^{{commit}}"],
                             capture_output=True, text=True, check=True).stdout.strip()
        rows, pool_e, pool_ep = {}, [], []
        for tc in scenarios(ref):
            got = load(ref, tc, a.src)
            if got is None:
                continue
            m = metrics(*got[:3])
            m["source"] = got[3]
            pool_e.append(m.pop("_e"))
            pool_ep.append(m.pop("_ep"))
            rows[tc] = m
        if rows:
            e, ep = np.concatenate(pool_e), np.concatenate(pool_ep)
            rows["POOLED"] = {"n": int(e.size), "mee": float(e.mean()),
                              "rmse": float(np.sqrt(np.mean(e**2))), "max": float(e.max()),
                              "p95": float(np.percentile(e, 95)),
                              "pred": float(np.sqrt(np.mean(ep**2))), "occl": None,
                              "n_occl": None, "source": a.src}
        table[ref] = {"commit": sha, "rows": rows}
    if a.json:
        print(json.dumps(table, indent=1))
        return
    f = lambda v: "—" if v is None else f"{v:.2f}"
    for ref, t in table.items():
        print(f"\n### {ref} ({t['commit']}), nguồn đầu ra: {a.src}\n")
        print("| Kịch bản | Nguồn | N | MEE | RMSE lọc | Max | P95 | RMSE dự đoán 1 bước | RMSE lúc mất đo (n) |")
        print("|---|---|--:|--:|--:|--:|--:|--:|--:|")
        for tc, m in t["rows"].items():
            occ = "—" if m["occl"] is None else f"{m['occl']:.2f} ({m['n_occl']})"
            print(f"| {tc} | {m['source']} | {m['n']} | {f(m['mee'])} | {f(m['rmse'])} | "
                  f"{f(m['max'])} | {f(m['p95'])} | {f(m['pred'])} | {occ} |")
        if not t["rows"]:
            print("| (không có đầu ra loại này ở phiên bản này) |||||||||")


if __name__ == "__main__":
    main()
