# Ghi chú thiết kế RTL Kalman 2D v2 (`kalman_core.v`)

## 1. Tham số & Cổng giao tiếp mới

Tham số mặc định của `kalman_core.v` khớp `DEFAULT_V2` trong
`scripts/kalman_ref.py` và [bộ tham số đã tinh chỉnh](../results/v2/params_v2.json).

| Tham số | Giá trị cuối | Hex FP32 / Kiểu | Ý nghĩa |
|---|---|---|---|
| `DT` | `1.0` | `32'h3F800000` | Chu kỳ lấy mẫu $\Delta t$ |
| `R_DIAG` | `50.0` | `32'h42480000` | Phương sai nhiễu đo $R = 50\cdot I_2$ |
| `Q_PP` | `0.1875` | `32'h3E400000` | Nhiễu quá trình vị trí $Q_{00}, Q_{22}$ |
| `Q_PV` | `0.375` | `32'h3EC00000` | Hiệp phương sai chéo $Q_{01}, Q_{10}, Q_{23}, Q_{32}$ |
| `Q_VV` | `0.75` | `32'h3F400000` | Nhiễu quá trình vận tốc $Q_{11}, Q_{33}$ |
| `PV0` | `62.5` | `32'h427A0000` | Phương sai vận tốc khởi tạo ($P_0 = \mathrm{diag}(R, PV_0, R, PV_0)$) |
| `GATE` | `75.0` | `32'h42960000` | Ngưỡng bình phương khoảng cách Mahalanobis. Đặt `0` hoặc `+inf` để tắt gate |
| `MAX_REJ` | `2` | `integer` (`32'h00000002`) | Số mẫu bị gate liên tiếp tối đa trước khi ép nhận |

Cổng ra thêm (giữ nguyên toàn bộ cổng cũ và định dạng gói UART 11/19 byte):
- `output reg gated`: `1` nếu mẫu vừa hoàn thành (`done`) bị loại bởi innovation gate.
- `output reg trk`: `1` khi track đã được khởi tạo từ phép đo hợp lệ đầu tiên; `0` sau reset `rst_n` hoặc khi toàn bộ mẫu trước đó đều mất (`meas_valid = 0`).
- `kalman_top.v`: nối `LEDR[12] = kf_gated`.
- `kf_jtag_top.v`: nối `kf_gated` vào `in_prb[55]` và `LEDG[3]`, `kf_trk` vào `LEDG[4]`.

## 2. Thay đổi FSM & Lịch tính toán song song

FSM rút gọn từ **11 trạng thái (v1)** xuống **9 trạng thái (v2)**:

| Trạng thái | `step` | Khối hoạt động song song | Ghi chú v2 |
|---|---|---|---|
| `ST_IDLE` | `0` | — | Khi `start` và `!trk`: nếu `meas_valid=1` thì gán $\hat{x}=[z_x,0,z_y,0], P=\mathrm{diag}(R,PV_0,R,PV_0), \text{trk}\leftarrow 1$, sang thẳng `ST_DONE`; nếu `meas_valid=0` giữ nguyên $\hat{x}=0$, sang `ST_DONE`. |
| `ST_S1` | `1` | `mm1`: $A\hat{x}$ (4 lượt) \|\| `mm2`: $AP$ (16 lượt) | Giữ nguyên v1 |
| `ST_S2` | `2` | `mm2`: $(AP)A^\top$ (16 lượt) | Giữ nguyên v1 |
| `ST_S2A` | `2` | `add1`: $P^- = APA^\top + Q$ | `Q_c` có thêm phần tử ngoài chéo `Q_PV`; nếu `meas_valid=0` -> gán $\hat{x}=\hat{x}^-, P=P^-, \text{gated}=0$, sang `ST_DONE` |
| `ST_S3A` | `3` | `add1`: $S = HP^-H^\top + R$ \|\| `add2`: $e = z - H\hat{x}^-$ | Tính $e=[e_x, e_y]$ song song với $S$, không tốn thêm chu kỳ |
| *(bỏ `ST_S3D`)* | — | — | Bỏ bước $\det(S)$ vì $S$ chéo, tính trực tiếp $1/S_{00}, 1/S_{11}$ |
| `ST_S4` | `4` | `div0/1`: $S_{i0}=1/S_{00}, S_{i1}=1/S_{11}$ \|\| `mm1`: $e_x^2, e_y^2$ (2 lượt) | `mm1` tính $e_x^2, e_y^2$ lồng vào 28 chu kỳ chia; kiểm tra cả `d0_ok && d1_ok` |
| `ST_S5` | `5` | `mm2`: $K = P^-H^\top S^{-1}$ (4 lượt) \|\| `mm1`: $d^2 = e_x^2 S_{i0} + e_y^2 S_{i1}$ (1 lượt) | Cuối `ST_S5`: nếu `gate_en && (d2 > GATE) && (rej_cnt < MAX_REJ)` -> `rej_cnt++`, giữ $\hat{x}^-, P^-$, `gated=1`, nhảy `ST_DONE` |
| `ST_S6` | `6` | `mm1`: $K\cdot e$ (2 lượt) -> `add3`: $\hat{x}^- + Ke$ \|\| `mm2`: $(KH)P^-$ (16 lượt) -> `add1`: $P^- - KHP^-$ | Hợp nhất `ST_S6` ($Kz$) và `ST_S7` ($KH\hat{x}^-$) của v1 nhờ dùng trực tiếp phần dư $e$ |
| `ST_DONE` | `0` | — | Phát xung `done`, chốt `cycles` và `gated`, quay về `ST_IDLE` |

## 3. Số chu kỳ thực tế (đo từ `tb_kalman_core.v`)

So với v1 (`152` chu kỳ khi có đo, `56` chu kỳ khi mất đo):

| Trường hợp mẫu | Số chu kỳ (`start` -> `done`) | Thay đổi so với v1 |
|---|---|---|
| Khởi tạo hoặc chưa có track (`trk=0`) | **2** | v1 dùng 152 chu kỳ nếu có đo, 56 chu kỳ nếu mất đo |
| Mất mẫu đo (`trk=1, meas_valid=0`) | **56** | Không đổi (`S1`=24, `S2`+`S2A`=28, `DONE`=4) |
| Bị gate loại (`gated=1`) | **102** | Tiết kiệm 29 chu kỳ so với cập nhật |
| Có đo & chấp nhận (`gated=0`) | **131** | Giảm **21 chu kỳ** so với v1 (152 -> 131) |

Chi tiết từng `step` trung bình trên `tc02_cv` (60 mẫu: 1 mẫu khởi tạo + 59 mẫu chấp nhận):
`bước 1: 24`, `bước 2: 28`, `bước 3: 3`, `bước 4: 28`, `bước 5: 12`, `bước 6: 29`.

Hồi quy Icarus với bộ tham số cuối

- `make -C kalman_2d_fpga core` khớp bit **1716/1716** trên 9 kịch bản. Có 2 mẫu bị gate ở `tc05_outlier`, 4 ở `tc09_circle_outlier` và 18 ở `tc11_long`.
- `make -C kalman_2d_fpga top` kiểm tra **16 gói UART, 0 lỗi**.
- `make -C kalman_2d_fpga fp` kiểm tra các khối FP32 với **0 sai lệch**.
- Mô phỏng tự kiểm tra JTAG đạt **400/400**, với HEX hiển thị `400P 131`.
- Questa chưa chạy lại do thiếu license.

[Bảng chỉ số sai số v1/v2](../results/v2/metrics_v2.md) dùng đầu ra RTL cho 9 ca core và vector FP32 kỳ vọng cho `tc07_uart`.

## 4. Tài nguyên ước tính & Phân tích timing (Quartus II 13.0sp1, Cyclone IV GX)

Baseline v1 (`quartus/output_files/kalman_de2i_150.fit.summary` & `.sta.rpt`):
- Tài nguyên v1: `33,586 / 149,760` LE (22%), `10,004` FF (7%), `56 / 720` bộ nhân 9-bit (8%), `462` memory bits.
- Timing v1: Fmax `59.0 MHz` (slack `+3.052 ns` ở 50 MHz, Slow 1200mV 85C). Đường găng v1 đi từ `state.ST_S3A` qua bộ MUX 512-bit vào `u_add1|fp32_add|my1[3]` (data delay `16.829 ns`), và đường thứ hai từ `state.ST_S6` qua MUX vào `u_mm2|fp32_mul:u_m1|p1` (`16.751 ns`).

Thay đổi tài nguyên & timing dự kiến ở v2:
- **Thanh ghi (FF)**. Bỏ `det` (32), `Kz[0:3]` (128), `KHx[0:3]` (128), tổng cộng 288 bit. Thêm `e_r[0:1]` (64), `ex2, ey2, d2` (96), `trk, gated, gated_r, d0_ok, d1_ok, a1_sub_r` (6), `rej_cnt` (8), `mm1_sel, mm2_sel, a1_sel` (6), tổng cộng 180 bit. Ước tính giảm 108 bit thanh ghi trước tổng hợp. Số khối `fp32_mul`, `fp32_add` và `fp32_div` giữ như v1.
- **Logic tổ hợp & Timing**:
  - Tách điều khiển MUX dữ liệu của `u_mm1`, `u_mm2`, `u_add1` sang các thanh ghi chọn 2-bit riêng (`mm1_sel`, `mm2_sel`, `a1_sel`) gán trước khi vào trạng thái, loại bỏ logic giải mã FSM 9–11 trạng thái ra khỏi đường dữ liệu 512-bit vào `fp32_add` và `fp32_mul`.
  - Bỏ hoàn toàn MUX đầu vào của `u_add2` (luôn nối `z - Hx̂⁻`) và `u_add3` (luôn nối `x̂⁻ + Ke`).
  - `u_mm2` giảm từ 5 nguồn chọn (v1 có thêm `D_DET`) xuống 4 nguồn chọn.
  - Phép so sánh gate `d2[30:0] > GATE[30:0]` (31-bit không dấu) thực hiện trên thanh ghi `d2` đã chốt ở chu kỳ 9 của `ST_S5`, hoàn toàn tách khỏi đường găng số học và có 3 chu kỳ dư trước khi `ST_S5` kết thúc ở chu kỳ 12.
- **Rủi ro timing**: Máy hiện tại không cài Quartus II 13.0sp1 nên chưa chạy lại Fitter/STA. Tuy `mm1` tăng từ 3 lên 4 nguồn MUX (3:1 -> 4:1 trên bus A/B), việc loại bỏ giải mã `state` bằng `mm1_sel` 2-bit và giảm `u_mm2` giúp đường găng dự kiến giữ ngang hoặc tốt hơn v1 (> 50 MHz). Cần chạy lại compile Quartus trên Windows trước khi nạp board để xác nhận slack setup `CLOCK_50` $\ge 0$.

Trên Windows, chạy [build_v2.ps1](../quartus/build_v2.ps1) để compile và tạo
`results/v2/quartus_v2_summary.txt`. Tùy chọn `-Jtag` bổ sung project `kf_jtag`.

## 5. Hướng dẫn chạy lại mô phỏng

Chạy từ thư mục gốc repo bằng Icarus Verilog.

```bash
make -C kalman_2d_fpga fp
PATH="/home/tung/kalman_2d_fpga/.venv/bin:$PATH" make -C kalman_2d_fpga core
make -C kalman_2d_fpga top
```

Để mô phỏng tự kiểm tra JTAG, chạy các lệnh sau từ thư mục gốc repo.
Vector ROM được đồng bộ với `*_hw.txt` và `*_exp.hex` bằng `gen_rom.py`.

```bash
/home/tung/kalman_2d_fpga/.venv/bin/python jtag_board_test/scripts/gen_rom.py
cd jtag_board_test/quartus/kf_jtag
iverilog -g2005 -s tb_kf_jtag_top -o /tmp/kf_jtag.vvp \
  ../../../kalman_2d_fpga/rtl/core/*.v ../../rtl/hex7seg.v ../../rtl/kf_jtag_top.v \
  ../../sim/altsource_probe_stub.v ../../sim/tb_kf_jtag_top.v
vvp -n /tmp/kf_jtag.vvp
```

## 6. Xử lý mẫu không hữu hạn và giới hạn loại mẫu (TASK-0003)

- **RTL-001.** Khi nhận `start` ở trạng thái rảnh, lõi chốt cờ hợp lệ từ `meas_valid` và trường số mũ của cả hai tọa độ. Mẫu có tọa độ NaN hoặc ±Inf đi theo nhánh mất mẫu, không khởi tạo track, không tăng bộ đếm loại mẫu và không bật `gated`. Track đã khởi tạo vẫn dự đoán trạng thái và hiệp phương sai. Cách giải mã gói UART và bố cục probe JTAG được giữ nguyên.
- **RTL-002.** Sau khi tính d², lõi giữ kết quả dự đoán và bật `gated` nếu d² là NaN hoặc ±Inf. Nhánh này giữ nguyên bộ đếm, kể cả khi đã chạm giới hạn hoặc tắt ngưỡng, để tránh cập nhật bằng phép tính không hữu hạn.
- **RTL-003.** Bộ đếm và giới hạn so sánh là unsigned 16 bit. Với `MAX_REJ` từ 0 đến 65535, chỉ lần loại do vượt ngưỡng hữu hạn khi bộ đếm còn dưới giới hạn mới tăng bộ đếm. Mẫu hữu hạn đủ điều kiện cập nhật đặt bộ đếm về 0. Giá trị tham số ngoài khoảng được chặn về đầu mút tương ứng.
- `kalman_hw_f32_info` và `kalman_hw_f32` áp dụng cùng quy tắc trên các cặp đo. Dùng một tọa độ NaN để biểu diễn mẫu bị vô hiệu hóa bởi phía gọi. Không thay đổi mô hình V1.
- Với cấu hình mặc định, số chu kỳ của các nhánh hiện có vẫn là 131 (cập nhật), 102 (loại do gate), 56 (dự đoán khi thiếu mẫu) và 2 (xử lý khi chưa có track). So sánh số mũ tọa độ nằm ở đầu vào điều khiển. Kiểm tra d² dùng thanh ghi kết quả hiện có và không thêm tầng vào các phép FP32.

Chạy các test tại thư mục gốc repo.

```bash
make -C kalman_2d_fpga issue001 core-fsm AUDIT=../verification/rtl-fix-0003
```
