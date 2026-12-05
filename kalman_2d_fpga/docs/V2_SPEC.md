# Kalman 2D FPGA — đặc tả bản v2 (nguồn chung cho mọi agent)

Bản v1 đã được lưu nguyên vẹn ở `/home/tung/kalman_2d_fpga/archive/v1_baseline/` (CHỈ ĐỌC, không sửa).
Thư mục làm việc v2: `/home/tung/kalman_2d_fpga/{kalman_2d_fpga,jtag_board_test,uart_board_test}` (git local, nhánh master, commit `v1 baseline snapshot`).

## Môi trường
- Mô phỏng: Icarus Verilog (`iverilog -g2005`, `make core|top|fp` trong `kalman_2d_fpga/`) và Questa FSE (`vsim`, `vlog` trong PATH, chạy `vsim -c -do sim/run_core.do`).
- Python: dùng `/home/tung/kalman_2d_fpga/.venv/bin/python` (có numpy 2 + matplotlib). `python3` hệ thống bị lỗi matplotlib.
- KHÔNG có Quartus và KHÔNG có board trên máy này. Không chạy được synth / nạp board. Giữ RTL tổng hợp được bằng Quartus II 13.0sp1 (Verilog-2001, không SystemVerilog, không `$clog2` trong port, không initial trong RTL tổng hợp trừ ROM).
- File vector `*_hw.txt` cũ dùng CRLF; file mới có thể dùng LF.

## Chẩn đoán v1 (đã đo)
| tc | RMSE đo | RMSE lọc (toàn bộ) | RMSE lọc (bỏ 10 mẫu đầu) | max lỗi lọc k<10 | % mẫu lọc tệ hơn đo |
|---|---|---|---|---|---|
| tc02_cv | 10.19 | 6.61 | 6.48 | 16.0 | 13% |
| tc03_zigzag | 10.96 | 10.16 | 8.81 | 24.3 | 39% |
| tc04_occlusion | 10.37 | 7.17 | 7.40 | 8.0 | 18% |
| tc05_outlier | 40.05 | 22.83 | 24.84 | 10.4 (k≥10: 87.7) | 38% |
| tc06_circle | 9.74 | **16.87** (tệ hơn đo!) | 5.86 | **91.1** | 31% |

Nguyên nhân:
1. **Khởi tạo x̂0 = 0, P0 = 100·I** trong khi vật ở (470, 240): mẫu đầu gây quá độ lớn, vận tốc ước lượng vọt lên, lỗi lọc tới 91 px. `compare.py` bỏ 10 mẫu đầu nên che mất điều này.
2. **Q = 1·I4** không phải mô hình nhiễu gia tốc chuẩn (không có tương quan vị trí–vận tốc), không được tinh chỉnh theo từng kịch bản.
3. **Không loại ngoại lai**: mọi phép đo hữu hạn đều được cập nhật → tc05 lệch 87 px.
4. Không có thước đo theo từng mẫu (max lỗi, % mẫu lọc tệ hơn đo, RMSE vận tốc), nên đồ thị "lúc tốt lúc xấu" không được phản ánh trong báo cáo.

## Thuật toán v2 (mỗi trục độc lập, S luôn chéo)
Tham số (Verilog `parameter [31:0]`, FP32 hex; giá trị cuối do bước tinh chỉnh chọn):
`DT`, `R_DIAG` (=50), `Q_PP`, `Q_PV`, `Q_VV` (Q mỗi trục = [[Q_PP,Q_PV],[Q_PV,Q_VV]], mặc định DWNA q·[[dt⁴/4, dt³/2],[dt³/2, dt²]]), `PV0` (phương sai vận tốc khi khởi tạo), `GATE` (ngưỡng Mahalanobis d², FP32; 0 hoặc +inf = tắt), `MAX_REJ` (số mẫu liên tiếp tối đa bị loại, số nguyên, ví dụ 3).

Thanh ghi thêm: `trk` (đã khởi tạo track), `rej_cnt`, cờ ra `gated` (mẫu vừa rồi bị loại), `init_done`.

Mỗi lần `start`:
1. **trk = 0 và meas_valid = 1** → khởi tạo: x̂ = [zx, 0, zy, 0], P = diag(R_DIAG, PV0, R_DIAG, PV0), trk = 1, rej_cnt = 0. Không predict. Xuất x̂.
2. **trk = 0 và meas_valid = 0** → không đổi trạng thái (vẫn 0), xuất x̂ = 0.
3. Ngược lại: predict x̂⁻ = F x̂, P⁻ = F P Fᵀ + Q.
   - meas_valid = 0 → x̂ = x̂⁻, P = P⁻ (như v1).
   - meas_valid = 1 → S00 = P⁻[0][0]+R, S11 = P⁻[2][2]+R; Si0 = 1/S00, Si1 = 1/S11; ex = zx − x̂⁻[0], ey = zy − x̂⁻[2]; d² = ex²·Si0 + ey²·Si1.
     - Nếu gate bật và d² > GATE và rej_cnt < MAX_REJ → **loại**: x̂ = x̂⁻, P = P⁻, rej_cnt++, gated = 1.
     - Ngược lại → **chấp nhận**: rej_cnt = 0, K = P⁻Hᵀ·S⁻¹, x̂ = x̂⁻ + K·e, P = P⁻ − (KH)P⁻.
4. Reset (rst_n) → x̂ = 0, P = diag(R,PV0,R,PV0), trk = 0, rej_cnt = 0.

Giao diện ngoài của `kalman_core` giữ nguyên (thêm cổng ra mới là được: `gated`, `trk`). Gói UART 11/19 byte giữ nguyên định dạng để script PC cũ vẫn dùng được.

## Phân công
- **Codex** (Python, thuật toán, đánh giá): `scripts/kf_model_v2.py` (mô hình float64 v2 có tham số), `scripts/tune_v2.py` (quét tham số), kịch bản mới trong `gen_vectors.py`, thước đo mới trong `compare.py`, `plot_results.py`, ghi `results/v2/tuning.md` + `results/v2/params_v2.json`. KHÔNG sửa RTL và KHÔNG sửa `kalman_hw_f32` trong `kalman_ref.py`.
- **Antigravity** (RTL): `rtl/core/kalman_core.v` v2, `kalman_hw_f32` v2 trong `kalman_ref.py` (bit-exact với RTL), testbench, `sim/*.do`, `Makefile`, `jtag_board_test` (kf_jtag_top/gen_rom/tb), `kalman_top.v` (LED cho `gated`). KHÔNG sửa các file Codex sở hữu.
- **Claude** (điều phối): kiểm tra chéo, tích hợp tham số, chạy hồi quy, viết báo cáo.

## Giao diện Python chung
- `kalman_ref.py` giữ `f2h`, `h2f`, và `kalman_hw_f32(meas, params=None)` → list `[x, vx, y, vy]` (float32) mỗi mẫu. `params=None` = tham số mặc định v2 (dict `DEFAULT_V2` trong `kalman_ref.py`, khóa: `DT, R, Q_PP, Q_PV, Q_VV, PV0, GATE, MAX_REJ`). Thêm `kalman_hw_f32_info(meas, params=None)` trả thêm cờ `gated` từng mẫu. Giữ hàm v1 dưới tên `kalman_hw_f32_v1` để so sánh.
- `kf_model_v2.py` (Codex) có `kalman_f64_v2(meas, params)` cùng khóa tham số, trả `(states Nx4, gated N)`; và `PARAMS_V1` để tái tạo v1 (Q=I, x0=0, P0=100I, không gate).
- `params_v2.json` (Codex ghi) là nơi duy nhất chứa giá trị tham số đã chọn; Claude sẽ chép vào `DEFAULT_V2` và parameter Verilog.
