# Kết quả test lõi Kalman 2D trên DE2i-150 qua USB-UART

- Ngày: 2026-11-19 15:35 | Cổng: COM4 (CP2102), 115200 baud 8N1 | Bitstream: `kalman_de2i_150.sof` (project KF)
- Dây: CP2102 TXD → JP3 chân 1 (GPIO[0], PIN_G16) · RXD ← JP3 chân 2 (GPIO[1], PIN_F17) · GND chung

## T1. Kiểm tra khói: liên kết, giao thức, xử lý lỗi

| Bước | 19 byte trả về (x̂ vx ŷ vy, hex) | Vòng | Kết quả |
|---|---|---|---|
| z = (320, 240) | 438020a4 42fefae7 434030f6 42bf3c2d | 3.52 ms | ĐẠT |
| gói sai checksum | FPGA bỏ qua (không trả lời) | — | ĐẠT |
| rác `00 13 AA` + gói (330, 250) | 43abff22 42d198f5 4381ec08 429f4f24 | 4.72 ms | ĐẠT |
| NaN (mất vật thể) | 43e0655f 42d198f5 43a9bfd1 429f4f24 | 3.53 ms | ĐẠT |
| z = (345, 262) sau NaN | 43beb99e 423fd952 4390bb18 421355b4 | 4.04 ms | ĐẠT |

Mọi kết quả so **từng bit** với mô hình FP32 (`kalman_hw_f32`) chạy đúng chuỗi gói hợp lệ: gói sai checksum và byte rác không làm thay đổi trạng thái lõi.

## T2. 5 kịch bản test (400 mẫu) — PC ⇄ FPGA qua UART

| Kịch bản | Mẫu | Bit-exact vs FP32 | Bit-exact vs ModelSim | Lệch tương đối max vs float64 | RMSE đo → lọc (px) | Vòng TB (ms) | KQ |
|---|---|---|---|---|---|---|---|
| tc02_cv | 60 | 60/60 | 60/60 | 3.4e-06 | 10.40 → 6.48 | 3.92 | ĐẠT |
| tc03_zigzag | 80 | 80/80 | 80/80 | 2.0e-05 | 11.35 → 8.81 | 3.92 | ĐẠT |
| tc04_occlusion | 80 | 80/80 | 80/80 | 2.1e-06 | 10.38 → 7.40 | 3.87 | ĐẠT |
| tc05_outlier | 60 | 60/60 | 60/60 | 3.3e-06 | 43.61 → 24.84 | 3.78 | ĐẠT |
| tc06_circle | 120 | 120/120 | 120/120 | 1.1e-05 | 9.45 → 5.86 | 4.00 | ĐẠT |

**Tổng: bit-exact 400/400 mẫu.**

## T3. Stress: 2000 mẫu ngẫu nhiên liên tục (≈5 % NaN), không reset giữa chừng

- Bit-exact vs mô hình FP32: **2000/2000** (trong đó 97 mẫu NaN), mất gói: 0 → ĐẠT
- Thời gian vòng (ms): min 2.87 | TB 3.85 | trung vị 3.92 | p99 4.84 | max 11.78

## T4. Streaming: PC gửi liên tục 1000 gói không chờ trả lời

- Mỗi gói vào 11 byte + 9 byte đệm = 20 byte (1,74 ms) > gói ra 19 byte (1,65 ms) → FPGA trả lời kịp mọi gói (đệm 0x00 bị bộ tách gói bỏ qua).
- Nhận 1000/1000 gói, bit-exact **1000/1000** → ĐẠT
- Thời gian 1.741 s → **574 mẫu/s** (giới hạn lý thuyết đường TX 115200 baud: 606 mẫu/s, đạt 94.7 %)

## T5. Phân tích độ trễ và tốc độ

| Thành phần | Giá trị | Nguồn |
|---|---|---|
| Lõi Kalman, có mẫu đo | 152 chu kỳ = **3.04 µs** @ 50 MHz | đo trên chip qua JTAG (400/400 khớp mô phỏng) |
| Lõi Kalman, mất mẫu đo | 56 chu kỳ = 1.12 µs | như trên |
| Thông lượng tối đa của lõi | 328947 mẫu/s | 50 MHz / 152 chu kỳ |
| Truyền trên dây UART (11 + 19 byte, 8N1) | 2.604 ms | lý thuyết 300 bit / 115200 |
| Vòng PC → FPGA → PC đo được (2400 mẫu) | min 2.87 | TB 3.86 | trung vị 3.93 | p99 4.90 | max 11.78 ms | T2 + T3 |
| Phần chênh do USB/driver CP2102 + hệ điều hành | ≈ 1.32 ms (trung vị) | đo − lý thuyết |
| Thông lượng ping-pong (chờ trả lời từng mẫu) | 259 mẫu/s | 1 / vòng TB |
| Thông lượng streaming | **574 mẫu/s** | T4 |

Tỉ lệ thời gian: lõi Kalman chiếm 0.08 % thời gian một vòng; phần còn lại là UART + USB. Với camera 30 fps (33,3 ms/khung), một vòng UART chiếm ≈ 12 % ngân sách thời gian.

## T6. Phân rã thời gian một vòng PC → FPGA → PC

Phần dây UART và FPGA tính chính xác theo RTL (clock 50 MHz = 20 ns/chu kỳ). Phần USB/hệ điều hành = thời gian đo − phần đó (gồm cả chiều đi và chiều về).

| # | Chặng | Thời gian | % của vòng (trung vị) | Cách xác định |
|---|---|---|---|---|
| 1 | PC: `ser.write()` → driver CP210x → USB OUT → CP2102 | — | — | nằm trong phần USB/OS (dòng 8) |
| 2 | CP2102 phát 11 byte lên dây (110 bit @ 115200) | 954.86 µs | 24.32 % | 110 / 115200 |
| 3 | uart_rx chốt byte cuối ở **giữa** stop bit (sớm hơn hết khung) | -4.67 µs | -0.12 % | 3 + 27·(8 + 128 + 16) = 4107 chu kỳ sau cạnh start |
| 4 | packet_parser kiểm checksum → `pkt_valid` | 0.02 µs | 0.00 % | 1 chu kỳ |
| 5 | **kalman_core** start → done (7 bước) | 3.04 µs | 0.08 % | 152 chu kỳ, đo trên chip qua JTAG |
| 6 | packet_builder chốt kết quả → bit start đầu tiên ra chân TX | 0.06 µs | 0.00 % | 3 chu kỳ |
| 7 | uart_tx phát 19 byte (190 bit, khe 3 chu kỳ giữa các byte) | 1650.28 µs | 42.03 % | 19·10·434 + 18·3 = 82514 chu kỳ |
| | **Tổng phần dây + FPGA (2 → 7)** | **2603.60 µs** | 66.3 % | cố định, không dao động |
| 8 | CP2102 → USB IN → driver → `ser.read()` trả về, cộng dòng 1 | trung vị **1323 µs** (min 268, p99 2296, max 9173) | 33.7 % | đo − (2…7) |
| | **Vòng đo được (2400 mẫu)** | min 2872 · trung vị **3926** · TB 3861 · p99 4900 · max 11777 µs | 100 % | `time.perf_counter()` |

Nhận xét:
- Dây UART (dòng 2 + 7) chiếm **66.4 %**, USB + Windows (dòng 1 + 8) chiếm **33.7 %**, lõi Kalman chỉ **0.08 %**.
- Phần dây + FPGA cố định 2.604 ms (khớp con số 2,6 ms của mô phỏng `tb_kalman_top`). Toàn bộ dao động của vòng đến từ USB: CP2102 là thiết bị USB full-speed, dữ liệu đi theo khung 1 ms, nên phần USB thay đổi từ 0.27 đến 2.30 ms (p99); các giá trị max lớn hơn là do Windows lập lịch tiến trình.
- Muốn giảm thời gian vòng: tăng baud (921600 baud → phần dây còn ≈ 0.33 ms) có tác dụng lớn nhất; tối ưu lõi Kalman gần như không đổi được gì.

Hình: `roundtrip_breakdown.png` (histogram thời gian vòng + thanh phân rã).

## Tổng kết

| Bài | Kết quả |
|---|---|
| T1 khói / giao thức / xử lý lỗi | ĐẠT |
| T2 5 kịch bản 400 mẫu | ĐẠT |
| T3 stress 2000 mẫu | ĐẠT |
| T4 streaming 1000 mẫu | ĐẠT |

**KẾT QUẢ CHUNG: ĐẠT** · 8 lần nạp lại để reset · tổng thời gian 106 s
