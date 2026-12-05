# Báo cáo nâng cấp v2 — Bộ lọc Kalman 2D FP32 trên FPGA DE2i-150

> Báo cáo v1 giữ nguyên ở `docs/reports/BAO_CAO_TONG_QUAN.md`; kết quả và báo cáo Quartus của v1 ở `results/v1/`.

## 0. Tóm tắt

| Câu hỏi | v1 | v2 |
|---|---|---|
| Lọc có tốt hơn phép đo thô không? | **Không phải lúc nào**: tc06 RMSE 16,87 px > đo 9,74 px; tc10 11,81 > 10,62 | **Có, cả 10/10 kịch bản** (RMSE trên các mẫu có đo) |
| Quá độ đầu chuỗi | Lỗi tới **91 px** (tc06) vì x̂0 = 0 | Khởi tạo từ phép đo đầu → max tc06 **21 px** |
| Ngoại lai (outlier 150 px) | Kéo lệch tới **87,7 px** (tc05), **152 px** (tc09) | Gate Mahalanobis loại → max **19,9 px**, **18,2 px** |
| Độ trễ lõi / mẫu (50 MHz) | 152 chu kỳ = 3,04 µs | **131 chu kỳ = 2,62 µs** (nhanh hơn 14 %) |
| Kiểm chứng | 400/400 bit-exact | **1716/1716 bit-exact** RTL ↔ mô hình FP32 (9 kịch bản, kể cả cờ `gated`), UART 16 gói 0 lỗi, FP32 480.576 phép 0 sai, tự kiểm tra JTAG 400/400 |
| Chưa làm được trên máy này | — | Questa (thiếu license), Quartus (Fmax/tài nguyên), chạy board → **mục 8** hướng dẫn bạn làm trên Windows |

![RMSE](../../results/v2/figures/summary_rmse.png)

## 1. Vì sao v1 "lúc ổn lúc không"

Chẩn đoán chi tiết ở `docs/spec_v2.md`. Bốn nguyên nhân:

1. **Khởi tạo x̂0 = 0, P0 = 100·I** trong khi vật ở xa gốc, ví dụ (470, 240). Mẫu đầu gây quá độ lớn: vận tốc ước lượng vọt lên và lỗi lên tới 91 px. `compare.py` v1 bỏ 10 mẫu đầu nên con số 5,86 px trong báo cáo v1 che mất điều này.
2. **Q = 1·I4** không phải mô hình nhiễu gia tốc chuẩn: thiếu tương quan vị trí–vận tốc và chưa được tinh chỉnh. Hậu quả là zigzag: 39 % số mẫu lọc tệ hơn đo.
3. **Không loại ngoại lai**: phép đo nào cũng được dùng để cập nhật.
4. **Thiếu thước đo theo từng mẫu**: không có max lỗi, % mẫu tệ hơn đo hay RMSE vận tốc.

## 2. Thuật toán v2 và tham số

Mỗi trục độc lập, trạng thái `[x, vx, y, vy]`, Δt = 1:

1. **Khởi tạo track** ở phép đo hợp lệ đầu tiên: x̂ = [zx, 0, zy, 0], P = diag(R, PV0, R, PV0), không predict (2 chu kỳ). Trước khi có track, lõi xuất 0. Các mẫu này được đếm riêng là `pre_track` và không tính vào sai số.
2. **Predict**: x̂⁻ = F x̂, P⁻ = F P Fᵀ + Q, với Q mỗi trục theo mô hình gia tốc trắng rời rạc (DWNA) q·[[¼, ½], [½, 1]].
3. **Mất đo**: x̂ = x̂⁻, P = P⁻.
4. **Có đo**:
   - S00 = P⁻₀₀ + R, S11 = P⁻₂₂ + R, S⁻¹ = diag(1/S00, 1/S11). S luôn chéo nên **bỏ được bước tính det**.
   - Phần dư e = z − Hx̂⁻, khoảng cách d² = ex²/S00 + ey²/S11.
   - Nếu d² > GATE và số mẫu bị loại liên tiếp `rej_cnt` < MAX_REJ thì **loại mẫu**: giữ x̂⁻, P⁻ và bật cờ `gated`.
   - Ngược lại cập nhật x̂ = x̂⁻ + K·e, P = P⁻ − KHP⁻. MAX_REJ bảo đảm vật thật sự đổi hướng sẽ không bị khóa mãi.

**Tham số chung cho mọi kịch bản** (`config/params_v2.json`, chép vào `parameter` của `kalman_core.v` và `DEFAULT_V2` trong `kalman_ref.py`):

| Tham số | Giá trị | FP32 hex | Ghi chú |
|---|---:|---|---|
| `DT` | 1 | `3F800000` | |
| `R_DIAG` | 50 | `42480000` | phương sai nhiễu đo (σ ≈ 7,07 px/trục) |
| `Q_PP` / `Q_PV` / `Q_VV` | 0,1875 / 0,375 / 0,75 | `3E400000` / `3EC00000` / `3F400000` | DWNA q = 0,75 |
| `PV0` | 62,5 | `427A0000` | phương sai vận tốc lúc khởi tạo |
| `GATE` | 75 | `42960000` | ngưỡng d²; 0 hoặc +inf = tắt gate |
| `MAX_REJ` | 2 | integer | số mẫu loại liên tiếp tối đa |

Các giá trị đều biểu diễn chính xác trong FP32. Cách chọn: quét **6.650 tổ hợp** (q × PV0 × GATE × MAX_REJ) bằng mô hình float64 trên 10 kịch bản. Mỗi kịch bản dùng vector cố định cộng **24 seed** Monte-Carlo để chọn, rồi kiểm tra trên **24 seed độc lập** khác. Điều kiện chọn:

- RMSE lọc không vượt RMSE đo thô ở mọi kịch bản.
- Zigzag/rẽ góc không bị gate khóa: luôn còn ít nhất một lần cập nhật trong hai phép đo đầu sau mỗi góc.

Chi tiết và đánh đổi ở `results/v2/tuning.md`. GATE = 75 nằm ở biên lưới ban đầu, nên đã kiểm tra lại với lưới mở rộng (GATE tới 300, q 0,5–1,25, PV0 37,5–100; 600 tổ hợp; `research/tools/gate_sensitivity.py`). GATE = 75 và 100 cho **cùng điểm chọn** (0,7865) và cùng 0 vi phạm. Đây là vùng phẳng: ngoại lai 150 px có d² hàng trăm, còn phép đo đúng hiếm khi vượt 75. Vì vậy giữ GATE = 75.

## 3. Đã thay đổi những gì (file và lý do)

| File | Thay đổi | Lý do |
|---|---|---|
| `rtl/kalman/kalman_core.v` | FSM 11 → 9 trạng thái. Thêm thanh ghi `trk`, `rej_cnt`, cổng ra `gated` và `trk`. Q đầy đủ (Q_PP/Q_PV/Q_VV), P reset = diag(R,PV0,R,PV0). Bỏ bước det, tính 1/S00 và 1/S11 bằng 2 bộ chia sẵn có. Tính e (add2), ex² và ey² (mm1) song song với phép chia, d² (mm1) song song với K. So sánh gate bằng phép so sánh số nguyên 31 bit. Cập nhật x̂ = x̂⁻ + K·e (gộp bước S6/S7 cũ). **Thanh ghi chọn toán hạng** `mm1_sel`, `mm2_sel`, `a1_sel` thay cho giải mã `state` trên MUX 512 bit | Chẩn đoán 1–3. Không thêm bộ nhân/cộng/chia FP32 nào. Rút ngắn lịch tính 21 chu kỳ. Đường găng v1 đi từ `state.ST_S3A` qua MUX vào `fp32_add`, nay MUX được điều khiển bởi thanh ghi |
| `fpga/de2i150/uart_top/rtl/kalman_top.v` | Nối `gated`, `trk`; **LEDR[12] = gated** | Gói UART 11/19 byte giữ nguyên |
| `model/kalman_ref.py` | `kalman_hw_f32(meas, params=None)` v2 bit-exact (đúng thứ tự từng phép FP32 của RTL), `kalman_hw_f32_info` (trả thêm cờ gated), `DEFAULT_V2`. Giữ `kalman_hw_f32_v1`, `kalman_f64` | Mô hình vàng cho kiểm chứng |
| `model/kf_model_v2.py` (mới) | `kalman_f64_v2(meas, params)` float64, `PARAMS_V1` tái tạo v1 (sai lệch ≤ 6e-13 so với `kalman_f64` cũ) | Mô hình toán học để tinh chỉnh và đối chiếu |
| `research/tools/tune_v2.py` (mới) | Quét tham số, Monte-Carlo, ghi `params_v2.json` và `tuning.md` | Chẩn đoán 2 |
| `scripts/gen_vectors.py` | Giữ tc02–tc07 **y hệt từng byte** (seed 2026). Thêm tc08–tc11 (seed 2027) | Kịch bản khó hơn |
| `scripts/compare.py` | Thêm thước đo: RMSE toàn bộ / trên mẫu có đo / bỏ 10 mẫu, max, p95, % mẫu tệ hơn đo, RMSE vận tốc, số mẫu bị gate, `pre_track`. Thêm cờ `--v1`, `--exp`, `--json` | Chẩn đoán 4 |
| `scripts/plot_results.py`, `report_v2.py` (mới) | ### 4.1 Hình từng kịch bản (đủ 10 phép test v2)

Mỗi hình có hai ô. Ô trái là quỹ đạo: đường đen là quỹ đạo thật, chấm cam là phép đo nhiễu, đường xanh dương là v2 (đầu ra mô phỏng RTL), đường xanh lá đứt là v1. Ô phải là sai số vị trí theo thời gian: vùng xám là đoạn mất đo, dấu × là mẫu bị gate loại. tc07 lấy từ `exp.hex` FP32, vì testbench UART không xuất đầu ra lõi. Sinh lại các hình: `python scripts/plot_results.py all --compare` và `python scripts/plot_results.py tc07_uart --exp --compare`.

**Hình 4.1 — tc02_cv** (thẳng đều)

![tc02_cv](../../results/v2/figures/tc02_cv_hw_v1_vs_v2.png)

**Hình 4.2 — tc03_zigzag** (zigzag 90°)

![tc03_zigzag](../../results/v2/figures/tc03_zigzag_hw_v1_vs_v2.png)

**Hình 4.3 — tc04_occlusion** (mất đo 15 mẫu)

![tc04_occlusion](../../results/v2/figures/tc04_occlusion_hw_v1_vs_v2.png)

**Hình 4.4 — tc05_outlier** (2 ngoại lai 150 px)

![tc05_outlier](../../results/v2/figures/tc05_outlier_hw_v1_vs_v2.png)

**Hình 4.5 — tc06_circle** (tròn r = 150)

![tc06_circle](../../results/v2/figures/tc06_circle_hw_v1_vs_v2.png)

**Hình 4.6 — tc07_uart** (16 mẫu test UART (FP32 exp.hex))

![tc07_uart](../../results/v2/figures/tc07_uart_exp_v1_vs_v2.png)

**Hình 4.7 — tc08_turn_occl** (rẽ góc + mất đo lúc rẽ)

![tc08_turn_occl](../../results/v2/figures/tc08_turn_occl_hw_v1_vs_v2.png)

**Hình 4.8 — tc09_circle_outlier** (tròn + 4 ngoại lai)

![tc09_circle_outlier](../../results/v2/figures/tc09_circle_outlier_hw_v1_vs_v2.png)

**Hình 4.9 — tc10_accel** (tăng/giảm tốc)

![tc10_accel](../../results/v2/figures/tc10_accel_hw_v1_vs_v2.png)

**Hình 4.10 — tc11_long** (1000 mẫu, 8 % mất đo, 2 % ngoại lai)

![tc11_long](../../results/v2/figures/tc11_long_hw_v1_vs_v2.png)

### 4.2 Hình tổng hợp

MSE và RMSE vị trí của 10 kịch bản (phép đo, v1, v2), trên vector cố định với v2 lấy từ RTL. Bảng số đầy đủ ở `results/v2/metrics_all_tc.md`; sinh lại bằng `make report-all`.

![MSE RMSE all](../../results/v2/figures/summary_mse_rmse_all_tc.png)

RMSE dự đoán trước 1 bước (p̂(k|k−1) = H·F·x̂(k−1|k−1)). Ô trái là vector cố định (chỉ một lần chạy nhiễu), ô phải là Monte-Carlo 100 seed mỗi kịch bản. Nên dựa vào ô phải, vì ô trái phụ thuộc vào một mẫu nhiễu duy nhất (ví dụ tc02, tc07).

![pred](../../results/v2/figures/summary_pred_rmse_all_tc.png)

RMSE lọc trên các mẫu có đo, và sai số vị trí lớn nhất từ khi có track:

| | |
|---|---|
| ![RMSE](../../results/v2/figures/summary_rmse.png) | ![max](../../results/v2/figures/summary_max_error.png) |

HELD-OUT là 9 họ quỹ đạo mới không dùng khi tinh chỉnh, 100 seed mỗi họ, float64, EXP-0007, trục dọc thang log. Ở `outlier_during_reacquisition`, v2 kém v1 (ISSUE-009). Ở `long_occlusion`, cả hai bộ lọc đều phải ngoại suy thẳng trong đoạn mất đo dài.

![heldout](../../results/v2/figures/heldout_rmse.png)

## 5. Số chu kỳ mới (đo trong mô phỏng, `start` → `done`)

| Trường hợp | v1 | v2 | @ 50 MHz |
|---|---:|---:|---:|
| Có đo, chấp nhận | 152 | **131** | 2,62 µs |
| Có đo, bị gate loại | — | **102** | 2,04 µs |
| Mất đo (chỉ predict) | 56 | 56 | 1,12 µs |
| Khởi tạo track / chưa có track | 152 | **2** | 0,04 µs |

Chu kỳ theo bước khi cập nhật: S1 = 24, S2 + S2A = 28, S3A = 3, S4 = 28 (chia; ex², ey² chạy song song), S5 = 12 (K và d² song song), S6 = 29 (K·e → x̂ song song với (KH)P⁻ → P), DONE = 7. Phép chia 28 chu kỳ vẫn là bước dài nhất. Thông lượng tối đa ≈ 380 nghìn mẫu/s, dư rất nhiều so với camera 30–60 khung/s.

## 6. Kiểm chứng đã thực hiện trên máy này

| Hạng mục | Lệnh | Kết quả |
|---|---|---|
| Lõi, 9 kịch bản (Icarus) | `make core` | **1716/1716 bit-exact** với `*_exp.hex`; lệch float64 lớn nhất 1,5e-4 (tương đối 3e-5) |
| Cờ `gated` từng mẫu | script đối chiếu `hw.txt` cột 6 với `kalman_hw_f32_info` (Claude tự chạy độc lập) | khớp 1732/1732 (gồm tc07 qua tb lõi); số gated tc05 = 2, tc09 = 4, tc11 = 18, khớp mô hình float64 |
| Toàn hệ thống qua UART (Icarus) | `make top` | 16 gói, 0 lỗi, vòng lớn nhất 2,599 ms |
| Khối FP32 | `make fp` | mul / add / sub / div: 40.144 / 200.144 / 200.144 / 40.144 vector, **0 sai** |
| Tự kiểm tra JTAG (Icarus + stub ISSP) | xem `docs/rtl_notes_v2.md` §5 | n_match 400/400, latency khớp 400/400, HEX `400P 131`; chế độ PC: 60 mẫu tc02, 0 sai |
| Vector cũ không đổi | `git diff b1b69c0 -- '*_meas.hex' '*_truth.csv'` | tc02–tc07 giống từng byte |
| Mô hình v1 | `PARAMS_V1` so với `kalman_f64` cũ | lệch ≤ 6e-13 |
| **Questa/ModelSim** | `vsim -c -do sim/run_core.do` | **chưa chạy được** (thiếu license, xem mục 9) |

## 7. Rủi ro timing và tài nguyên (chưa đo, máy này không có Quartus)

- **Tài nguyên** (ước tính):
  - Không thêm bộ FP32 nào (vẫn 2 `mat_mul`, 3 `mat_add`, 2 `fp32_div`), nên số phần tử nhân 9 bit **giữ 56**.
  - Thanh ghi giảm khoảng 100 FF: bỏ `det`, `Kz`, `KHx` (−288); thêm `e`, `ex²`, `ey²`, `d²`, cờ, `rej_cnt`, thanh ghi chọn (+180).
  - MUX đầu vào `mm1` tăng từ 3 lên 4 nguồn (thêm `esq`, `d2`); MUX `mm2` giảm từ 5 xuống 4 nguồn; add2/add3 không còn MUX.
  - Dự kiến LE ≈ v1 (33,6 k, 22 %), chênh trong khoảng ±3 %.
- **Timing**:
  - Đường găng v1 (slack +3,05 ns) là `state` → giải mã → MUX 512 bit → `fp32_add`/`fp32_mul`. v2 điều khiển MUX bằng thanh ghi 2 bit, nên đường này ngắn hơn hoặc bằng.
  - Logic mới (so sánh 31 bit `d2 > GATE`, `rej_cnt < MAX_REJ`) chỉ nối vào FSM và chân enable của thanh ghi, không đi vào datapath FP32.
  - **Rủi ro lớn nhất là `kf_jtag`**: v1 chỉ còn dư +1,25 ns (53,33 MHz). Thêm vào đó, các phép ghi `xh`/`P` giờ có thêm nguồn (xp, Pp khi bị gate) nên MUX trước thanh ghi trạng thái rộng hơn.
- **Nếu Fmax < 50 MHz**, xử lý theo thứ tự:
  1. Bật `OPTIMIZATION_TECHNIQUE SPEED` và `PHYSICAL_SYNTHESIS_REGISTER_RETIMING ON` trong `.qsf`.
  2. Thêm một tầng thanh ghi toán hạng ở đầu vào `mat_mul`/`mat_add` (mỗi bước tốn thêm 1 chu kỳ, tổng khoảng +6 chu kỳ). Cần sinh lại vector chu kỳ; bit-exact không đổi vì thứ tự phép tính giữ nguyên.
  3. Gửi lại tôi file `*.sta.rpt` để phân tích đường găng.

## 8. Hướng dẫn bạn hoàn thiện số liệu trên Windows (Quartus II 13.0sp1 + DE2i-150)

Clone hoặc chép repo sang Windows, ví dụ `F:\kalman_2d_fpga`. **Mọi lệnh dưới đây chạy từ gốc repo.**
Cần Python 3 với `pip install -r requirements.txt` (NumPy, Matplotlib, pyserial).

| Bước | Lệnh | Kết quả |
|---|---|---|
| Tạo project, gán chân, biên dịch | `build_v2.ps1` (8.1) | `.sof` + `results\v2\quartus_v2_summary.txt` |
| Nạp FPGA (SRAM, không ghi flash) | `quartus_pgm` (8.4) hoặc `run_tests.py` (8.3) | FPGA chạy thiết kế |
| Chạy trên kit qua JTAG | `python host\jtag\run_tests.py kf` | `results\v2\board_jtag\` |
| Chạy trên kit qua UART | `python host\uart\board_run.py COM5 all` | `tb\vectors\<tc>_board.txt` |
| So sánh và tính sai số | `python scripts\compare.py <tc> --board` | bit-exact, RMSE, sai số lớn nhất |
| Vẽ hình | `python scripts\plot_results.py all --board` | `results\v2\figures\<tc>_board.png` |

**8.1 Tạo project, gán chân và biên dịch, lấy Fmax/tài nguyên** (PowerShell):

```powershell
cd F:\kalman_2d_fpga
powershell -ExecutionPolicy Bypass -File .\fpga\de2i150\build_v2.ps1          # thiết kế chính (UART)
powershell -ExecutionPolicy Bypass -File .\fpga\de2i150\build_v2.ps1 -Jtag    # + project kf_jtag
# Quartus cài chỗ khác:  -QuartusBin "D:\altera\13.0sp1\quartus\bin64"
```

Script chạy `quartus_sh -t create_project.tcl` trong `fpga\de2i150\uart_top\` (và `jtag_selftest\` nếu có `-Jtag`).
Bước này tạo project, lấy danh sách file RTL từ `rtl\filelists\*.f` và gán chân. Sau đó script chạy
`quartus_sh --flow compile` và ghi `results\v2\quartus_v2_summary.txt`. File này gồm LE, thanh ghi, bit nhớ,
nhân 9 bit, Fmax Slow 85C và setup/hold slack, kèm cột v1.

Script chưa được chạy thử vì máy Linux không có PowerShell/Quartus. Các script `create_project.tcl` đã được chạy
thử trên Linux bằng tclsh với hàm Quartus giả lập. Danh sách file và chân sinh ra khớp với `.qsf` trong repo.
Nếu lỗi, làm tay:

```powershell
cd fpga\de2i150\uart_top
quartus_sh -t create_project.tcl
quartus_sh --flow compile kalman_de2i_150
```

Sau đó đọc `output_files\kalman_de2i_150.fit.summary` và `.sta.rpt`.

**Tiêu chí đạt**: setup slack CLOCK_50 ≥ 0 (Fmax > 50 MHz) ở cả hai project.

Gán chân của thiết kế UART nằm trong `fpga\de2i150\uart_top\create_project.tcl`:
- CLOCK_50 PIN_AJ16, KEY[0] PIN_AA26.
- UART_RX PIN_G16 (GPIO[0]), UART_TX PIN_F17 (GPIO[1]).
- LEDR[17:0].

Các project test dùng `fpga\de2i150\common\de2i150_pins.tcl`.

**8.2 Mô phỏng ModelSim trên Windows** (khi máy Linux chưa có license):

```powershell
python scripts\gen_fp_vectors.py   # chỉ cần cho run_fp.do (file 14 MB, không lưu trong git)
vsim -c -do sim/run_fp.do
vsim -c -do sim/run_core.do        # 9 kịch bản, ghi tb/vectors/<tc>_hw.txt
foreach ($t in 'tc02_cv','tc03_zigzag','tc04_occlusion','tc05_outlier','tc06_circle','tc08_turn_occl','tc09_circle_outlier','tc10_accel','tc11_long') { python scripts\compare.py $t }
vsim -c -do sim/run_top.do
```

Kỳ vọng: mọi dòng `bit-exact FP32: N/N`; `run_top`: 16 gói, 0 lỗi.

**8.3 Board qua JTAG** (chỉ cần USB-Blaster):

```powershell
python host\jtag\run_tests.py check
python host\jtag\run_tests.py build kf      # sinh ROM + tạo project + biên dịch kf_jtag.sof
python host\jtag\run_tests.py kf            # nạp, chạy 400 mẫu qua JTAG, tự kiểm tra, ghi results\v2\board_jtag\
python host\jtag\run_tests.py io            # (tùy chọn) test LED/HEX/SW/KEY/clock của kit
```

Kỳ vọng:
- **400/400 bit-exact**.
- Số chu kỳ đo trên chip:
  - **131** cho mẫu có đo,
  - **102** cho 2 mẫu bị gate của tc05 trong ROM,
  - **56** khi mất đo,
  - **2** cho mẫu đầu mỗi kịch bản.
- Nhấn KEY1 để tự kiểm tra:
  - HEX hiện **`400P 131`**, LEDG1 = ĐẠT.
  - LEDG3 nháy khi có mẫu bị gate, LEDG4 = đã có track.

**8.4 Board qua UART** (CP2102 ở GPIO[0]/GPIO[1], như v1):

```powershell
& 'C:\altera\13.0sp1\quartus\bin64\quartus_pgm.exe' -c 'USB-Blaster [USB-0]' -m JTAG -o "p;fpga\de2i150\uart_top\output_files\kalman_de2i_150.sof@1"
python host\uart\board_smoke_test.py COM5     # nhấn KEY0 trước
python host\uart\board_run.py COM5 all        # 9 kịch bản, mỗi kịch bản nhấn KEY0 khi được nhắc
python scripts\compare.py tc05_outlier --board
python scripts\plot_results.py all --board --compare
```

`board_run.py` ghi `tb\vectors\<tc>_board.txt` rồi tự gọi `compare.py`. `plot_results.py` ghi hình vào
`results\v2\figures\`. Có thể chạy trọn gói bằng `python host\uart\uart_test.py`. Lệnh này tự tìm cổng, nạp
`.sof`, chạy kiểm thử giao thức và quỹ đạo, rồi ghi `results\v2\board_uart\`.

Nếu đường UART không thông, dùng `python host\uart\run_diag.py`. Lệnh này cần build trước project
`fpga\de2i150\uart_diag\` bằng `quartus_sh -t create_project.tcl` rồi `quartus_sh --flow compile uart_diag`.

Kỳ vọng:
- `board_smoke_test`: mẫu đầu (320, 240) trả x̂ = (320, 0, 240, 0) vì v2 khởi tạo track, khớp từng bit.
- Gói NaN: LEDR[14] sáng, LEDR[11:0] = 56.
- LEDR[12] sáng sau một mẫu bị gate.

Gửi lại tôi các file sau để cập nhật báo cáo:
- `results\v2\quartus_v2_summary.txt` (hoặc `*.fit.summary`, `*.sta.rpt`),
- `results\v2\board_jtag\report_kf.txt`,
- các file `tb\vectors\<tc>_board.txt`.

## 9. Việc còn mở

1. **Questa/ModelSim**: chưa chạy lại cho v2 trên Linux (thiếu license). Có thể chạy ModelSim trên Windows theo mục 8.2.
2. Fmax, tài nguyên và chạy board: mục 8.

