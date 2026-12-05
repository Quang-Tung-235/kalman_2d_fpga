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

![MSE và RMSE của 10 kịch bản](results/v2/summary_mse_rmse_all_tc.png)

| Ngoại lai (tc05) | Quỹ đạo tròn có ngoại lai (tc09) |
|---|---|
| ![tc05](results/v2/tc05_outlier_hw_v1_vs_v2.png) | ![tc09](results/v2/tc09_circle_outlier_hw_v1_vs_v2.png) |

Bảng đầy đủ: [results/v2/metrics_all_tc.md](results/v2/metrics_all_tc.md). Phân tích chi tiết: [docs/BAO_CAO_V2.md](docs/BAO_CAO_V2.md).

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

Chi tiết FSM, pipeline và số chu kỳ: [docs/TECHNICAL_DOCUMENTATION.md](docs/TECHNICAL_DOCUMENTATION.md) (v1) và
[docs/RTL_V2_NOTES.md](docs/RTL_V2_NOTES.md) (v2). Đặc tả toán học: [specs/mathematical-spec.md](specs/mathematical-spec.md).

## Cấu trúc thư mục

```text
kalman_2d_fpga/
├── rtl/                 Verilog của thiết kế chính
│   ├── core/            fp32_add, fp32_mul, fp32_div, mat_mul, mat_add, kalman_core
│   ├── comm/            uart_rx, uart_tx, packet_parser, packet_builder
│   └── top/             kalman_top (top-level cho board, giao tiếp UART)
├── tb/                  testbench Icarus/ModelSim
│   └── vectors/         vector kiểm thử: đo (*_meas.hex), truth, kỳ vọng FP32, đầu ra RTL
├── sim/                 script ModelSim/Questa (.do)
├── scripts/             Python: mô hình FP32 bit-exact, mô hình float64, sinh vector, so sánh, vẽ hình, chạy board
├── quartus/             project Quartus II 13.0sp1 cho DE2i-150 (.qsf, .sdc, create_project.tcl, build_v2.ps1)
├── board_tests/
│   ├── jtag/            kiểm thử lõi trên board chỉ cần USB-Blaster (In-System Sources & Probes) và test I/O
│   └── uart/            chẩn đoán đường USB-UART, script chạy board qua UART
├── results/
│   ├── v2/              số liệu và hình của v2 (mô phỏng RTL, Monte-Carlo, held-out)
│   └── v1/              kết quả board, báo cáo Quartus, .sof và hình của v1
├── docs/                tài liệu kỹ thuật và báo cáo (tiếng Việt)
├── specs/               đặc tả toán học và quy tắc benchmark đăng ký trước
├── research/            benchmark Monte-Carlo, bộ lọc ứng viên, các thí nghiệm EXP-0001..0007
├── verification/        bằng chứng kiểm chứng: lint, audit RTL, các bản sửa lỗi
├── Makefile             mô phỏng và kiểm thử (Icarus Verilog)
└── requirements.txt     thư viện Python
```

## Bắt đầu nhanh

Cần Linux (hoặc WSL) với [Icarus Verilog](https://github.com/steveicarus/iverilog) và Python 3 (đã thử với Icarus 12, Python 3.12).

```bash
git clone https://github.com/Quang-Tung-235/kalman_2d_fpga.git && cd kalman_2d_fpga
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
make test          # FP32 unit, 9 kịch bản lõi Kalman (bit-exact), top UART, FP góc, NaN/Inf, FSM
make report-all    # bảng MSE/RMSE và hình tổng hợp trong results/v2/
```

| Lệnh | Việc làm |
|---|---|
| `make core` | Mô phỏng lõi với 9 kịch bản, so bit-exact với mô hình FP32 (`scripts/compare.py`) |
| `make fp` | Kiểm tra fp32_add/mul/div với 480.576 phép tính |
| `make top` | Mô phỏng toàn hệ thống qua UART (16 gói) |
| `make vectors` | Sinh lại vector kiểm thử |
| `python scripts/plot_results.py all --compare` | Vẽ quỹ đạo và sai số, so sánh v1/v2 |

## Chạy trên FPGA

- **Biên dịch Quartus** (Windows, PowerShell): `cd quartus; powershell -ExecutionPolicy Bypass -File .\build_v2.ps1 -Jtag`
- **Kiểm thử qua JTAG** (chỉ cần USB-Blaster): [docs/board_jtag.md](docs/board_jtag.md)
- **Chạy qua UART** (module CP2102 ở GPIO[0]/GPIO[1]): [docs/uart_top.md](docs/uart_top.md)
- Hướng dẫn đầy đủ: [docs/BAO_CAO_V2.md §8](docs/BAO_CAO_V2.md)

Nạp `.sof` qua JTAG chỉ ghi vào SRAM của FPGA, mất khi tắt nguồn; repo không ghi flash cấu hình.

## Kiểm chứng

Kiểm chứng theo ba lớp:
1. Mô hình tham chiếu float64 và một hiện thực ma trận đầy đủ độc lập.
2. Mô hình FP32 bit-exact (`scripts/kalman_ref.py`).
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
| [docs/BAO_CAO_V2.md](docs/BAO_CAO_V2.md) | Báo cáo nâng cấp v2: nguyên nhân, thuật toán, thay đổi, kết quả, hướng dẫn chạy board |
| [docs/BAO_CAO_TONG_QUAN.md](docs/BAO_CAO_TONG_QUAN.md) | Báo cáo tổng quan v1 |
| [docs/TECHNICAL_DOCUMENTATION.md](docs/TECHNICAL_DOCUMENTATION.md) | Tài liệu kỹ thuật chi tiết (v1) |
| [docs/V2_SPEC.md](docs/V2_SPEC.md), [docs/RTL_V2_NOTES.md](docs/RTL_V2_NOTES.md) | Đặc tả và ghi chú RTL v2 |
| [specs/](specs) | Đặc tả toán học, quy tắc benchmark |

## Giấy phép

[MIT](LICENSE)
