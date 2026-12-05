# Bộ lọc Kalman 2D FP32 trên FPGA DE2i-150

[![CI](https://github.com/Quang-Tung-235/kalman_2d_fpga/actions/workflows/ci.yml/badge.svg)](https://github.com/Quang-Tung-235/kalman_2d_fpga/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Verilog-2001](https://img.shields.io/badge/HDL-Verilog--2001-orange)
![FPGA](https://img.shields.io/badge/FPGA-Cyclone%20IV%20GX%20(DE2i--150)-green)

Bộ lọc Kalman 2D (mô hình vận tốc không đổi, trạng thái `[x, vx, y, vy]`) dùng để bám vị trí vật thể.
Lõi được viết bằng Verilog, tính số thực **IEEE-754 FP32**, chạy trên **Intel Cyclone IV GX EP4CGX150 (Terasic DE2i-150)**
ở 50 MHz và trao đổi với PC qua UART hoặc JTAG.
Mọi kết quả mô phỏng RTL được đối chiếu **bit-exact** với một mô hình Python FP32.

Lịch tính toán dựa trên bài báo *Choi et al., "FPGA Implementation of a Pipelined Kalman Filter for Object Tracking in
Two Dimensions", IJASEIT 2024*. Bản v2 bổ sung khởi tạo track từ phép đo đầu tiên, nhiễu quá trình DWNA
và gate Mahalanobis để loại ngoại lai.

## Kết quả chính

| Chỉ số | v1 | v2 | Nguồn |
|---|---:|---:|---|
| RMSE vị trí sau lọc, gộp 10 kịch bản | 16,52 px | **7,31 px** | Mô phỏng RTL v2 so với mô hình v1 |
| RMSE dự đoán trước 1 bước, gộp 10 kịch bản | 23,01 px | **9,41 px** | Như trên |
| Sai số lớn nhất khi có ngoại lai 150 px (tc05 / tc09) | 87,7 / 152 px | **19,9 / 18,2 px** | Mô phỏng RTL |
| RMSE dự đoán trung bình 100 seed (tc05 / tc06 / tc09) | 28,2 / 32,8 / 44,8 px | **7,6 / 8,2 / 8,3 px** | Monte-Carlo float64 ([EXP-0001](research/experiments/EXP-0001)) |
| Độ trễ lõi mỗi mẫu @ 50 MHz | 152 chu kỳ (3,04 µs) | **131 chu kỳ (2,62 µs)** | v1: đo trên chip; v2: mô phỏng |
| Khớp RTL ↔ mô hình FP32 | 400/400 | **1716/1716** bit-exact | Icarus Verilog |
| Tài nguyên, Fmax | 33.586 LE (22 %), 59,0 MHz | *chưa đo* | Quartus II 13.0sp1 ([v1](results/v1/quartus/uart_top)) |

![MSE và RMSE của 10 kịch bản](results/v2/figures/summary_mse_rmse_all_tc.png)

| Ngoại lai (tc05) | Quỹ đạo tròn có ngoại lai (tc09) |
|---|---|
| ![tc05](results/v2/figures/tc05_outlier_hw_v1_vs_v2.png) | ![tc09](results/v2/figures/tc09_circle_outlier_hw_v1_vs_v2.png) |

Bảng đầy đủ: [results/v2/metrics_all_tc.md](results/v2/metrics_all_tc.md). Phân tích chi tiết: [docs/reports/BAO_CAO_V2.md](docs/reports/BAO_CAO_V2.md).

## Kiến trúc

```text
 PC ──UART 115200──► uart_rx ─► packet_parser ─► ┌──────────────── kalman_core ───────────────┐
     11 byte: AA 55 | X | Y | CS                 │ FSM: dự đoán → S, 1/S → K → cập nhật x̂, P   │
                                                 │ gate Mahalanobis d² > 75 (tối đa 2 lần liên │
                                                 │ tiếp), mất đo (NaN) → chỉ dự đoán            │
                                                 │ 2× mat_mul (4 nhân + cây cộng), mat_add,     │
                                                 │ fp32_add / fp32_mul / fp32_div               │
 PC ◄──UART─────── uart_tx ◄─ packet_builder ◄── └─────────────────────────────────────────────┘
     19 byte: 55 AA | x̂ | vx | ŷ | vy | CS
```

Chi tiết FSM, pipeline và số chu kỳ: [docs/architecture_v1.md](docs/architecture_v1.md) (v1) và
[docs/rtl_notes_v2.md](docs/rtl_notes_v2.md) (v2). Đặc tả toán học: [specs/mathematical-spec.md](specs/mathematical-spec.md).

## Cấu trúc thư mục

```text
kalman_2d_fpga/
├── rtl/                    RTL dùng chung, không phụ thuộc board
│   ├── fp32/               fp32_add, fp32_mul, fp32_div (IEEE-754, FTZ)
│   ├── kalman/             kalman_core (FSM), mat_mul, mat_add, positional_transform
│   ├── uart/               uart_rx, uart_tx, packet_parser, packet_builder
│   └── filelists/          *.f — danh sách file duy nhất cho Icarus, ModelSim, Verilator và Quartus
├── fpga/de2i150/           phần riêng của kit DE2i-150 (Quartus II 13.0sp1)
│   ├── uart_top/           thiết kế chính: kalman_top + .qsf/.sdc + create_project.tcl (gán chân)
│   ├── jtag_selftest/      lõi + ROM + JTAG (In-System Sources & Probes), tự kiểm tra trên chip
│   ├── io_test/            kiểm tra LED/HEX/SW/KEY/clock
│   ├── uart_diag/          chẩn đoán đường USB-UART
│   ├── common/             gán chân, SDC, hex7seg, hàm tạo project
│   └── build_v2.ps1        build + tổng hợp tài nguyên/timing (Windows)
├── host/                   script PC điều khiển kit
│   ├── uart/               board_smoke_test, board_run, uart_test (qua CP2102), run_diag
│   └── jtag/               run_tests (check/build/io/kf), gen_rom, tcl/ cho quartus_stp
├── model/                  mô hình tham chiếu: kalman_ref (FP32 bit-exact), kf_model_v2 (float64)
├── config/                 params_v2.json — tham số thuật toán v2
├── tb/                     testbench: unit/ (FP32), core/ (lõi, FSM, NaN), system/ (UART top), vectors/
├── sim/                    script ModelSim/Questa (.do)
├── scripts/                sinh vector, so sánh bit-exact, tính sai số, vẽ hình, báo cáo
├── results/
│   ├── v2/                 metrics_*.md/json, figures/ (hình), board_*/ (kết quả chạy trên kit v2)
│   └── v1/                 kết quả chạy trên kit v1 (UART, JTAG), tóm tắt báo cáo Quartus
├── docs/                   báo cáo, đặc tả v2, kiến trúc, hướng dẫn kit ([mục lục](docs/README.md))
├── specs/                  đặc tả toán học và đặc tả đánh giá (Spec-Driven Development)
├── research/               giả thuyết, thí nghiệm EXP-xxxx, benchmark Monte-Carlo
├── verification/           cổng chất lượng, audit RTL, bằng chứng sửa lỗi
├── Makefile                make help | test | lint | report-all | plots
├── CHANGELOG.md            lịch sử phiên bản
└── requirements.txt        thư viện Python (NumPy, Matplotlib, pyserial)
```

## Bắt đầu nhanh

Cần Linux (hoặc WSL) với [Icarus Verilog](https://github.com/steveicarus/iverilog) và Python 3 (đã thử với Icarus 12, Python 3.12).

```bash
git clone https://github.com/Quang-Tung-235/kalman_2d_fpga.git && cd kalman_2d_fpga
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
make test          # FP32 unit, 9 kịch bản lõi Kalman (bit-exact), top UART, FP góc, NaN/Inf, FSM
make report-all    # bảng MSE/RMSE -> results/v2/, hình -> results/v2/figures/
```

| Lệnh | Việc làm |
|---|---|
| `make help` | Liệt kê mọi lệnh |
| `make core` | Mô phỏng lõi với 9 kịch bản, so bit-exact với mô hình FP32 (`scripts/compare.py`) |
| `make fp` | Kiểm tra fp32_add/mul/div với 480.576 phép tính (tự sinh vector) |
| `make top` | Mô phỏng toàn hệ thống qua UART (16 gói) |
| `make lint` | Verilator lint cho lõi, top UART, top JTAG |
| `make vectors` | Sinh lại vector kiểm thử |
| `make plots` | Vẽ quỹ đạo và sai số từng kịch bản, so sánh v1/v2 |

## Chạy trên kit DE2i-150 (Windows, từ gốc repo)

| Bước | Lệnh |
|---|---|
| 1. Tạo project, gán chân, biên dịch | `powershell -ExecutionPolicy Bypass -File .\fpga\de2i150\build_v2.ps1 -Jtag` |
| 2. Nạp FPGA | `quartus_pgm -c "USB-Blaster [USB-0]" -m JTAG -o "p;fpga\de2i150\uart_top\output_files\kalman_de2i_150.sof@1"` |
| 3a. Chạy qua UART (CP2102 ở GPIO[0]/GPIO[1]) | `python host\uart\board_run.py COM5 all` |
| 3b. Chạy qua JTAG (chỉ cần USB-Blaster) | `python host\jtag\run_tests.py kf` |
| 4. So sánh, tính sai số, vẽ hình | `python scripts\compare.py tc05_outlier --board` · `python scripts\plot_results.py all --board` |

Chi tiết và kết quả kỳ vọng: [docs/reports/BAO_CAO_V2.md §8](docs/reports/BAO_CAO_V2.md),
[fpga/de2i150/README.md](fpga/de2i150/README.md), [docs/board_uart.md](docs/board_uart.md), [docs/board_jtag.md](docs/board_jtag.md).

Nạp `.sof` qua JTAG chỉ ghi vào SRAM của FPGA, cấu hình mất khi tắt nguồn. Repo không ghi flash cấu hình.

## Kiểm chứng

Kiểm chứng theo ba lớp:
1. Mô hình tham chiếu float64 và một hiện thực ma trận đầy đủ độc lập.
2. Mô hình FP32 bit-exact (`model/kalman_ref.py`).
3. RTL mô phỏng bằng Icarus.

Lint bằng Verilator và Yosys. Các lỗi tìm được khi audit (NaN/Inf làm hỏng trạng thái, tràn bộ đếm gate) đã được sửa
và có testbench riêng. Bằng chứng nằm trong [verification/](verification). Mọi thay đổi thuật toán phải vượt
quy tắc chọn đăng ký trước trong [specs/benchmark-spec.md](specs/benchmark-spec.md). Các phương án bị loại và lý do:
[research/rejected-approaches.md](research/rejected-approaches.md).

## Trạng thái và hạn chế

- v2 đã kiểm chứng bằng **mô phỏng**. Tài nguyên, Fmax và chạy trên board của v2 **chưa đo**. Số liệu board và Quartus
  hiện có đều là của v1 (`results/v1/`).
- Khi ngoại lai xuất hiện đúng lúc bắt lại vật sau một đoạn mất đo, v2 kém v1 (RMSE 21,3 → 30,0 px trên tập held-out).
  Đang nghiên cứu cách khắc phục.
- Mất đo kéo dài: cả hai phiên bản chỉ ngoại suy thẳng theo vận tốc.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/reports/BAO_CAO_V2.md](docs/reports/BAO_CAO_V2.md) | Báo cáo nâng cấp v2: nguyên nhân, thuật toán, thay đổi, kết quả, hướng dẫn chạy trên kit |
| [docs/reports/BAO_CAO_TONG_QUAN.md](docs/reports/BAO_CAO_TONG_QUAN.md) | Báo cáo tổng quan v1 |
| [docs/architecture_v1.md](docs/architecture_v1.md) | Tài liệu kỹ thuật chi tiết (v1) |
| [docs/spec_v2.md](docs/spec_v2.md), [docs/rtl_notes_v2.md](docs/rtl_notes_v2.md) | Đặc tả và ghi chú RTL v2 |
| [specs/](specs) | Đặc tả toán học, quy tắc benchmark, sơ đồ Spec-Driven Development |
| [CHANGELOG.md](CHANGELOG.md) | Lịch sử phiên bản |

## Giấy phép

[MIT](LICENSE)
