# Kalman Filter 2D trên FPGA DE2i-150 — phần phần cứng & RTL (Hà Quang Tùng)

Lõi Kalman 2D số thực FP32 dựa trên bài báo
"FPGA Implementation of a Pipelined Kalman Filter for Object Tracking in Two Dimensions"
(Choi et al., IJASEIT 2024), giao tiếp laptop qua UART 115200 baud.

Lõi v2 khởi tạo vị trí từ phép đo hợp lệ đầu tiên, dùng mô hình nhiễu gia tốc
và loại ngoại lai bằng innovation gate. Tham số mặc định gồm `DT=1`,
`R_DIAG=50`, `Q_PP=0.1875`, `Q_PV=0.375`, `Q_VV=0.75`, `PV0=62.5`,
`GATE=75` và `MAX_REJ=2`. Cổng `gated` báo mẫu vừa hoàn thành bị loại,
cổng `trk` báo track đã khởi tạo. UART top đưa `gated` ra `LEDR[12]`.
Xem [ghi chú RTL v2](RTL_V2_NOTES.md) để biết giá trị hex và lịch FSM.

## Cây thư mục

```
kalman_2d_fpga/
├── rtl/
│   ├── core/   fp32_mul.v  fp32_add.v  fp32_div.v  mat_mul.v  mat_add.v
│   │           positional_transform.v  kalman_core.v
│   ├── comm/   uart_rx.v  uart_tx.v  packet_parser.v  packet_builder.v
│   └── top/    kalman_top.v
├── tb/         tb_fp32_units.v  tb_kalman_core.v  tb_kalman_top.v
│   └── vectors/            (file .hex/.csv do scripts/ tạo ra)
├── scripts/    kalman_ref.py  gen_vectors.py  gen_fp_vectors.py  compare.py  report_v2.py
├── sim/        run_fp.do  run_core.do  run_top.do      (ModelSim)
├── quartus/    create_project.tcl  kalman_de2i_150.sdc  build_v2.ps1
├── results/v2/ chỉ số sai số và hình so sánh v1/v2
├── board_tests/ jtag/ (test qua USB-Blaster), uart/ (chẩn đoán UART)
├── results/v1/ kết quả, báo cáo Quartus và .sof của v1
├── docs/       tài liệu và báo cáo
└── Makefile    (Icarus Verilog: make vectors | fp | core | top | test)
```

## Mô phỏng và tạo báo cáo

```bash
make fp
make core
make top
python scripts/plot_results.py all --compare
python scripts/report_v2.py
```

Dùng Python có NumPy và Matplotlib (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`);
Makefile tự dùng `.venv` nếu có. `*_hw.txt` từ mô phỏng core có sáu cột
`x vx y vy cycles gated`.

## Biên dịch và thử qua UART trên Windows

```powershell
.\quartus\build_v2.ps1
.\quartus\build_v2.ps1 -QuartusBin 'C:\altera\13.0sp1\quartus\bin64' -Jtag
& 'C:\altera\13.0sp1\quartus\bin64\quartus_pgm.exe' -m jtag -o "p;quartus/output_files/kalman_de2i_150.sof"
python scripts/board_smoke_test.py COM5
python scripts/board_run.py COM5 all
```

`build_v2.ps1` mặc định chỉ build project UART. `-Jtag` build thêm `kf_jtag`.
Báo cáo Fitter và TimeQuest được tổng hợp vào `results/v2/quartus_v2_summary.txt`.

## Kết quả mô phỏng

- 480.576 phép nhân/cộng/trừ/chia: khớp từng bit với NumPy float32.
- Lõi Kalman khớp bit **1716/1716** trên 9 kịch bản. Mô phỏng top kiểm tra **16 gói UART, 0 lỗi**.
- Cập nhật mất **131 chu kỳ** (**2,62 µs** ở 50 MHz), mất phép đo sau khi có track mất **56 chu kỳ**.
- Mẫu bị gate mất **102 chu kỳ**. Khởi tạo hoặc chưa có track mất **2 chu kỳ**.
- Vòng PC → FPGA → PC qua UART mất khoảng 2,6 ms ở 115200 baud trong mô phỏng.
- Questa chưa chạy lại do thiếu license. Tài nguyên và timing của v2 cần được đo bằng Quartus.

[Bảng chỉ số 10 kịch bản](../results/v2/metrics_v2.md) · [RMSE có đo](../results/v2/summary_rmse.png) · [Sai số lớn nhất](../results/v2/summary_max_error.png)

## Giao thức UART (thống nhất với phía PC)

- 115200 baud, 8N1. Float32 little-endian.
- PC → FPGA (11 byte): `AA 55 | X | Y | CS`,  FPGA → PC (19 byte): `55 AA | x̂ | vx | ŷ | vy | CS`.
- CS = XOR các byte payload. Mất vật thể: gửi X = Y = NaN → FPGA chỉ dự đoán.
- Dây: TXD USB-UART (3,3 V) → GPIO[0] (PIN_G16), RXD ← GPIO[1] (PIN_F17), GND chung.
