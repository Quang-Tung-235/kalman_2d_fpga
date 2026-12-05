# Đồ án: Bộ lọc Kalman 2D trên FPGA DE2i-150 — Tài liệu tổng quan

> **Tác giả:** Hà Quang Tùng · **Board:** Terasic DE2i-150 (Cyclone IV GX `EP4CGX150DF31C7`) · **Công cụ:** Quartus II 13.0sp1, ModelSim 20.1, Python 3
> **Tài liệu tham khảo chính:** Choi et al., *"FPGA Implementation of a Pipelined Kalman Filter for Object Tracking in Two Dimensions"*, IJASEIT 2024.

## Tóm tắt nhanh (đọc 1 phút)

| Câu hỏi | Trả lời ngắn |
|---|---|
| Đồ án làm gì? | Hiện thực **bộ lọc Kalman 2D số thực FP32** bằng phần cứng (Verilog) trên FPGA, để **theo dõi vị trí + vận tốc** của một vật thể từ các tọa độ đo bị nhiễu (vd từ camera). |
| Đầu vào / đầu ra? | Vào: tọa độ đo `(X, Y)` (hoặc `NaN` khi mất vật thể). Ra: `(x̂, vx, ŷ, vy)` — vị trí và vận tốc đã lọc. |
| Giao tiếp PC? | UART 115200 baud 8N1 qua mạch USB-UART CP2102 (gói 11 byte vào / 19 byte ra), và JTAG qua USB-Blaster để test. |
| Nhanh cỡ nào? | Lõi xử lý 1 mẫu trong **152 chu kỳ = 3,04 µs** @ 50 MHz (mất mẫu: 56 chu kỳ = 1,12 µs) — đo trực tiếp trên chip. |
| Đúng không? | **Khớp từng bit (bit-exact) 400/400 mẫu** với mô hình Python FP32 và ModelSim — cả qua JTAG lẫn UART; stress 2000/2000, streaming 1000/1000. |
| Lọc có tốt không? | Sai số vị trí (RMSE) giảm ở **mọi** kịch bản, vd chuyển động đều 10,40 → 6,48 px; đường tròn 9,45 → 5,86 px. |
| Tốn bao nhiêu tài nguyên? | 33.586 LE (22 %), 10.004 thanh ghi, 56 bộ nhân 9 bit (8 %); Fmax 59,0 MHz > 50 MHz yêu cầu (slack +3,052 ns). |
| Nút thắt hệ thống? | Không phải lõi Kalman (0,08 % thời gian), mà là **dây UART (~66 %) + USB/Windows (~34 %)** → vòng PC→FPGA→PC ~3,9 ms. |

## Mục lục

1. [Tổng quan đồ án](#1-tổng-quan-đồ-án)
2. [Cấu trúc thư mục](#2-cấu-trúc-thư-mục)
3. [Lý thuyết bộ lọc Kalman áp dụng](#3-lý-thuyết-bộ-lọc-kalman-áp-dụng-trong-đồ-án)
4. [Kiến trúc phần cứng & phương pháp kỹ thuật](#4-kiến-trúc-phần-cứng-và-phương-pháp-kỹ-thuật)
5. [Kết quả tổng hợp trên FPGA](#5-kết-quả-tổng-hợp-trên-fpga)
6. [Kiểm thử & Verification](#6-kiểm-thử--verification)
7. [Hướng dẫn chạy trên mạch DE2i-150](#7-hướng-dẫn-chạy-trên-mạch-de2i-150)
8. [Các phép đo đã thực hiện & kết quả](#8-các-phép-đo-đã-thực-hiện--kết-quả)
9. [Kết luận, hạn chế & hướng phát triển](#9-kết-luận-hạn-chế--hướng-phát-triển)
10. [Gợi ý trình bày với giáo viên hướng dẫn](#10-gợi-ý-trình-bày-với-giáo-viên-hướng-dẫn)
11. [Thuật ngữ](#11-thuật-ngữ)

---

## 1. Tổng quan đồ án

Đồ án triển khai bộ lọc Kalman hai chiều trên FPGA của board DE2i-150 để theo dõi vị trí vật thể từ các phép đo có nhiễu. Mỗi mẫu đầu vào gồm tọa độ đo \((z_x,z_y)\). Lõi trả về vị trí ước lượng và vận tốc theo từng trục \((\hat x,\hat v_x,\hat y,\hat v_y)\). Vận tốc được suy ra qua nhiều lần quan sát vị trí.

Ví dụ, nếu camera đang theo dõi một vật thể chuyển động đều, tọa độ đo có thể dao động quanh quỹ đạo thật. Bộ lọc dùng vận tốc đã ước lượng để dự đoán vị trí tiếp theo, rồi hiệu chỉnh dự đoán bằng tọa độ mới. Khi vật thể tạm thời bị che và PC báo mất mẫu, lõi vẫn ngoại suy vị trí theo mô hình chuyển động. Các kịch bản kiểm thử trong đồ án gồm chuyển động đều, đường gấp khúc, che khuất, điểm đo ngoại lai và chuyển động tròn. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/tb/vectors/`, `kalman_2d_fpga/rtl/core/kalman_core.v`.

```text
Thiết kế chính trên DE2i-150

PC ── USB-UART ──► uart_rx ──► packet_parser ──► kalman_core
PC ◄─ USB-UART ─── uart_tx ◄── packet_builder ◄──┘

Thiết kế kiểm thử lõi trên board

PC ◄── USB-Blaster / JTAG ──► kf_jtag_top ◄── ROM mẫu đo và kết quả kỳ vọng
                                  │
                                  └──► kalman_core ──► kết quả và số chu kỳ
```

Thiết kế chính trao đổi dữ liệu với PC qua UART. Bản kiểm thử JTAG tái sử dụng lõi Kalman để kiểm tra kết quả và đo số chu kỳ ngay trên board. Hai thiết kế chẩn đoán `io_test` và `uart_diag` lần lượt kiểm tra phần cứng I/O của board và đường dây USB-UART. Nguồn `kalman_2d_fpga/rtl/top/kalman_top.v`, `jtag_board_test/rtl/kf_jtag_top.v`, `jtag_board_test/rtl/board_io_test_top.v`, `uart_board_test/diag/uart_diag_top.v`.

## 2. Cấu trúc thư mục

```text
/home/tung/kalman_2d_fpga/
├── kalman_2d_fpga/
│   ├── rtl/{core,comm,top}/
│   ├── scripts/
│   ├── tb/vectors/
│   ├── sim/
│   ├── quartus/output_files/
│   ├── docs/
│   ├── results/
│   ├── Makefile
│   └── README.md
├── jtag_board_test/
│   ├── rtl/
│   ├── scripts/
│   ├── sim/
│   ├── tcl/
│   ├── quartus/
│   │   ├── io_test/output_files/
│   │   └── kf_jtag/output_files/
│   ├── results/
│   └── README.md
└── uart_board_test/
    ├── diag/output_files/
    ├── scripts/
    └── results/vectors/
```

### Thiết kế chính

| Đường dẫn | Nội dung | Công dụng |
|---|---|---|
| `kalman_2d_fpga/rtl/core/fp32_add.v` | Bộ cộng và trừ FP32 | Cộng tích trong cây cộng và cập nhật trạng thái, hiệp phương sai. |
| `kalman_2d_fpga/rtl/core/fp32_mul.v` | Bộ nhân FP32 | Tính các tích thành phần trong phép nhân ma trận. |
| `kalman_2d_fpga/rtl/core/fp32_div.v` | Bộ chia FP32 tuần tự | Tính các phần tử đường chéo của \(S^{-1}\). |
| `kalman_2d_fpga/rtl/core/mat_mul.v` | Bộ nhân ma trận dùng chung | Chọn toán hạng và tính từng phần tử hoặc cặp phần tử kết quả. |
| `kalman_2d_fpga/rtl/core/mat_add.v` | Bộ cộng và trừ theo phần tử | Xử lý đồng thời các phần tử của ma trận hoặc vectơ. |
| `kalman_2d_fpga/rtl/core/positional_transform.v` | Mạch chọn phần tử theo \(H\) | Tạo \(P^-H^\mathsf T\), \(HP^-H^\mathsf T\), \(KH\) và \(H\hat{\mathbf x}^-\) bằng nối dây. |
| `kalman_2d_fpga/rtl/core/kalman_core.v` | Lõi Kalman và máy trạng thái | Lưu trạng thái, lập lịch tính toán và báo hoàn tất mỗi lần lọc. |
| `kalman_2d_fpga/rtl/comm/uart_rx.v` | Bộ thu UART | Giải mã byte và báo lỗi khung. |
| `kalman_2d_fpga/rtl/comm/uart_tx.v` | Bộ phát UART | Chuyển byte thành khung nối tiếp. |
| `kalman_2d_fpga/rtl/comm/packet_parser.v` | Bộ phân tích gói nhận | Kiểm tra header, checksum và cờ có phép đo. |
| `kalman_2d_fpga/rtl/comm/packet_builder.v` | Bộ tạo gói trả lời | Chốt các giá trị ước lượng và gửi lần lượt từng byte. |
| `kalman_2d_fpga/rtl/top/kalman_top.v` | Module cấp cao nhất | Nối lõi với UART, reset và LED trên board. |
| `kalman_2d_fpga/scripts/kalman_ref.py` | Mô hình FP32 và float64 | Sinh kết quả tham chiếu theo thứ tự tính của RTL và đối chiếu với công thức Kalman chuẩn. |
| `kalman_2d_fpga/scripts/gen_vectors.py`, `kalman_2d_fpga/scripts/gen_fp_vectors.py` | Script sinh dữ liệu kiểm thử | Tạo vectơ cho bài kiểm thử Kalman và các phép toán FP32. |
| `kalman_2d_fpga/scripts/compare.py`, `kalman_2d_fpga/scripts/plot_results.py` | Script đối chiếu và vẽ đồ thị | So kết quả và trực quan hóa quỹ đạo. |
| `kalman_2d_fpga/scripts/board_smoke_test.py`, `kalman_2d_fpga/scripts/board_run.py` | Script phía PC | Thử trao đổi UART và chạy các kịch bản trên board. |
| `kalman_2d_fpga/tb/tb_fp32_units.v`, `kalman_2d_fpga/tb/tb_kalman_core.v`, `kalman_2d_fpga/tb/tb_kalman_top.v` | Testbench FP32, lõi và toàn hệ thống | Kiểm tra ở cấp phép toán, cấp thuật toán và cấp giao tiếp UART. |
| `kalman_2d_fpga/tb/vectors/`, `kalman_2d_fpga/results/` | Vectơ và kết quả | Lưu phép đo, kết quả kỳ vọng, đầu ra phần cứng, quỹ đạo gốc và hình kết quả. |
| `kalman_2d_fpga/sim/run_fp.do`, `kalman_2d_fpga/sim/run_core.do`, `kalman_2d_fpga/sim/run_top.do`, `kalman_2d_fpga/Makefile` | Cấu hình chạy mô phỏng | Chọn bài kiểm thử tương ứng trong ModelSim hoặc Icarus Verilog. |
| `kalman_2d_fpga/quartus/create_project.tcl`, `kalman_2d_fpga/quartus/kalman_de2i_150.qpf`, `kalman_2d_fpga/quartus/kalman_de2i_150.qsf`, `kalman_2d_fpga/quartus/kalman_de2i_150.sdc` | Script và cấu hình Quartus | Khai báo project, thiết bị đích, RTL, chân board và ràng buộc thời gian. |
| `kalman_2d_fpga/README.md`, `kalman_2d_fpga/docs/TECHNICAL_DOCUMENTATION.md` | Tài liệu dự án | Tra cứu cấu trúc, cách kiểm thử và mô tả kỹ thuật. |

### Kiểm thử qua JTAG

| Đường dẫn | Nội dung | Công dụng |
|---|---|---|
| `jtag_board_test/rtl/board_io_test_top.v` | Module cấp cao nhất của `io_test` | Kiểm tra công tắc, nút nhấn, LED, LED bảy đoạn và bộ đếm clock qua JTAG. |
| `jtag_board_test/rtl/kf_jtag_top.v` | Module cấp cao nhất của `kf_jtag` | Chạy lõi theo từng mẫu do PC gửi hoặc tự kiểm tra bằng ROM. |
| `jtag_board_test/rtl/hex7seg.v` | `hex7seg` và `bin2bcd16` | Giải mã LED bảy đoạn và đổi số đếm nhị phân sang BCD. |
| `jtag_board_test/quartus/create_projects.tcl`, `jtag_board_test/quartus/de2i150_pins.tcl`, `jtag_board_test/quartus/jtag_test.sdc` | Script tạo project, gán chân và ràng buộc thời gian | Chuẩn bị các thiết kế kiểm thử cho board. |
| `jtag_board_test/quartus/io_test/io_test.qpf`, `jtag_board_test/quartus/io_test/io_test.qsf`, `jtag_board_test/quartus/kf_jtag/kf_jtag.qpf`, `jtag_board_test/quartus/kf_jtag/kf_jtag.qsf` | Cấu hình hai project Quartus | Lưu revision và các thiết lập của từng thiết kế. |
| `jtag_board_test/quartus/kf_jtag/rom_meas.hex`, `jtag_board_test/quartus/kf_jtag/rom_exp.hex` | Dữ liệu khởi tạo ROM | Lưu đầu vào, thông tin điều khiển, số chu kỳ tham chiếu và kết quả FP32 kỳ vọng. |
| `jtag_board_test/scripts/common.py`, `jtag_board_test/scripts/gen_rom.py`, `jtag_board_test/scripts/run_tests.py` | Tiện ích Python, bộ sinh ROM và chương trình chạy kiểm thử | Chuẩn bị dữ liệu và điều phối các bài kiểm thử trên board. |
| `jtag_board_test/tcl/issp_lib.tcl`, `jtag_board_test/tcl/io_test.tcl`, `jtag_board_test/tcl/kf_host.tcl`, `jtag_board_test/tcl/kf_selftest.tcl` | Thư viện và bài kiểm thử Tcl | Điều khiển In-System Sources & Probes, kiểm tra I/O, gửi mẫu từ PC và đọc kết quả tự kiểm tra. |
| `jtag_board_test/sim/altsource_probe_stub.v`, `jtag_board_test/sim/tb_kf_jtag_top.v`, `jtag_board_test/sim/run_sim.do`, `jtag_board_test/quartus/kf_jtag/modelsim.ini` | Mã thay thế IP, testbench và cấu hình mô phỏng | Mô phỏng thiết kế bọc lõi JTAG. |
| `jtag_board_test/README.md`, `jtag_board_test/results/` | Hướng dẫn và kết quả đã lưu | Tra cứu quy trình kiểm tra board và các đầu ra theo kịch bản. |

### Kiểm thử đường UART

| Đường dẫn | Nội dung | Công dụng |
|---|---|---|
| `uart_board_test/diag/uart_diag_top.v` | RTL chẩn đoán GPIO và UART | Quan sát mức logic, phát hiện cạnh xuống và phát byte thử trên chân được chọn qua JTAG. |
| `uart_board_test/diag/create_diag.tcl`, `uart_board_test/diag/uart_diag.qpf`, `uart_board_test/diag/uart_diag.qsf` | Script và cấu hình project `uart_diag` | Chuẩn bị thiết kế chẩn đoán cho Quartus. |
| `uart_board_test/diag/diag.tcl`, `uart_board_test/diag/run_diag.py` | Script chẩn đoán phía PC | Điều phối phép thử và truy cập khối chẩn đoán qua JTAG. |
| `uart_board_test/scripts/uart_test.py` | Script kiểm thử UART | Thực hiện bài kiểm thử đường truyền với board. |
| `uart_board_test/results/report_uart.md`, `uart_board_test/results/`, `uart_board_test/results/vectors/` | Báo cáo, hình và dữ liệu thử | Lưu kết quả UART, dữ liệu quỹ đạo và hình phân tích thời gian khứ hồi. |

### Tệp do công cụ sinh

Trong các thư mục `output_files/`, `*.map.rpt` và `*.map.summary` ghi kết quả phân tích và tổng hợp logic. `*.fit.rpt` và `*.fit.summary` ghi kết quả bố trí, định tuyến và tài nguyên đã ánh xạ lên FPGA. `*.sta.rpt` và `*.sta.summary` ghi kết quả phân tích thời gian tĩnh (static timing analysis). `*.flow.rpt` tổng hợp luồng biên dịch, `*.asm.rpt` ghi kết quả tạo ảnh cấu hình, còn `*.pin` liệt kê chân sau ánh xạ. Tệp `.sof` là ảnh cấu hình dùng để nạp thiết kế vào FPGA. Các tệp `transcript` là nhật ký phiên mô phỏng. Nguồn đối chiếu `kalman_2d_fpga/quartus/output_files/`, `jtag_board_test/quartus/io_test/output_files/`, `jtag_board_test/quartus/kf_jtag/output_files/`, `uart_board_test/diag/output_files/`, `kalman_2d_fpga/README.md`, `jtag_board_test/README.md`.

## 3. Lý thuyết bộ lọc Kalman áp dụng trong đồ án

### Mô hình trạng thái

Lõi dùng mô hình vận tốc không đổi (constant velocity) giữa hai mẫu. Ma trận chuyển trạng thái \(F\) được gọi là `A` trong Python và `A_c` trong RTL. Vectơ đo chứa vị trí theo hai trục. Ma trận \(H\) chọn vị trí từ vectơ trạng thái.

\[
\mathbf x_k =
\begin{bmatrix}x_k\\v_{x,k}\\y_k\\v_{y,k}\end{bmatrix},
\qquad
\mathbf z_k =
\begin{bmatrix}z_{x,k}\\z_{y,k}\end{bmatrix},
\qquad
F =
\begin{bmatrix}
1&\Delta t&0&0\\
0&1&0&0\\
0&0&1&\Delta t\\
0&0&0&1
\end{bmatrix},
\qquad
H =
\begin{bmatrix}
1&0&0&0\\
0&0&1&0
\end{bmatrix}.
\]

| Đại lượng | Giá trị trong thiết kế | Ý nghĩa |
|---|---|---|
| \(\Delta t\) | \(1{,}0\) | Bước thời gian của mô hình giữa các mẫu, khai báo bằng `DT`. |
| \(Q\) | \(1{,}0 I_4\) | Hiệp phương sai nhiễu quá trình, biểu diễn độ bất định do chuyển động thực có thể lệch mô hình. |
| \(R\) | \(50{,}0 I_2\) | Hiệp phương sai nhiễu đo trên các tọa độ đầu vào. |
| \(P_0\) | \(100{,}0 I_4\) | Hiệp phương sai sai số ước lượng ban đầu. Trong quá trình chạy, \(P\) được cập nhật và giữ lại giữa các mẫu. |
| \(\hat{\mathbf x}_0\) | \([0,0,0,0]^\mathsf T\) | Ước lượng vị trí và vận tốc khi reset. |

Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/rtl/core/kalman_core.v`, `kalman_2d_fpga/rtl/core/positional_transform.v`.

### Dự đoán và cập nhật

**Dự đoán (predict).** Từ trạng thái và hiệp phương sai của mẫu trước, bộ lọc tính:

\[
\hat{\mathbf x}_k^- = F\hat{\mathbf x}_{k-1},
\qquad
P_k^- = FP_{k-1}F^\mathsf T + Q.
\]

Trên trục \(x\), phần vị trí tiến thêm \(\Delta t\,\hat v_x\), còn vận tốc dự đoán giữ nguyên. Trục \(y\) được xử lý tương tự. Phép nhân \(FPF^\mathsf T\) truyền độ bất định của mẫu trước qua mô hình chuyển động. \(Q\) bổ sung độ bất định của bước dự đoán.

**Cập nhật (update).** Khi có phép đo, bộ lọc tính hiệp phương sai phần dư (innovation covariance) \(S_k\), hệ số khuếch đại Kalman (Kalman gain) \(K_k\), trạng thái và hiệp phương sai mới:

\[
\begin{aligned}
\mathbf e_k &= \mathbf z_k-H\hat{\mathbf x}_k^-,\\
S_k &= HP_k^-H^\mathsf T+R,\\
K_k &= P_k^-H^\mathsf T S_k^{-1},\\
\hat{\mathbf x}_k &= \hat{\mathbf x}_k^- + K_k\mathbf e_k,\\
P_k &= P_k^--(K_kH)P_k^-.
\end{aligned}
\]

Phần dư \(\mathbf e_k\) là khoảng lệch giữa vị trí đo được và vị trí dự đoán. \(K_k\) quyết định mức hiệu chỉnh dựa trên độ bất định của dự đoán và phép đo. Dù đầu vào chỉ chứa vị trí, các phần tử hiệp phương sai giữa vị trí và vận tốc trên cùng một trục cho phép phần dư vị trí hiệu chỉnh cả vận tốc. Khi mẫu được đánh dấu là mất đo, lõi lưu trực tiếp \(\hat{\mathbf x}_k=\hat{\mathbf x}_k^-\) và \(P_k=P_k^-\). Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/rtl/core/kalman_core.v`.

### Đối chiếu Python và RTL

- `kalman_f64()` dùng NumPy để tính theo công thức Kalman, gồm nghịch đảo ma trận \(S_k\) và phép cập nhật bằng phần dư. `kalman_hw_f32()` mô phỏng thứ tự phép toán và cách nhóm tổng trong RTL. Cụ thể, tích vô hướng bốn phần tử được cộng theo cây \((p_0+p_1)+(p_2+p_3)\), còn hiệu chỉnh trạng thái được tính theo thứ tự \(\hat{\mathbf x}^-+[K\mathbf z-K(H\hat{\mathbf x}^-)]\). Hai cách viết tương đương về đại số, nhưng thứ tự phép toán có thể ảnh hưởng đến kết quả làm tròn FP32. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/rtl/core/mat_mul.v`, `kalman_2d_fpga/rtl/core/kalman_core.v`.
- Với \(F\) tách theo từng trục và \(P_0,Q,R\) đường chéo, mô hình giữ hai trục độc lập. Do đó \(S\) có dạng đường chéo. RTL tính \(\det S=S_{00}S_{11}\), rồi tính hai phần tử của \(S^{-1}\) bằng \(S_{11}/\det S\) và \(S_{00}/\det S\). Mô hình FP32 Python giữ đúng đường tính này. Nếu mở rộng mô hình để sai số giữa hai trục có tương quan, phép nghịch đảo trong RTL cần được sửa để xét các phần tử ngoài đường chéo. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/rtl/core/kalman_core.v`.
- Khi đi qua UART hoặc JTAG, giá trị `NaN` ở tọa độ \(X\) được chuyển thành `meas_valid = 0`. Cả hai hàm tham chiếu Python cũng kiểm tra `NaN` ở `zx`. Một dị thường hữu hạn vẫn đi qua nhánh cập nhật vì thiết kế hiện tại chưa có bước loại ngoại lai dựa trên phần dư. Nguồn `kalman_2d_fpga/rtl/comm/packet_parser.v`, `jtag_board_test/rtl/kf_jtag_top.v`, `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/rtl/core/kalman_core.v`.

## 4. Kiến trúc phần cứng và phương pháp kỹ thuật

### Các khối số học FP32

Các toán hạng dùng định dạng dấu phẩy động IEEE-754 độ chính xác đơn (single precision) với \(32\) bit gồm \(1\) bit dấu, \(8\) bit số mũ và \(23\) bit phân số. Với số chuẩn hóa, bit đầu ẩn cho phần định trị \(24\) bit. Cả ba khối làm tròn về giá trị gần nhất, trường hợp đúng giữa thì chọn kết quả chẵn (round-to-nearest-even). Số dưới chuẩn (subnormal) ở đầu vào được xem như số không. Khi số mũ kết quả sau làm tròn nằm dưới miền chuẩn hóa, RTL trả về số không có dấu (flush-to-zero). Kết quả tràn trên trả về vô cùng và các phép toán bất định trả về mã NaN `0x7FC00000`. Nguồn `kalman_2d_fpga/rtl/core/fp32_add.v`, `kalman_2d_fpga/rtl/core/fp32_mul.v`, `kalman_2d_fpga/rtl/core/fp32_div.v`.

| Module | Cách thực hiện | Độ trễ và trường hợp đặc biệt |
|---|---|---|
| `fp32_add` | Đổi dấu toán hạng thứ hai khi trừ, căn chỉnh số mũ, cộng hoặc trừ định trị, chuẩn hóa và làm tròn bằng các bit guard, round và sticky. | Pipeline \(3\) chu kỳ, nhận một cặp mới mỗi chu kỳ. Xử lý kết quả triệt tiêu, NaN và tổng của hai vô cùng trái dấu. Nguồn `kalman_2d_fpga/rtl/core/fp32_add.v`. |
| `fp32_mul` | Nhân định trị \(24\times24\) bit thành tích \(48\) bit, chuẩn hóa rồi làm tròn bằng bit guard, sticky và bit thấp nhất giữ lại. | Pipeline \(2\) chu kỳ, nhận một cặp mới mỗi chu kỳ. Xử lý số không, vô cùng, NaN và trường hợp số không nhân vô cùng. Nguồn `kalman_2d_fpga/rtl/core/fp32_mul.v`. |
| `fp32_div` | Chia khôi phục (restoring division), tạo một bit thương mỗi chu kỳ. Tính \(26\) bit thương gồm \(24\) bit định trị, guard và round, rồi lấy sticky từ số dư. | Lịch thông thường có \(28\) cạnh clock tính cả cạnh nhận `start`. Các trường hợp đặc biệt có thể phát `done` ngay tại cạnh nhận `start`, chẳng hạn \(0/0\) trả NaN và số hữu hạn khác không chia cho không trả vô cùng có dấu. Nguồn `kalman_2d_fpga/rtl/core/fp32_div.v`. |

### Các khối ma trận

| Module | Tổ chức và vai trò |
|---|---|
| `mat_mul` | Mỗi khối có \(4\) bộ nhân FP32 và cây cộng \(2\) tầng. Pipeline nhận một lượt mỗi chu kỳ, với độ trễ \(8\) chu kỳ. Chế độ `0` tính một tích vô hướng hàng–cột mỗi lượt. Chế độ `1` dùng cùng một hàng để tính hai cột đầu ra. Chế độ `2` dùng cùng một cột để tính hai hàng đầu ra. Các chế độ ngắn có thanh ghi trễ bổ sung để dữ liệu ra cùng nhịp với `out_valid` và `out_tag`. Nguồn `kalman_2d_fpga/rtl/core/mat_mul.v`. |
| `mat_add` | Mỗi làn xử lý một phần tử độc lập và trả kết quả sau \(3\) chu kỳ. Lõi dùng một khối \(16\) làn cho ma trận và hai khối \(4\) làn cho nhánh cập nhật vectơ trạng thái. Nguồn `kalman_2d_fpga/rtl/core/mat_add.v`, `kalman_2d_fpga/rtl/core/kalman_core.v`. |
| `positional_transform` | Dùng kết nối tổ hợp để chọn cột của \(P^-\) cho \(P^-H^\mathsf T\), chọn thêm hàng cho \(HP^-H^\mathsf T\), đặt các cột của \(K\) vào vị trí tương ứng trong \(KH\), và lấy hai tọa độ dự đoán cho \(H\hat{\mathbf x}^-\). Cách triển khai tận dụng trực tiếp cấu trúc của \(H\). Nguồn `kalman_2d_fpga/rtl/core/positional_transform.v`. |

### Máy trạng thái và lịch tính của `kalman_core`

Lõi nhận `start` lúc rảnh và chốt mẫu đo cùng `meas_valid`. Máy trạng thái hữu hạn (FSM) chọn toán hạng cho hai khối `mat_mul` dùng chung. Mỗi lượt nhân mang một thẻ (tag) để ghi kết quả về đúng thanh ghi. Các bộ đếm `infl1` và `infl2` theo dõi số lượt còn trong pipeline. Khi cả trạng thái và hiệp phương sai đã được cập nhật, lõi phát `done` và chốt `cycles`. Nguồn `kalman_2d_fpga/rtl/core/kalman_core.v`.

| Bước | Trạng thái RTL | Lịch thực hiện |
|---|---|---|
| 1 | `ST_S1` | `mm1` tính \(\hat{\mathbf x}^-=F\hat{\mathbf x}\) trong \(4\) lượt, đồng thời `mm2` tính \(FP\) trong \(16\) lượt. |
| 2 | `ST_S2`, `ST_S2A` | `mm2` tính \((FP)F^\mathsf T\) trong \(16\) lượt. `add1` cộng \(Q\). Nếu mất mẫu đo, FSM lưu dự đoán và chuyển đến `ST_DONE`. |
| 3 | `ST_S3A`, `ST_S3D` | `add1` tính \(S=HP^-H^\mathsf T+R\). `mm2` nhận một lượt tính \(\det S\). |
| 4 | `ST_S4` | Hai bộ chia chạy song song để tính các phần tử đường chéo của \(S^{-1}\). |
| 5 | `ST_S5` | `mm2` tính \(K=P^-H^\mathsf T S^{-1}\) trong \(4\) lượt, mỗi lượt tính một hàng của \(K\). |
| 6 | `ST_S6` | `mm1` tính \(K\mathbf z\) trong \(2\) lượt. |
| 7 | `ST_S7` | `mm1` tính \(K(H\hat{\mathbf x}^-)\) trong \(2\) lượt, song song với \(16\) lượt tính \((KH)P^-\) của `mm2`. `add2` và `add3` hoàn thành trạng thái. `add1` hoàn thành hiệp phương sai. |

Nguồn lịch thực hiện `kalman_2d_fpga/rtl/core/kalman_core.v`, `kalman_2d_fpga/rtl/core/mat_mul.v`.

Với đường tính thông thường khi có phép đo, một lần lọc mất **152 chu kỳ**. Nhánh chỉ dự đoán khi mất mẫu mất **56 chu kỳ**. Ở clock **50 MHz** với chu kỳ **20 ns**, các giá trị tương ứng là **3,04 µs** và **1,12 µs**, tính từ số chu kỳ nhân với chu kỳ clock. Đây là độ trễ của lõi theo quy ước đếm từ cạnh nhận `start` đến cạnh phát `done`. Nguồn `kalman_2d_fpga/README.md`, `kalman_2d_fpga/rtl/core/kalman_core.v`, `kalman_2d_fpga/quartus/kalman_de2i_150.sdc`, `jtag_board_test/rtl/kf_jtag_top.v`.

### `kalman_top` và giao tiếp UART

`kalman_top` nối chuỗi nhận, lõi và chuỗi phát trên `CLOCK_50`. Nút `KEY[0]` kích hoạt reset. LED báo hoạt động, gói hợp lệ, lỗi checksum, lỗi khung, trạng thái mất mẫu đo và số chu kỳ lần lọc gần nhất. Thiết lập Quartus gán đầu thu vào `GPIO[0]` (`PIN_G16`) và đầu phát vào `GPIO[1]` (`PIN_F17`), với chuẩn I/O `3.3-V LVTTL`. Nguồn `kalman_2d_fpga/rtl/top/kalman_top.v`, `kalman_2d_fpga/quartus/create_project.tcl`.

| Module | Cách thực hiện |
|---|---|
| `uart_rx` | Đồng bộ đầu vào qua \(2\) flip-flop. Bộ thu dùng nhịp lấy mẫu danh định \(16\) lần mỗi bit, với bộ chia \(27\) chu kỳ clock mỗi tick theo cấu hình mặc định. FSM xác nhận start ở giữa bit, sau đó đọc giữa các bit dữ liệu và kiểm tra stop. |
| `uart_tx` | Phát theo khung **8N1**, gồm \(1\) bit start, \(8\) bit dữ liệu theo thứ tự bit thấp trước và \(1\) bit stop. Với cấu hình **115.200 baud** ở **50 MHz**, mỗi bit được giữ \(434\) chu kỳ clock theo phép chia nguyên trong RTL. |
| `packet_parser` | Tìm header, ghép tọa độ theo byte thấp trước, kiểm tra XOR và phát `pkt_valid`. Nếu checksum sai, module phát `pkt_err` và bỏ gói. Nếu \(X\) là NaN, gói hợp lệ kích hoạt nhánh chỉ dự đoán. |
| `packet_builder` | Chốt kết quả khi lõi phát `done` trong lúc bộ đóng gói rảnh. Module tạo checksum và chờ `uart_tx` phát xong byte hiện tại rồi mới chuyển sang byte kế tiếp. |

Nguồn `kalman_2d_fpga/rtl/comm/uart_rx.v`, `kalman_2d_fpga/rtl/comm/uart_tx.v`, `kalman_2d_fpga/rtl/comm/packet_parser.v`, `kalman_2d_fpga/rtl/comm/packet_builder.v`, `kalman_2d_fpga/rtl/top/kalman_top.v`.

| Hướng | Header hex | Payload FP32 little-endian | Checksum | Tổng độ dài |
|---|---|---|---|---|
| PC → FPGA | `AA 55` | \(X,Y\) | XOR \(8\) byte payload | \(11\) byte |
| FPGA → PC | `55 AA` | \(\hat x,\hat v_x,\hat y,\hat v_y\) | XOR \(16\) byte payload | \(19\) byte |

Nguồn `kalman_2d_fpga/rtl/comm/packet_parser.v`, `kalman_2d_fpga/rtl/comm/packet_builder.v`.

Giao tiếp phù hợp với quy trình PC gửi một mẫu rồi chờ phản hồi. `kalman_top` chỉ cấp `start` khi lõi rảnh, và `packet_builder` chỉ nhận `done` khi đang ở trạng thái chờ. Vì vậy, khi PC gửi liên tiếp mà chưa nhận phản hồi, một mẫu có thể bị bỏ lúc lõi bận hoặc một kết quả có thể bị bỏ lúc gói trước vẫn đang phát. Checksum XOR làm mạch kiểm tra đơn giản, nhưng có thể bỏ sót lỗi khi các thay đổi bit triệt tiêu nhau trong phép XOR. Nguồn `kalman_2d_fpga/rtl/top/kalman_top.v`, `kalman_2d_fpga/rtl/comm/packet_builder.v`, `kalman_2d_fpga/rtl/comm/packet_parser.v`.

### Kiểm thử trên board qua JTAG

`kf_jtag_top` dùng In-System Sources & Probes để PC trao đổi dữ liệu với lõi qua USB-Blaster. Trong chế độ do PC điều khiển, PC ghi mẫu và đảo bit yêu cầu chạy qua `KFIN`, đọc trạng thái và số chu kỳ qua probe của `KFIN`, rồi lấy kết quả qua `KFOU`. `KFCT` nhận lệnh reset mềm hoặc lệnh tự kiểm tra và trả về thống kê. Nguồn `jtag_board_test/rtl/kf_jtag_top.v`, `jtag_board_test/README.md`.

Ở chế độ tự kiểm tra, lệnh JTAG hoặc `KEY[1]` kích FSM đọc `rom_meas.hex` và `rom_exp.hex`. FSM reset lõi tại đầu mỗi kịch bản theo cờ trong ROM, chạy từng mẫu, so kết quả theo từng bit và đối chiếu số chu kỳ với giá trị lưu trong ROM. LED và màn hình bảy đoạn hiển thị trạng thái đạt hoặc lỗi, số mẫu khớp và độ trễ gần nhất. Bộ đếm phần cứng đo độ trễ bên trong FPGA theo tín hiệu `start` và `done`, nên thời gian truyền qua cáp JTAG không đi vào phép đo này. Nguồn `jtag_board_test/rtl/kf_jtag_top.v`, `jtag_board_test/rtl/hex7seg.v`, `jtag_board_test/README.md`.

Hai thiết kế chẩn đoán hỗ trợ khoanh vùng lỗi trước khi kiểm thử lõi. `board_io_test_top` đưa công tắc, nút nhấn và bộ đếm clock mã Gray ra probe JTAG, đồng thời cho PC điều khiển LED và màn hình bảy đoạn. `uart_diag_top` quan sát cạnh xuống trên GPIO và có thể phát liên tục byte `0x55` ở **115.200 baud, 8N1** trên chân được chọn. Nguồn `jtag_board_test/rtl/board_io_test_top.v`, `uart_board_test/diag/uart_diag_top.v`.

### Đánh đổi kỹ thuật

FP32 cho phép dùng trực tiếp biểu diễn số của mô hình tham chiếu và giao thức PC, giảm công việc chọn hệ số tỉ lệ so với số dấu phẩy tĩnh. Đổi lại, căn chỉnh, chuẩn hóa và làm tròn cần thêm logic. Việc dùng chung các khối nhân ma trận giúp hạn chế số bộ nhân phải triển khai, nhưng kéo dài một lần lọc qua nhiều lượt phát lệnh và chờ kết quả. Bộ chia tuần tự có phần cứng lặp gọn, nhưng tỷ lệ thuận với số bit thương cần sinh về thời gian thực hiện. Phép nối dây với \(H\) và nghịch đảo \(S\) đường chéo tận dụng mô hình hiện tại, đồng thời giới hạn khả năng thay đổi mô hình đo hoặc ghép tương quan giữa hai trục. Nguồn `kalman_2d_fpga/rtl/core/fp32_add.v`, `kalman_2d_fpga/rtl/core/fp32_div.v`, `kalman_2d_fpga/rtl/core/mat_mul.v`, `kalman_2d_fpga/rtl/core/positional_transform.v`, `kalman_2d_fpga/rtl/core/kalman_core.v`.

## 5. Kết quả tổng hợp trên FPGA

### Tài nguyên sau bố trí và định tuyến

Các báo cáo Fitter đều ghi trạng thái `Successful` cho thiết bị Cyclone IV GX `EP4CGX150DF31C7`. Tỷ lệ sử dụng trong bảng được giữ theo cách làm tròn của báo cáo.

| Project | Logic elements (LE) | Thanh ghi | Bit bộ nhớ | Phần tử nhân nhúng 9 bit | Nguồn |
|---|---:|---:|---:|---:|---|
| `kalman_de2i_150` | 33.586 / 149.760 (22%) | 10.004 (7%) | 462 / 6.635.520 (< 1%) | 56 / 720 (8%) | `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.fit.summary` |
| `kf_jtag` | 34.341 / 149.760 (23%) | 10.138 (7%) | 107.982 / 6.635.520 (2%) | 56 / 720 (8%) | `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.fit.summary` |
| `io_test` | 600 / 149.760 (< 1%) | 385 (< 1%) | 0 / 6.635.520 (0%) | 0 / 720 (0%) | `jtag_board_test/quartus/io_test/output_files/io_test.fit.summary` |
| `uart_diag` | 548 / 149.760 (< 1%) | 423 (< 1%) | 0 / 6.635.520 (0%) | 0 / 720 (0%) | `uart_board_test/diag/output_files/uart_diag.fit.summary` |

- **LE** là đơn vị tài nguyên logic của FPGA. **Thanh ghi** đếm các phần tử lưu trạng thái, gồm thanh ghi pipeline và FSM. Một LE có thể chứa cả logic tổ hợp và thanh ghi, vì vậy hai cột này không cộng trực tiếp.
- **Bit bộ nhớ** là dung lượng được ánh xạ vào tài nguyên bộ nhớ nhúng. `kf_jtag` dùng bộ nhớ nhiều hơn thiết kế chính vì có thêm ROM mẫu đo và ROM kết quả kỳ vọng cho tự kiểm tra. Nguồn `jtag_board_test/rtl/kf_jtag_top.v`, `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.fit.summary`, `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.fit.summary`.
- **Phần tử nhân nhúng 9 bit** là đơn vị mà Fitter dùng để báo tài nguyên nhân phần cứng. Một phép nhân định trị FP32 có thể cần nhiều phần tử nhúng. Hai thiết kế tích hợp cùng lõi dùng cùng số phần tử nhân nhúng. Nguồn `kalman_2d_fpga/rtl/core/fp32_mul.v`, `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.fit.summary`, `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.fit.summary`.

### Fmax và độ dư thời gian

**Fmax** là tần số tối đa TimeQuest báo cho miền clock và mô hình phân tích tương ứng. **Slack** là độ dư so với yêu cầu thời gian. Setup kiểm tra dữ liệu đến đủ sớm trước cạnh lấy mẫu, còn hold kiểm tra dữ liệu được giữ đủ lâu sau cạnh đó. Slack dương nghĩa là phép kiểm đạt trong điều kiện phân tích. TNS (Total Negative Slack) tổng hợp các độ dư âm của những đường vi phạm.

Mỗi ô Fmax ghi hai giá trị: mô hình **Slow 1200mV 85C** (nóng, xấu nhất) / **Slow 1200mV 0C**. `altera_reserved_tck` là clock của cổng JTAG, chỉ có ở các project dùng ISSP; project chính không dùng nên ghi "—".

| Project | Fmax `CLOCK_50` (MHz) | Fmax `altera_reserved_tck` (MHz) | Setup slack nhỏ nhất `CLOCK_50` (ns) | Hold slack nhỏ nhất `CLOCK_50` (ns) |
|---|---:|---:|---:|---:|
| `kalman_de2i_150` | **59,0** / 64,28 | — | +3,052 | +0,097 |
| `kf_jtag` | **53,33** / 58,1 | 83,81 / 90,83 | +1,248 | +0,144 |
| `io_test` | 185,25 / 198,65 | 95,2 / 104,47 | +14,602 | +0,175 |
| `uart_diag` | 302,94 / 337,61 (bị giới hạn 250,0 do tốc độ đảo I/O) | 75,82 / 81,25 | +16,699 | +0,175 |

**Đọc bảng thế nào:** board chạy clock 50 MHz (chu kỳ 20 ns). Thiết kế chính đạt Fmax 59,0 MHz ở điều kiện xấu nhất, tức là còn dư 3,052 ns mỗi chu kỳ (20 − 1000/59,0 ≈ 3,05 ns). Bản `kf_jtag` có thêm ROM và logic tự kiểm tra nên Fmax thấp hơn (53,33 MHz) nhưng vẫn trên 50 MHz. Đường găng (critical path, slack +3,052 ns) đi từ thanh ghi trạng thái FSM `kalman_core|state.ST_S3A` qua bộ chọn toán hạng vào bộ cộng `mat_add:u_add1|fp32_add`; đường kế tiếp đi vào bộ nhân `fp32_mul` của `mat_mul`. Muốn tăng Fmax thì nên thêm thanh ghi ở đầu vào toán hạng (sau mux chọn) hoặc chia thêm tầng pipeline cho bộ cộng/nhân. Nguồn `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.sta.rpt`.

Nguồn cho từng project:

- `kalman_de2i_150` — `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.sta.rpt`, `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.sta.summary`.
- `kf_jtag` — `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.sta.rpt`, `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.sta.summary`.
- `io_test` — `jtag_board_test/quartus/io_test/output_files/io_test.sta.rpt`, `jtag_board_test/quartus/io_test/output_files/io_test.sta.summary`.
- `uart_diag` — `uart_board_test/diag/output_files/uart_diag.sta.rpt`, `uart_board_test/diag/output_files/uart_diag.sta.summary`.

Các giá trị slack là mức nhỏ nhất qua các mô hình timing trong từng `*.sta.summary`. Mọi mục TNS đều là **0,000 ns**, tức là không có đường nào vi phạm. Cả bốn project có setup và hold slack dương trên `CLOCK_50` → **đạt timing**.
## 6. Kiểm thử & Verification

### Từ quỹ đạo thật đến kết quả mô phỏng

1. **Lập mô hình tham chiếu bằng Python.** `kalman_hw_f32()` thực hiện các phép tính theo đúng thứ tự của RTL và làm tròn theo FP32. Kết quả dùng để kiểm tra từng bit của trạng thái `x̂, vx, ŷ, vy`. `kalman_f64()` dùng công thức Kalman chuẩn với độ chính xác kép để đánh giá sai lệch số học. Hai mô hình nhận cùng chuỗi mẫu đo. Khi tọa độ `X` là `NaN`, chúng chỉ dự đoán trạng thái. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`.
2. **Sinh dữ liệu kiểm thử.** `gen_vectors.py` tạo quỹ đạo thật `*_truth.csv`, cộng nhiễu để tạo mẫu đo `*_meas.hex`, rồi dùng mô hình FP32 tạo kết quả mong đợi `*_exp.hex`. `gen_fp_vectors.py` tạo riêng `fp_vectors.hex` để kiểm tra số học, gồm cả các ca gần triệt tiêu, số mũ chênh lệch lớn và giá trị đặc biệt. Nguồn `kalman_2d_fpga/scripts/gen_vectors.py`, `kalman_2d_fpga/scripts/gen_fp_vectors.py`.
3. **Chạy RTL trong trình mô phỏng.** Các tệp `.do` biên dịch RTL và chọn testbench tương ứng trong ModelSim. `Makefile` cung cấp các mục tương đương cho Icarus Verilog. Testbench lõi ghi `*_hw.txt` với mỗi dòng gồm bốn từ FP32 dạng hex và số chu kỳ từ `start` đến `done`. Nguồn `kalman_2d_fpga/sim/run_fp.do`, `kalman_2d_fpga/sim/run_core.do`, `kalman_2d_fpga/sim/run_top.do`, `kalman_2d_fpga/Makefile`, `kalman_2d_fpga/tb/tb_kalman_core.v`.
4. **Đối chiếu kết quả.** `compare.py` so kết quả RTL với FP32 theo từng bit, tính sai lệch cực đại so với Python float64 và tính RMSE vị trí so với quỹ đạo thật. Hai phép đối chiếu trả lời hai câu hỏi khác nhau. Khớp bit xác nhận RTL làm đúng phép tính đã thiết kế. RMSE cho biết phép tính đó bám quỹ đạo thật tốt đến đâu. Nguồn `kalman_2d_fpga/scripts/compare.py`.

### Vai trò của từng testbench và tiêu chí đạt

| Testbench | Kiểm tra gì | Tiêu chí đọc kết quả |
|---|---|---|
| `kalman_2d_fpga/tb/tb_fp32_units.v` | Kiểm tra riêng phép nhân, cộng, trừ và chia với kết quả NumPy float32. Bộ sinh quy số dưới chuẩn về số không có dấu theo cơ chế *flush-to-zero*. | Bộ đếm lỗi của từng phép bằng `0`. Hai kết quả cùng là `NaN` được tính là khớp dù mẫu bit của `NaN` có thể khác. |
| `kalman_2d_fpga/tb/tb_kalman_core.v` | Đưa mẫu trực tiếp vào lõi, phát `start`, chờ `done`, ghi trạng thái và số chu kỳ. | Đọc đủ số mẫu khai báo trong `kalman_2d_fpga/sim/run_core.do`, không có `TIMEOUT`, rồi chạy `compare.py`. Script yêu cầu mọi dòng đã đọc khớp FP32 và sai lệch tương đối cực đại theo công thức của script nhỏ hơn `10⁻⁴`. Cần kiểm tra số dòng riêng vì script dùng số dòng đầu ra làm mẫu số. RMSE là chỉ số đánh giá chất lượng lọc. Nguồn `kalman_2d_fpga/scripts/compare.py`. |
| `kalman_2d_fpga/tb/tb_kalman_top.v` | Giả lập PC gửi và nhận từng bit UART, chèn byte rác và gói sai checksum, đồng thời kiểm tra mẫu `NaN`. | Tổng kết phải đủ `16` gói hợp lệ và `0` lỗi. Gói sai checksum phải bị bỏ qua. Các gói hợp lệ phải đúng header, checksum và bốn từ FP32. Kiểm tra thêm log `stop bit sai` vì thông báo này không tăng bộ đếm lỗi. Trạng thái LED được in để quan sát. Nguồn `kalman_2d_fpga/sim/run_top.do`. |

### Các kịch bản TC02–TC07

Số mẫu và chi tiết chuyển động lấy từ `kalman_2d_fpga/scripts/gen_vectors.py`, `kalman_2d_fpga/sim/run_core.do` và `kalman_2d_fpga/sim/run_top.do`.

| Test case | Số mẫu | Kịch bản chuyển động | Mục đích kiểm tra |
|---|---:|---|---|
| `tc02_cv` | 60 | Chuyển động thẳng đều, `vx = 10` và `vy = 5` px/khung. | Khả năng hội tụ, ước lượng vận tốc và giảm nhiễu khi chuyển động phù hợp với mô hình. |
| `tc03_zigzag` | 80 | Quỹ đạo gấp khúc, đổi hướng vuông góc sau mỗi đoạn `20` khung. | Khả năng bám lại sau khi hướng vận tốc đổi đột ngột. |
| `tc04_occlusion` | 80 | Chuyển động thẳng đều, mất `15` mẫu liên tiếp từ chỉ số `40` đến `54`. | Nhánh chỉ dự đoán trong đoạn che khuất và khả năng cập nhật lại khi phép đo xuất hiện. |
| `tc05_outlier` | 60 | Chuyển động thẳng đều, tại mẫu `25` và `40` cộng `150` px vào `X` và trừ `150` px khỏi `Y`. | Mức giảm ảnh hưởng của phép đo ngoại lai và khả năng hồi phục sau cú nhiễu. |
| `tc06_circle` | 120 | Đường tròn tâm `(320, 240)` px, bán kính `150` px. | Khả năng bám quỹ đạo cong khi hướng vận tốc thay đổi liên tục. |
| `tc07_uart` | 16 | Đoạn chuyển động thẳng đều, mất mẫu từ chỉ số `6` đến `8`. | Kiểm tra cả đường UART, gồm đồng bộ lại sau byte rác, bỏ gói sai checksum và trả trạng thái dự đoán cho mẫu `NaN`. Các lỗi giao thức được chèn trong `kalman_2d_fpga/tb/tb_kalman_top.v`. |

### Cách tự chạy lại

Từ thư mục thiết kế chính `kalman_2d_fpga/`, sinh vector trước, chạy mô phỏng rồi đối chiếu từng kịch bản lõi. Nguồn `kalman_2d_fpga/README.md`, `kalman_2d_fpga/sim/run_core.do`, `kalman_2d_fpga/scripts/compare.py`.

```bash
cd scripts && python gen_vectors.py && python gen_fp_vectors.py && cd ..
vsim -c -do sim/run_fp.do
vsim -c -do sim/run_core.do
python scripts/compare.py tc02_cv
python scripts/compare.py tc03_zigzag
python scripts/compare.py tc04_occlusion
python scripts/compare.py tc05_outlier
python scripts/compare.py tc06_circle
vsim -c -do sim/run_top.do
```

Trên Linux hoặc WSL với Icarus Verilog, mục `core` đã gọi `compare.py` cho từng kịch bản. Khi đọc kết quả, kiểm tra từng dòng tổng kết để xác nhận đủ mẫu và đạt tiêu chí. Nguồn `kalman_2d_fpga/Makefile`.

```bash
make vectors
make fp
make core
make top
```

## 7. Hướng dẫn chạy trên mạch DE2i-150

### Tạo project Quartus, biên dịch và nạp FPGA

1. Từ thư mục thiết kế chính `kalman_2d_fpga/`, chạy Tcl tạo project rồi biên dịch. Tệp nạp là `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.sof`. Nguồn `kalman_2d_fpga/README.md`, `uart_board_test/scripts/uart_test.py`.

   ```bash
   cd quartus
   quartus_sh -t create_project.tcl
   quartus_sh --flow compile kalman_de2i_150
   ```

2. Cấp nguồn cho board và nối PC với cổng USB-Blaster. Trong **Quartus Programmer**, chọn phần cứng USB-Blaster, chế độ JTAG, thêm tệp `.sof` ứng với bài thử, đánh dấu **Program/Configure** và bấm **Start**. Có thể dùng lệnh tương đương dưới đây từ thư mục `quartus/` của thiết kế chính. Nguồn `kalman_2d_fpga/README.md`, `jtag_board_test/scripts/run_tests.py`.

   ```bash
   quartus_pgm -m jtag -o "p;output_files/kalman_de2i_150.sof"
   ```

3. Với bộ thử JTAG, từ `jtag_board_test/` kiểm tra USB-Blaster và chip `EP4CGX150`, sau đó dùng `build all` để sinh ROM, gọi `quartus/create_projects.tcl` và biên dịch. ROM tự kiểm tra lấy dữ liệu từ các tệp `*_meas.hex`, `*_exp.hex` và `*_hw.txt` đã tạo ở mục 6. Các tệp nạp là `jtag_board_test/quartus/io_test/output_files/io_test.sof` và `jtag_board_test/quartus/kf_jtag/output_files/kf_jtag.sof`. Nguồn `jtag_board_test/scripts/run_tests.py`, `jtag_board_test/scripts/gen_rom.py`, `jtag_board_test/quartus/create_projects.tcl`.

   ```powershell
   python scripts/run_tests.py check
   python scripts/run_tests.py build all
   ```

### Chạy qua UART bằng CP2102

Nối CP2102 mức logic **3,3 V** với đầu JP3. Dây TXD của CP2102 đi vào RX của FPGA, dây RXD nhận từ TX của FPGA và hai bên dùng chung GND. Cấu hình cổng nối tiếp là **115200 baud, 8N1**. Phiên đo trong báo cáo dùng `COM4`. Nguồn `kalman_2d_fpga/README.md`, `uart_board_test/results/report_uart.md`.

| Dây CP2102 | Chân trên DE2i-150 | Tín hiệu FPGA |
|---|---|---|
| TXD | JP3 chân `1`, `GPIO[0]` | `UART_RX`, `PIN_G16` |
| RXD | JP3 chân `2`, `GPIO[1]` | `UART_TX`, `PIN_F17` |
| GND | GND chung | Mốc điện áp chung |

PC gửi `AA 55 | X | Y | CS` dài `11` byte. FPGA trả `55 AA | x̂ | vx | ŷ | vy | CS` dài `19` byte. Các giá trị FP32 truyền theo thứ tự byte thấp trước (little-endian), còn `CS` là XOR của các byte dữ liệu. PC gửi `X = Y = NaN` để yêu cầu chỉ dự đoán. Nguồn `kalman_2d_fpga/README.md`.

Từ `kalman_2d_fpga/`, nhấn `KEY0` trước bài kiểm tra nhanh. Khi chạy `board_run.py`, nhấn `KEY0` rồi Enter theo lời nhắc ở đầu từng kịch bản. Script dừng kịch bản nếu mất đồng bộ, ghi `tb/vectors/<tc>_board.txt` và so kết quả với Python. Dùng tên cổng thực tế của máy thay cho `COM4` nếu cần. Nguồn `kalman_2d_fpga/scripts/board_smoke_test.py`, `kalman_2d_fpga/scripts/board_run.py`, `uart_board_test/results/report_uart.md`.

```powershell
python scripts/board_smoke_test.py COM4
python scripts/board_run.py COM4 all
python scripts/compare.py tc02_cv --board
```

Từ `uart_board_test/`, chạy bộ kiểm thử tự động để kiểm tra giao thức, các quỹ đạo, chuỗi ngẫu nhiên và truyền liên tục. Có thể bỏ đối số cổng để script tự tìm CP210x. Giữ cả USB-Blaster và CP2102 kết nối vì script nạp lại `.sof` qua JTAG để đưa lõi về trạng thái ban đầu giữa các lượt. Script dùng `QUARTUS_BIN` nếu cần chỉ định thư mục Quartus. Nguồn `uart_board_test/scripts/uart_test.py`.

```powershell
python scripts/uart_test.py COM4
```

### Chạy qua JTAG và In-System Sources & Probes

USB-Blaster vừa nạp FPGA vừa trao đổi dữ liệu với các khối **In-System Sources & Probes (ISSP)**. PC ghi giá trị vào *source* và đọc trạng thái từ *probe*. Bản `io_test.sof` dùng instance `IOT0`. Bản `kf_jtag.sof` dùng `KFIN` để gửi mẫu và đọc trạng thái, `KFCT` để điều khiển và đọc thống kê, `KFOU` để đọc kết quả. Nguồn `jtag_board_test/tcl/issp_lib.tcl`, `jtag_board_test/tcl/io_test.tcl`, `jtag_board_test/tcl/kf_host.tcl`, `jtag_board_test/tcl/kf_selftest.tcl`.

Từ `jtag_board_test/`, `io` nạp bản kiểm tra board, còn `kf` nạp bản Kalman rồi chạy cả chế độ PC gửi từng mẫu và tự kiểm tra bằng ROM. `all` chạy kiểm tra kết nối, `io` và `kf`. Dùng `--no-program` với bài tương ứng khi đã nạp đúng `.sof`. Trong bước kiểm tra I/O, quan sát mẫu đèn và gạt mỗi switch qua cả hai mức, rồi nhấn từng nút theo lời nhắc. Nguồn `jtag_board_test/README.md`, `jtag_board_test/scripts/run_tests.py`, `jtag_board_test/tcl/io_test.tcl`.

```powershell
python scripts/run_tests.py io
python scripts/run_tests.py kf
python scripts/run_tests.py all
```

Có thể chạy Tcl trực tiếp sau khi nạp đúng `.sof`. `kf_host.tcl` nhận tệp công việc có các dòng `rst zx zy`, trong đó `rst` yêu cầu reset trước mẫu và `zx`, `zy` là hex FP32. `run_tests.py kf` tạo sẵn `results/kf_job.txt`. Nguồn `jtag_board_test/scripts/run_tests.py`, `jtag_board_test/tcl/kf_host.tcl`, `jtag_board_test/tcl/kf_selftest.tcl`, `jtag_board_test/tcl/io_test.tcl`.

```powershell
quartus_stp -t tcl/io_test.tcl 40 0 results/io_test.txt
quartus_stp -t tcl/kf_host.tcl results/kf_job.txt results/kf_host_out.txt
quartus_stp -t tcl/kf_selftest.tcl results/kf_selftest.txt
```

### Gán chân, hiển thị và mạch chẩn đoán

`CLOCK_50` ở `PIN_AJ16`, `KEY[0]` ở `PIN_AA26`, `UART_RX` ở `PIN_G16` (GPIO[0]), `UART_TX` ở `PIN_F17` (GPIO[1]). Clock và GPIO dùng chuẩn `3.3-V LVTTL`; `KEY`, `SW`, `LEDR`, `LEDG`, `HEX` dùng `2.5 V`. Nguồn `kalman_2d_fpga/quartus/create_project.tcl`, `jtag_board_test/quartus/de2i150_pins.tcl`.

| Bản nạp | Nút, switch, LED và hiển thị |
|---|---|
| `kalman_de2i_150.sof` | `KEY0` reset lõi (x̂ = 0, P = 100·I). `LEDR[17]` nhấp nháy ~1,5 Hz = mạch đang chạy; `LEDR[16]` đảo mỗi gói đúng; `LEDR[15]` có gói sai checksum; `LEDR[14]` gói gần nhất là mất mẫu đo; `LEDR[13]` lỗi khung UART; `LEDR[11:0]` số chu kỳ lần lọc gần nhất (nhị phân, vd 152 = `000010011000`). Nguồn `kalman_2d_fpga/rtl/top/kalman_top.v`. |
| `io_test.sof` | Ở chế độ tự chạy, LED đỏ phản ánh switch, `LEDG[3:0]` phản ánh nút đang nhấn, `HEX7–6` đếm giây, `HEX5–4` đếm lần nhấn và `HEX3–0` hiện `SW[15:0]` ở dạng hex. Qua JTAG, PC có thể điều khiển mẫu LED và từng chữ số để kiểm tra trực quan. Nguồn `jtag_board_test/README.md`, `jtag_board_test/tcl/io_test.tcl`. |
| `kf_jtag.sof` | `KEY0` reset, `KEY1` kích tự kiểm tra. `LEDG0` báo đang chạy, `LEDG1` báo đạt và `LEDG2` báo lỗi. Ví dụ `400P 152` trên HEX nghĩa là `400` mẫu khớp, trạng thái đạt và lần lọc cuối dùng `152` chu kỳ. `SW0` chọn xem tổng số clock ở dạng hex, `SW1` chọn xem số lần lọc đã chạy. Nguồn `jtag_board_test/README.md`, `jtag_board_test/results/kf_selftest.txt`. |

- **`board_io_test_top`** là mạch kiểm tra các phần cơ bản của board. Nó giúp xác nhận clock, switch, nút nhấn, LED và LED bảy đoạn trước khi chạy lõi Kalman. Để ước lượng tần số clock, PC đọc bộ đếm Gray qua ISSP và đối chiếu độ tăng bộ đếm với thời gian trên PC. Nguồn `jtag_board_test/quartus/create_projects.tcl`, `jtag_board_test/tcl/io_test.tcl`.
- **`uart_diag`** là bản nạp chẩn đoán dây CP2102–JP3. Script quan sát các chân dao động khi đường truyền rảnh, gửi `4000` byte `0x00` để tìm chân nhận TXD, rồi cho FPGA phát mẫu `0x55` trên các chân ứng viên để tìm dây RXD. Từ `uart_board_test/`, chạy `python diag/run_diag.py COM4` khi đã có `diag/output_files/uart_diag.sof` và cả hai cáp USB đang kết nối. Nạp lại bản Kalman để tiếp tục kiểm thử hệ thống. Nguồn `uart_board_test/diag/run_diag.py`, `uart_board_test/scripts/uart_test.py`.

## 8. Các phép đo đã thực hiện & kết quả

### Độ chính xác số học và chất lượng bám quỹ đạo

RMSE vị trí là căn bậc hai của trung bình bình phương khoảng cách Euclid từ điểm đo hoặc điểm ước lượng đến vị trí thật, tính bằng pixel. Script bỏ `10` mẫu đầu để tránh giai đoạn khởi tạo từ trạng thái bằng không. Ở đoạn mất đo, RMSE của phép đo thô chỉ dùng các mẫu có tọa độ, còn RMSE sau lọc vẫn tính cả vị trí dự đoán. Vì vậy, hai RMSE của `tc04_occlusion` dùng số mẫu khác nhau. Sai lệch tương đối cực đại so với float64 được tính trên cả vị trí và vận tốc, với mẫu số là `max(|giá trị tham chiếu|, 1)`. Nguồn `kalman_2d_fpga/scripts/compare.py`, `uart_board_test/scripts/uart_test.py`.

Toàn bộ số liệu trong bảng lấy từ `uart_board_test/results/report_uart.md`, bài T2. Kịch bản lấy từ `kalman_2d_fpga/scripts/gen_vectors.py`.

| Kịch bản | Khớp bit với Python FP32 | Khớp bit với ModelSim | Lệch tương đối cực đại so với Python float64 | RMSE so với quỹ đạo thật, đo → lọc (px) | Vòng UART TB (ms) | Diễn giải |
|---|---:|---:|---:|---:|---:|---|
| `tc02_cv` | 60/60 | 60/60 | 3,4 × 10⁻⁶ | 10,40 → 6,48 | 3,92 | Bộ lọc kết hợp phép đo nhiễu với dự đoán từ vận tốc đã ước lượng. Chuyển động thẳng đều phù hợp với giả thiết của mô hình nên RMSE giảm rõ. |
| `tc03_zigzag` | 80/80 | 80/80 | 2,0 × 10⁻⁵ | 11,35 → 8,81 | 3,92 | RMSE giảm, nhưng khi vào góc bộ lọc vẫn dự đoán theo hướng cũ cho đến khi các phép đo mới kéo ước lượng về hướng mới. |
| `tc04_occlusion` | 80/80 | 80/80 | 2,1 × 10⁻⁶ | 10,38 → 7,40 | 3,87 | Lõi tiếp tục xuất vị trí trong đoạn che khuất nhờ vận tốc đã ước lượng. Sai số vận tốc có thể tích lũy khi ngoại suy. Ca này thuận lợi vì quỹ đạo thật vẫn thẳng đều trong đoạn mất đo. |
| `tc05_outlier` | 60/60 | 60/60 | 3,3 × 10⁻⁶ | 43,61 → 24,84 | 3,78 | Bộ lọc làm dịu cú nhiễu, nhưng phép đo sai lớn vẫn kéo lệch trạng thái vì mô hình cập nhật trực tiếp từ mọi phép đo hữu hạn. RMSE sau lọc cao nhất trong bảng. |
| `tc06_circle` | 120/120 | 120/120 | 1,1 × 10⁻⁵ | 9,45 → 5,86 | 4,00 | Các cập nhật liên tiếp điều chỉnh hướng vận tốc, nhờ đó quỹ đạo ước lượng bám được đường cong và giảm nhiễu trong ca đã thử. |

- **Mô phỏng số học và lõi.** README ghi nhận `480.576` phép tính FP32 đạt phép so của testbench, trong đó hai kết quả `NaN` được xem là tương đương. Với lõi, `400/400` mẫu khớp FP32 và sai lệch tương đối so với float64 không vượt `2,1 × 10⁻⁵` theo README. Đây là bằng chứng về độ nhất quán của phép tính RTL trên tập vector. Nguồn `kalman_2d_fpga/README.md`, `kalman_2d_fpga/tb/tb_fp32_units.v`.
- **Kiểm tra UART trên board.** T1 đạt từng bước, gồm gửi mẫu hợp lệ, bỏ gói lỗi checksum, đồng bộ lại sau byte rác, dự đoán khi nhận `NaN` và cập nhật khi có phép đo trở lại. T2 khớp `400/400` mẫu với cả FP32 và ModelSim. T3 khớp `2000/2000`, gồm `97` mẫu `NaN`, mất `0` gói. Chuỗi T3 chạy liên tục giúp kiểm tra sai lệch tích lũy giữa trạng thái trên FPGA và Python. Nguồn `uart_board_test/results/report_uart.md`.
- **Đối chiếu dữ liệu thô (kiểm tra lại độc lập).** So sánh trực tiếp 4 cột hex (x̂, vx, ŷ, vy) của file kết quả board với file ModelSim cho cả 5 kịch bản: `jtag_board_test/results/<tc>_jtag.txt` và `uart_board_test/results/<tc>_board.txt` đều **trùng hoàn toàn** với `kalman_2d_fpga/tb/vectors/<tc>_hw.txt`. Cột thứ 5 khác nhau về ý nghĩa: file JTAG ghi **số chu kỳ đo trên chip** (152 hoặc 56), file UART ghi **thời gian vòng PC→FPGA→PC tính bằng µs** (vd 3450 = 3,45 ms).

### Kiểm tra board, độ trễ và thông lượng

| Phép đo | Kết quả | Ý nghĩa và đánh giá | Nguồn |
|---|---|---|---|
| Clock và I/O của board | `49,916 MHz`, lệch `0,17%`. Đủ `18/18` switch và `4/4` nút nhấn. Người thử xác nhận toàn bộ LED đỏ, LED xanh và `8` LED bảy đoạn hiển thị đúng. | Clock nằm trong ngưỡng sai lệch dưới `1%` của bài test. Phần hiển thị được xác nhận trực quan. | `jtag_board_test/results/io_test.txt`, `jtag_board_test/tcl/io_test.tcl` |
| JTAG, PC gửi từng mẫu | `400/400` khớp FP32, ModelSim và số chu kỳ. Với `385` mẫu có phép đo, lõi dùng `152` chu kỳ, tương đương `3,04 µs` ở `50 MHz`. Với `15` mẫu mất đo, lõi dùng `56` chu kỳ, tương đương `1,12 µs`. | RTL giữ đúng cả kết quả và lịch xử lý khi chạy trên chip. Nhánh mất đo kết thúc sớm vì bỏ qua bước hiệu chỉnh. | `jtag_board_test/results/report_kf.txt`, `kalman_2d_fpga/scripts/kalman_ref.py` |
| Vòng PC–FPGA–PC qua JTAG | Trung bình `6,0 ms/mẫu`. Toàn bộ lượt PC điều khiển mất `6,4 s`. | Thời gian từng vòng bao gồm ghi, thăm dò trạng thái và đọc kết quả qua USB-Blaster. Tổng thời gian của lượt chạy bao gồm thêm các thao tác ngoài vòng đo từng mẫu. | `jtag_board_test/results/report_kf.txt`, `jtag_board_test/tcl/kf_host.tcl`, `jtag_board_test/scripts/run_tests.py` |
| Tự kiểm tra bằng ROM trên FPGA | `400/400` khớp bit và `400/400` khớp số chu kỳ. Tổng `61.401` clock, tương đương `1.228,0 µs`, đạt `325.728 mẫu/s`. | Đây là thông lượng đo trên chip của bài tự kiểm tra, gồm điều phối và reset giữa kịch bản. Báo cáo UART cũng tính giới hạn theo thời gian xử lý một mẫu có đo là `328.947 mẫu/s`. | `jtag_board_test/results/report_kf.txt`, `jtag_board_test/results/kf_selftest.txt`, `jtag_board_test/scripts/gen_rom.py`, `uart_board_test/results/report_uart.md` |
| Vòng UART trong mô phỏng | Khoảng `2,6 ms`. | Phản ánh thời gian gửi và nhận khung UART cùng xử lý RTL khi PC được giả lập. Giá trị phù hợp với phần dây và FPGA được tính trong báo cáo board. | `kalman_2d_fpga/README.md`, `kalman_2d_fpga/tb/tb_kalman_top.v`, `uart_board_test/results/report_uart.md` |
| Vòng UART thực tế, gộp T2 và T3 | `2.400` mẫu. Min `2,87 ms`, TB `3,86 ms`, trung vị `3,93 ms`, p99 `4,90 ms`, max `11,78 ms`. Chờ từng phản hồi đạt `259 mẫu/s`. | Phần lớn vòng truyền ngắn và khá ổn định trong lượt đo này. Giá trị lớn nhất cho thấy độ trễ có đuôi dài, cần được tính đến nếu hệ thống đặt hạn chót cho từng mẫu. | `uart_board_test/results/report_uart.md` |
| UART truyền liên tục, T4 | Nhận đủ và khớp bit `1000/1000` gói trong `1,741 s`, đạt `574 mẫu/s`, bằng `94,7%` giới hạn TX lý thuyết `606 mẫu/s`. | Gửi liên tục giảm thời gian chờ so với gửi từng mẫu. Bài thử chèn `9` byte đệm sau mỗi gói vào để FPGA kịp phát gói ra. Kết quả áp dụng cho cách gửi có đệm này. | `uart_board_test/results/report_uart.md`, `uart_board_test/scripts/uart_test.py` |

Ở trung vị vòng UART, báo cáo tính từ RTL rằng phần dây và FPGA chiếm **`2.603,60 µs`**, tương đương **`66,3%`**. Riêng lõi dùng **`3,04 µs`**, tương đương **`0,08%`**. Phần chênh giữa thời gian đo trên PC và phần tính theo RTL có trung vị **`1.323 µs`**, tương đương **`33,7%`**, được quy về USB, driver và hệ điều hành ở cả hai chiều. Cách phân rã này cho biết nên đo và tối ưu ở đâu. Nó chỉ ước lượng tổng phần chênh, nên thời gian riêng của từng chặng USB và hệ điều hành **(chưa có dữ liệu)**. Nguồn `uart_board_test/results/report_uart.md`, `uart_board_test/scripts/uart_test.py`.

Tài nguyên và timing sau biên dịch xem [mục 5](#5-kết-quả-tổng-hợp-trên-fpga). Phép đo `CLOCK_50` = 49,916 MHz trong bài I/O xác nhận board thật sự cấp clock 50 MHz, nhỏ hơn Fmax 59,0 MHz của thiết kế chính → lõi chạy trên board với biên an toàn.

### Hình dùng trong báo cáo

Các hình quỹ đạo có ô trái biểu diễn quỹ đạo thật, điểm đo nhiễu và quỹ đạo sau lọc. Ô phải biểu diễn sai số vị trí theo từng mẫu, với vùng xám đánh dấu mất mẫu đo. Diễn giải dưới đây dựa trên tên tệp, kịch bản và mã vẽ. Nguồn `kalman_2d_fpga/scripts/plot_results.py`, `kalman_2d_fpga/scripts/gen_vectors.py`, `uart_board_test/scripts/uart_test.py`.

| Hình mô phỏng | Hình trên board qua UART | Chi tiết nên chỉ ra |
|---|---|---|
| `kalman_2d_fpga/results/tc02_cv_hw.png` | `uart_board_test/results/tc02_cv_board.png` | Quỹ đạo thẳng đều, độ phân tán của các điểm đo quanh đường thật và mức giảm sai số sau lọc. |
| `kalman_2d_fpga/results/tc03_zigzag_hw.png` | `uart_board_test/results/tc03_zigzag_board.png` | Các góc đổi hướng và đáp ứng của bộ lọc quanh từng góc. |
| `kalman_2d_fpga/results/tc04_occlusion_hw.png` | `uart_board_test/results/tc04_occlusion_board.png` | Vùng xám mất đo, đường dự đoán đi qua vùng đó và đáp ứng khi có phép đo trở lại. |
| `kalman_2d_fpga/results/tc05_outlier_hw.png` | `uart_board_test/results/tc05_outlier_board.png` | Các điểm ngoại lai, đỉnh sai số tương ứng và quá trình quay lại quỹ đạo sau cú nhiễu. |
| `kalman_2d_fpga/results/tc06_circle_hw.png` | `uart_board_test/results/tc06_circle_board.png` | Khả năng bám đường cong và biến thiên sai số quanh quỹ đạo. |

`uart_board_test/results/roundtrip_breakdown.png` có biểu đồ tần suất thời gian vòng ở bên trái và thanh phân rã vòng trung vị ở bên phải. Đường tham chiếu trên biểu đồ tần suất cho thấy độ chênh giữa thời gian dây cộng FPGA và thời gian vòng đo trên PC. Nguồn `uart_board_test/scripts/uart_test.py`, `uart_board_test/results/report_uart.md`.

## 9. Kết luận, hạn chế & hướng phát triển

### Kết luận

Lõi Kalman FP32 trên DE2i-150 tái lập kết quả của mô hình Python và ModelSim ở toàn bộ `400/400` mẫu chuẩn qua cả JTAG và UART. Phép đo JTAG xác nhận thời gian xử lý trên chip là `3,04 µs` khi có phép đo và `1,12 µs` khi chỉ dự đoán. RMSE vị trí giảm ở mọi kịch bản có báo cáo UART. Kết quả tốt nhất theo RMSE sau lọc là `5,86 px` ở quỹ đạo tròn, còn ca ngoại lai vẫn còn `24,84 px`. Nguồn `jtag_board_test/results/report_kf.txt`, `uart_board_test/results/report_uart.md`.

### Hạn chế và hướng phát triển

| Hạn chế có bằng chứng | Hướng phát triển |
|---|---|
| Mô hình vận tốc không đổi cần một số mẫu để thích nghi khi đổi hướng. Ca che khuất hiện tại dùng quỹ đạo thẳng đều. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/scripts/gen_vectors.py`. | Thử mất đo đúng lúc đổi hướng hoặc tăng tốc. Báo cáo thêm sai số cực đại trong đoạn che và mức hồi phục sau khi nhận lại phép đo. |
| Phép đo ngoại lai vẫn được đưa vào cập nhật và cho RMSE sau lọc cao nhất trong các ca đã thử. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `uart_board_test/results/report_uart.md`. | Thử ngưỡng loại hoặc giảm trọng số mẫu dựa trên phần dư giữa phép đo và dự đoán. Kiểm tra thêm quỹ đạo đổi hướng để đánh giá khả năng phân biệt ngoại lai với chuyển động thật. |
| Dây UART và phần USB/hệ điều hành chiếm phần lớn thời gian vòng. Kết quả streaming hiện dùng gói vào có đệm. Nguồn `uart_board_test/results/report_uart.md`. | Thử tăng baud và đo lại lỗi gói, p99 và thông lượng. Nếu cần giảm khoảng cách giữa các gói, đánh giá thêm cơ chế đệm và điều tiết luồng ở mức hệ thống. |
| Kết quả bám quỹ đạo dựa trên vector tổng hợp (nhiễu Gauss có σ = √50 khớp đúng R), chưa thử với dữ liệu camera thật. Nguồn `kalman_2d_fpga/scripts/gen_vectors.py`. | Bổ sung chuỗi đo từ camera có vị trí thật được gán nhãn; thử khi R thực tế khác R thiết kế. |
| Fmax 59,0 MHz chỉ dư ~18 % so với 50 MHz; thiết kế dùng 22 % LE. Nguồn mục 5. | Thêm tầng pipeline cho FP32 để tăng Fmax; hoặc dùng phần dư tài nguyên để chạy nhiều bộ lọc song song (theo dõi nhiều vật thể). |

## 10. Gợi ý trình bày với giáo viên hướng dẫn

### Các ý chính nên nói

1. **Giới thiệu đầu vào và đầu ra.** Mỗi mẫu đưa vào tọa độ đo `(X, Y)` và nhận lại vị trí cùng vận tốc trên hai trục. Minh họa bước dự đoán bằng cách lấy vị trí trước cộng phần dịch chuyển ước lượng. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`.
2. **Trình bày hai chuẩn Python.** FP32 tái hiện thứ tự phép tính của RTL để so từng bit. Float64 cho mốc đánh giá sai lệch số học. Quỹ đạo thật là mốc đánh giá chất lượng bám. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `kalman_2d_fpga/scripts/compare.py`.
3. **Cho xem chuỗi bằng chứng từ mô phỏng đến board.** Testbench kiểm tra khối FP32, lõi Kalman rồi cả giao tiếp UART. Trên mạch, JTAG và UART đều đạt `400/400` mẫu chuẩn khớp FP32 và ModelSim. Nguồn `kalman_2d_fpga/sim/run_fp.do`, `kalman_2d_fpga/sim/run_core.do`, `kalman_2d_fpga/sim/run_top.do`, `jtag_board_test/results/report_kf.txt`, `uart_board_test/results/report_uart.md`.
4. **Dùng hình che khuất để giải thích nhánh dự đoán.** Chỉ vào vùng xám và giải thích vì sao trạng thái vẫn được xuất khi không có phép đo. Khi phép đo trở lại, lõi tiếp tục hiệu chỉnh quỹ đạo. Nguồn `kalman_2d_fpga/scripts/plot_results.py`, `kalman_2d_fpga/scripts/kalman_ref.py`.
5. **Dùng ca ngoại lai để nói về giới hạn.** RMSE giảm từ `43,61` xuống `24,84 px`, nhưng cú đo sai vẫn làm lệch trạng thái. Đây là ca phù hợp để đề xuất kiểm tra phần dư trước khi cập nhật. Nguồn `uart_board_test/results/report_uart.md`, `kalman_2d_fpga/scripts/kalman_ref.py`.
6. **Phân biệt tốc độ lõi với tốc độ hệ thống.** Lõi mất `3,04 µs` cho mẫu có đo, vòng UART trung vị `3,93 ms` và streaming đạt `574 mẫu/s` trong bài thử có đệm. Dùng hình phân rã để chỉ ra thời gian tập trung ở dây và phần USB/hệ điều hành. Nguồn `uart_board_test/results/report_uart.md`.

### Câu hỏi có thể gặp và gợi ý trả lời

| Câu hỏi | Gợi ý trả lời |
|---|---|
| **Khớp từng bit rồi, vì sao vị trí vẫn có sai số?** | Khớp bit cho biết FPGA tính giống Python FP32 với cùng đầu vào. Vị trí ước lượng còn phụ thuộc vào nhiễu đo và mức phù hợp của mô hình chuyển động. RMSE so với quỹ đạo thật đo phần sai số đó. Nguồn `kalman_2d_fpga/scripts/compare.py`. |
| **Vì sao mất đo xử lý nhanh hơn?** | Lõi vẫn dự đoán trạng thái và cập nhật độ bất định của dự đoán. Vì không có phép đo để hiệu chỉnh, lịch xử lý kết thúc sau `56` chu kỳ. Khi có phép đo, lịch đầy đủ mất `152` chu kỳ. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`, `jtag_board_test/results/report_kf.txt`. |
| **Vì sao zigzag bám kém hơn thẳng đều?** | Tại góc, phép dự đoán vẫn dựa trên hướng vận tốc trước đó. Sau khi nhận các phép đo theo hướng mới, bộ lọc mới điều chỉnh cả vị trí và vận tốc. Nguồn `kalman_2d_fpga/scripts/gen_vectors.py`, `kalman_2d_fpga/scripts/kalman_ref.py`, `uart_board_test/results/report_uart.md`. |
| **JTAG và UART bổ sung cho nhau thế nào?** | JTAG cho phép gửi mẫu trực tiếp và đọc bộ đếm chu kỳ trên chip. UART kiểm tra thêm đóng gói, checksum, đồng bộ đường truyền và thời gian vòng nhìn từ ứng dụng PC. Nguồn `jtag_board_test/tcl/kf_host.tcl`, `uart_board_test/results/report_uart.md`. |
| **Có thể khẳng định theo dõi thời gian thực với camera chưa?** | Báo cáo ước tính một vòng UART trung vị chiếm khoảng `12%` ngân sách khung hình của camera `30 fps`. Kết quả hiện tại xác nhận phần xử lý và giao tiếp trên tập thử. Độ trễ toàn tuyến có camera, phát hiện vật thể và hiển thị **(chưa có dữ liệu)**. Nguồn `uart_board_test/results/report_uart.md`. |
| **Fmax là bao nhiêu và thiết kế còn dư bao nhiêu tài nguyên?** | Fmax 59,0 MHz (điều kiện xấu nhất 85 °C) > 50 MHz, setup slack +3,052 ns. Dùng 33.586/149.760 LE (22 %), 56/720 bộ nhân 9 bit (8 %) → còn dư nhiều để mở rộng. Nguồn `kalman_2d_fpga/quartus/output_files/kalman_de2i_150.fit.summary`, `.sta.rpt`. |
| **Vì sao dùng số thực FP32 mà không dùng fixed-point?** | P và K biến thiên rất rộng (P₀ = 100, K có thể rất nhỏ), fixed-point dễ tràn/mất độ chính xác. FP32 khớp trực tiếp với mô hình Python và gói tin PC, đổi lại tốn logic hơn. |
| **Vì sao nghịch đảo S chỉ cần 2 phép chia?** | Vì Q, R, P₀ là đường chéo và trục x, y độc lập → S là ma trận 2×2 đường chéo, S⁻¹ = diag(1/S₀₀, 1/S₁₁), tính qua det = S₀₀·S₁₁. Nguồn `kalman_2d_fpga/scripts/kalman_ref.py`. |
## 11. Thuật ngữ

| Thuật ngữ | Giải thích dễ hiểu |
|---|---|
| **Kalman filter** | Thuật toán "đoán rồi sửa": dùng mô hình chuyển động để đoán vị trí tiếp theo, rồi trộn với phép đo mới theo tỉ lệ tin cậy của mỗi bên. |
| **Predict / Update** | Bước dự đoán (không cần phép đo) / bước hiệu chỉnh bằng phép đo. |
| **Kalman gain K** | "Núm vặn" quyết định tin phép đo bao nhiêu: K lớn → tin phép đo; K nhỏ → tin dự đoán. |
| **Q, R, P** | Độ bất định của mô hình chuyển động / của cảm biến / của chính ước lượng hiện tại. |
| **FP32 (IEEE-754 single)** | Số thực 32 bit: 1 bit dấu, 8 bit mũ, 23 bit phân số — giống kiểu `float` trong C. |
| **Bit-exact** | Kết quả phần cứng giống mô hình phần mềm **đến từng bit**, không chỉ "gần bằng". |
| **RMSE** | Căn bậc hai trung bình bình phương sai số — "sai số trung bình" tính bằng pixel. |
| **Pipeline** | Dây chuyền: phép tính chia thành nhiều tầng, mỗi chu kỳ nạp được một phép mới. |
| **FSM** | Máy trạng thái hữu hạn — bộ điều khiển chạy lần lượt các bước tính. |
| **LE / DSP 9-bit** | Phần tử logic cơ bản của FPGA / bộ nhân phần cứng chuyên dụng. |
| **Fmax / Slack** | Tần số clock tối đa mạch chạy được / độ dư thời gian so với yêu cầu (dương = đạt). |
| **UART 8N1** | Truyền nối tiếp: 8 bit dữ liệu, không parity, 1 stop bit. |
| **JTAG / ISSP** | Cổng nạp & debug FPGA / khối *In-System Sources & Probes* cho PC đọc-ghi tín hiệu trong chip qua JTAG. |
| **NaN** | "Not a Number" — dùng làm tín hiệu "mất vật thể, không có phép đo". |

---
*Tài liệu được tổng hợp từ mã nguồn, script và các báo cáo kết quả trong project; mọi số liệu đều kèm đường dẫn file nguồn để tra cứu.*
