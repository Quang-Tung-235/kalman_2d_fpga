# Changelog

Đánh số theo [SemVer](https://semver.org/lang/vi/). Bản đầy đủ của từng phiên bản nằm trong tag Git tương ứng.

## [Chưa phát hành]

### Thay đổi
- Tổ chức lại thư mục theo bố cục RTL/FPGA chuẩn. Hành vi RTL và kết quả số không đổi.
  - RTL dùng chung chia thành `rtl/fp32`, `rtl/kalman`, `rtl/uart`.
  - Danh sách file `rtl/filelists/*.f` là nguồn duy nhất cho Icarus, ModelSim, Verilator và Quartus.
  - Phần riêng của kit chuyển vào `fpga/de2i150/`. Mỗi project có một `create_project.tcl` gồm thiết bị, file nguồn, gán chân và SDC.
  - Script PC chạy trên kit chuyển vào `host/uart`, `host/jtag`.
  - Mô hình tham chiếu chuyển vào `model/`, tham số vào `config/params_v2.json`, hình vào `results/v2/figures/`.
  - Testbench chia thành `tb/unit`, `tb/core`, `tb/system`.
- `Makefile`:
  - Có `make help` và `make lint`.
  - `make fp` tự sinh `fp_vectors.hex` (14 MB). File này không còn lưu trong git.
  - File biên dịch mô phỏng ghi vào `build/`.
- `plot_results.py all --board` bỏ qua kịch bản chưa có kết quả trên kit.

### Đã xóa
- File sinh ra hoặc trùng lặp:
  - database Quartus,
  - `.qws`, `modelsim.ini`,
  - bản sao vector,
  - hình v1 trùng,
  - báo cáo Quartus v1 đầy đủ (vẫn còn `*.summary`; bản đầy đủ và `.sof` nằm trong Release `v1.0.0`).

## [2.0.1-rc.1] — 2026-12-04
- Sửa ISSUE-001: chặn NaN/Inf làm hỏng trạng thái, bộ đếm loại mẫu bão hòa, `REJ_LIMIT` viết lại theo Verilog-2001.
- Đã kiểm chứng bằng mô phỏng RTL. Chưa đo Quartus và chưa chạy trên kit.

## [2.0.0] — 2026-12-04
- Khởi tạo track từ phép đo đầu tiên, nhiễu quá trình DWNA, gate Mahalanobis (GATE = 75, tối đa 2 lần liên tiếp).
- RMSE sau lọc gộp 10 kịch bản giảm từ 16,52 px xuống 7,31 px (mô phỏng RTL).

## [1.0.0] — 2026-12-04
- Bản v1 gốc: lõi Kalman 2D FP32, UART 115200, đo trên kit DE2i-150 (33.586 LE, 59,0 MHz).
