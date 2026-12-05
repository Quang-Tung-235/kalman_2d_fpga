# Chỉ số sai số Kalman 2D FP32 v2

Bảng được tạo bằng `scripts/report_v2.py` từ JSON của `scripts/compare.py`.
v1 dùng mô hình float64 với `PARAMS_V1`. v2 dùng `*_hw.txt` từ mô phỏng RTL.
`tc07_uart` dùng vector kỳ vọng FP32 `*_exp.hex` vì bộ test UART
không xuất `hw.txt` của lõi. Cột gated lấy từ RTL cho 9 ca core và từ
mô hình FP32 đã so khớp trạng thái với `exp.hex` cho `tc07_uart`.

Mỗi cặp số theo thứ tự **v1 / v2**. Sai số vị trí là khoảng cách
Euclid (px). Các cột «có đo» và «Tệ hơn đo» chỉ tính mẫu có hai tọa độ
đo hữu hạn. «Toàn bộ», max và p95 tính từ phép đo hợp lệ đầu tiên,
kể cả đoạn mất đo sau đó. «Bỏ 10» bỏ 10 mẫu đầu theo chỉ số thời gian
và áp dụng cùng quy tắc. RMSE vận tốc (px/khung) dùng sai phân lùi của
quỹ đạo thật trên các mẫu có track và có mẫu trước để tính sai phân.
`pre_track` đếm số mẫu trước phép đo hợp lệ đầu tiên.

| Kịch bản | Nguồn v2 | Mẫu | RMSE đo | RMSE lọc có đo | RMSE lọc toàn bộ | RMSE lọc bỏ 10 | Max | P95 v2 | Tệ hơn đo (%) | RMSE vận tốc | Gated v2 | Pre-track |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tc02_cv | RTL `hw.txt` | 60 | 10.19 | 6.61 / 6.50 | 6.61 / 6.50 | 6.48 / 6.29 | 17.26 / 16.66 | 13.91 | 13.33 / 16.67 | 2.03 / 1.64 | 0 | 0 |
| tc03_zigzag | RTL `hw.txt` | 80 | 10.96 | 10.16 / 8.78 | 10.16 / 8.78 | 8.81 / 9.15 | 24.30 / 19.09 | 16.65 | 38.75 / 35.00 | 7.08 / 3.63 | 0 | 0 |
| tc04_occlusion | RTL `hw.txt` | 80 | 10.37 | 6.30 / 6.52 | 7.17 / 7.03 | 7.40 / 6.91 | 15.43 / 17.65 | 11.49 | 18.46 / 20.00 | 1.66 / 2.51 | 0 | 0 |
| tc05_outlier | RTL `hw.txt` | 60 | 40.05 | 22.83 / 7.17 | 22.83 / 7.17 | 24.84 / 6.28 | 87.72 / 19.88 | 11.10 | 38.33 / 28.33 | 5.57 / 3.00 | 2 | 0 |
| tc06_circle | RTL `hw.txt` | 120 | 9.74 | 16.87 / 5.87 | 16.87 / 5.87 | 5.86 / 5.29 | 91.05 / 21.02 | 10.89 | 30.83 / 25.83 | 19.46 / 2.18 | 0 | 0 |
| tc07_uart | FP32 `exp.hex` | 16 | 10.48 | 6.75 / 8.92 | 7.04 / 11.05 | 7.17 / 7.40 | 9.93 / 20.01 | 18.01 | 30.77 / 30.77 | 2.71 / 4.33 | 0 | 0 |
| tc08_turn_occl | RTL `hw.txt` | 96 | 10.67 | 9.25 / 8.50 | 12.00 / 11.49 | 11.75 / 11.82 | 44.40 / 44.84 | 20.58 | 44.44 / 37.04 | 6.77 / 4.29 | 0 | 0 |
| tc09_circle_outlier | RTL `hw.txt` | 120 | 39.80 | 31.91 / 7.54 | 31.91 / 7.54 | 28.45 / 7.51 | 151.91 / 18.22 | 12.65 | 46.67 / 25.83 | 20.80 / 2.07 | 4 | 0 |
| tc10_accel | RTL `hw.txt` | 100 | 10.62 | 11.81 / 7.23 | 11.81 / 7.23 | 7.00 / 7.24 | 58.45 / 15.64 | 12.11 | 28.00 / 24.00 | 11.23 / 2.41 | 0 | 0 |
| tc11_long | RTL `hw.txt` | 1000 | 24.35 | 15.14 / 6.59 | 15.54 / 6.78 | 14.98 / 6.78 | 107.73 / 18.63 | 11.78 | 30.04 / 24.84 | 6.39 / 2.43 | 18 | 0 |
