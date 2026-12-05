# Lõi Kalman Filter 2D trên FPGA — Tài liệu kỹ thuật

> **Phạm vi:** review và mô tả đúng những gì đã được hiện thực trong project `kalman_2d_fpga` (RTL Verilog-2001, testbench, mô hình tham chiếu Python, kết quả Quartus và kết quả đo trên board DE2i-150).
> Tài liệu **không** sửa mã nguồn. Mọi con số đều có nguồn (file mã, log mô phỏng, báo cáo Quartus hoặc log đo trên board); thông tin chưa có được ghi rõ là *“Chưa đo / Không có”*.
>
> Quy ước trong tài liệu:
> - 🟩 **[Hiện thực]** — mô tả đúng cái code đang làm.
> - 🟦 **[Lý thuyết]** — kiến thức nền để hiểu.
> - 🟨 **[Đề xuất]** — cải tiến, chưa có trong code.
>
> Ngày review: 23/11/2026. RTL được review: bản ngày 26/10/2026 (bitstream `kalman_de2i_150.sof` ngày 28/10/2026).

---

## Mục lục

1. [Tổng quan dự án](#1-tổng-quan-dự-án)
2. [Mục tiêu và thông số kỹ thuật](#2-mục-tiêu-và-thông-số-kỹ-thuật)
3. [Kiến trúc hệ thống](#3-kiến-trúc-hệ-thống)
4. [Cơ sở toán học Kalman Filter 2D](#4-cơ-sở-toán-học-kalman-filter-2d)
5. [Mô hình không gian trạng thái](#5-mô-hình-không-gian-trạng-thái)
6. [Phương trình Prediction và Update](#6-phương-trình-prediction-và-update)
7. [Ánh xạ phép toán sang RTL](#7-ánh-xạ-phép-toán-sang-rtl)
8. [Kiến trúc RTL và mô tả module](#8-kiến-trúc-rtl-và-mô-tả-module)
9. [Datapath và Control path](#9-datapath-và-control-path)
10. [Thiết kế số học Floating-Point](#10-thiết-kế-số-học-floating-point)
11. [Kiến trúc giao tiếp UART](#11-kiến-trúc-giao-tiếp-uart)
12. [Luồng dữ liệu và trình tự xử lý](#12-luồng-dữ-liệu-và-trình-tự-xử-lý)
13. [Phương pháp kiểm chứng](#13-phương-pháp-kiểm-chứng)
14. [Kết quả mô phỏng và hiện thực FPGA](#14-kết-quả-mô-phỏng-và-hiện-thực-fpga)
15. [Đánh giá hiệu năng](#15-đánh-giá-hiệu-năng)
16. [Kết quả code review](#16-kết-quả-code-review)
17. [Hạn chế hiện tại](#17-hạn-chế-hiện-tại)
18. [Đề xuất cải tiến](#18-đề-xuất-cải-tiến)
19. [Lộ trình phát triển](#19-lộ-trình-phát-triển)
20. [Kết luận](#20-kết-luận)
- [Phụ lục A — Thông tin chưa có](#phụ-lục-a--thông-tin-chưa-có)
- [Phụ lục B — Nguồn bằng chứng](#phụ-lục-b--nguồn-bằng-chứng)

---

## 1. Tổng quan dự án

🟩 Dự án hiện thực **bộ lọc Kalman 2D theo mô hình vận tốc không đổi (Constant Velocity, CV)** trên FPGA **Cyclone IV GX EP4CGX150DF31C7** (kit Terasic **DE2i-150**), dùng để làm mượt và dự đoán vị trí vật thể (ví dụ tâm khung bao của vật thể phát hiện từ camera) theo pixel.

Đặc điểm chính:

| Đặc điểm | Giá trị (hiện thực) |
|---|---|
| Biểu diễn số | **IEEE-754 single precision (FP32)**, làm tròn round-to-nearest-even, subnormal flush-to-zero |
| Trạng thái | 4 chiều: $[x,\ v_x,\ y,\ v_y]^T$ |
| Đo lường | 2 chiều: $[z_x,\ z_y]^T$ (vị trí) |
| Lịch tính toán | 7 bước theo bài báo *Choi et al., “FPGA Implementation of a Pipelined Kalman Filter for Object Tracking in Two Dimensions”, IJASEIT 2024* |
| Khối tính toán dùng chung | 2 bộ nhân ma trận (mỗi bộ 4 × `fp32_mul` + cây cộng 3 × `fp32_add`), 3 bộ cộng ma trận (16 + 4 + 4 làn), 2 bộ chia `fp32_div` |
| Độ trễ lõi | **152 chu kỳ = 3,04 µs @ 50 MHz** (có đo); **56 chu kỳ** (mất mẫu đo, chỉ dự đoán) |
| Giao tiếp PC | UART 115200 baud 8N1, gói 11 byte vào / 19 byte ra, checksum XOR |
| Clock | 1 miền clock duy nhất `CLOCK_50` = 50 MHz |
| Ngôn ngữ | Verilog-2001 (không dùng SystemVerilog), không dùng IP megafunction cho phần tính toán (trừ bộ nhân DSP do Quartus tự suy ra từ toán tử `*`) |

Thư mục mã nguồn (phần lõi được review):

```
kalman_2d_fpga/
├── rtl/fp32/        fp32_mul.v  fp32_add.v  fp32_div.v
├── rtl/kalman/      mat_mul.v  mat_add.v  positional_transform.v  kalman_core.v
├── rtl/uart/        uart_rx.v  uart_tx.v  packet_parser.v  packet_builder.v
├── fpga/de2i150/uart_top/   rtl/kalman_top.v  kalman_de2i_150.qsf / .sdc / create_project.tcl
├── tb/              unit/tb_fp32_units.v  core/tb_kalman_core.v  system/tb_kalman_top.v   (+ tb/vectors/)
├── model/           kalman_ref.py (mô hình tham chiếu)
├── scripts/         gen_vectors.py  gen_fp_vectors.py  compare.py
└── results/v1/quartus/uart_top/   tóm tắt báo cáo Quartus v1 (*.summary)
```

---

## 2. Mục tiêu và thông số kỹ thuật

### 2.1 Mục tiêu kỹ thuật (suy ra từ code + README)

1. Hiện thực đầy đủ chu trình Kalman (prediction + update) bằng phần cứng số thực FP32.
2. Kết quả phần cứng **khớp từng bit** với một mô hình phần mềm FP32 làm đúng thứ tự phép tính (`kalman_hw_f32`).
3. Sai lệch so với Kalman “toán học” float64 đủ nhỏ (ngưỡng chấp nhận trong `compare.py`: lệch tương đối < $10^{-4}$).
4. Xử lý được trường hợp **mất mẫu đo** (vật thể bị che): chỉ chạy bước dự đoán.
5. Trao đổi dữ liệu với laptop qua UART, có kiểm tra lỗi gói.

### 2.2 Thông số cố định trong RTL

Định nghĩa tại [kalman_core.v:19-24](../rtl/kalman/kalman_core.v#L19-L24) (tham số Verilog, cố định lúc tổng hợp):

| Tham số | Hex FP32 | Giá trị | Ý nghĩa |
|---|---|---|---|
| `DT` | `3F800000` | 1,0 | Bước thời gian $\Delta t$ (đơn vị: 1 khung hình) |
| `Q_DIAG` | `3F800000` | 1,0 | $Q = 1{,}0\cdot I_4$ |
| `R_DIAG` | `42480000` | 50,0 | $R = 50\cdot I_2$ (px²) |
| `P0_DIAG` | `42C80000` | 100,0 | $P_0 = 100\cdot I_4$ |
| $\hat{x}_0$ | — | 0 | Reset về 0 ([kalman_core.v:286](../rtl/kalman/kalman_core.v#L286)) |

Thông số hệ thống ([kalman_top.v:23-24](../fpga/de2i150/uart_top/rtl/kalman_top.v#L23-L24)): `CLK_HZ = 50_000_000`, `BAUD = 115_200`.

---

## 3. Kiến trúc hệ thống

### 3.1 Sơ đồ khối toàn hệ thống 🟩

```mermaid
flowchart LR
    PC["Laptop (Python)<br/>gửi z = (X, Y) FP32"]
    subgraph FPGA["kalman_top (Cyclone IV GX, 50 MHz)"]
        RST["Đồng bộ reset<br/>KEY[0] → 2 FF"]
        RX["uart_rx<br/>16× oversampling"]
        PP["packet_parser<br/>AA 55 | X | Y | CS"]
        KF["kalman_core<br/>FSM 7 bước + datapath FP32"]
        PB["packet_builder<br/>55 AA | x̂ | vx | ŷ | vy | CS"]
        TX["uart_tx<br/>434 chu kỳ/bit"]
        LED["LED trạng thái<br/>LEDR[17:0]"]
    end
    PC -- "UART_RX (GPIO[0], PIN_G16)<br/>11 byte" --> RX
    RX -- "rx_data, rx_valid" --> PP
    PP -- "pkt_valid, z_x, z_y, meas_valid" --> KF
    KF -- "done, x̂, vx, ŷ, vy" --> PB
    PB -- "tx_data, tx_start / tx_busy" --> TX
    TX -- "UART_TX (GPIO[1], PIN_F17)<br/>19 byte" --> PC
    KF -- "cycles[11:0]" --> LED
    PP -- "pkt_err" --> LED
    RX -- "frame_err" --> LED
    RST -. rst_n .-> RX & PP & KF & PB & TX
```

### 3.2 Bản đồ phụ thuộc module 🟩

```mermaid
flowchart TD
    TOP[kalman_top] --> URX[uart_rx]
    TOP --> PAR[packet_parser]
    TOP --> CORE[kalman_core]
    TOP --> BLD[packet_builder]
    TOP --> UTX[uart_tx]
    CORE --> PT[positional_transform<br/>chỉ nối dây]
    CORE --> MM1["mat_mul u_mm1"]
    CORE --> MM2["mat_mul u_mm2"]
    CORE --> A1["mat_add #(16) u_add1"]
    CORE --> A2["mat_add #(4) u_add2"]
    CORE --> A3["mat_add #(4) u_add3"]
    CORE --> D0["fp32_div u_div0"]
    CORE --> D1["fp32_div u_div1"]
    MM1 --> M4a["4 × fp32_mul"] & AD3a["3 × fp32_add (cây cộng)"]
    MM2 --> M4b["4 × fp32_mul"] & AD3b["3 × fp32_add (cây cộng)"]
    A1 --> L16["16 × fp32_add"]
    A2 --> L4a["4 × fp32_add"]
    A3 --> L4b["4 × fp32_add"]
```

Tổng số khối số học FP32 trong lõi: **8 × `fp32_mul`**, **30 × `fp32_add`** (6 trong 2 cây cộng + 24 trong 3 bộ cộng ma trận), **2 × `fp32_div`**.

### 3.3 Giao diện top-level ([kalman_top.v:16-22](../fpga/de2i150/uart_top/rtl/kalman_top.v#L16-L22))

| Cổng | Hướng | Chân FPGA | Chuẩn I/O | Chức năng |
|---|---|---|---|---|
| `CLOCK_50` | in | PIN_AJ16 | 3.3-V LVTTL | Clock 50 MHz |
| `KEY[0]` | in | PIN_AA26 | 2.5 V | Reset (nhấn = 0) |
| `UART_RX` | in | PIN_G16 (GPIO[0], JP3 chân 1) | 3.3-V LVTTL | Nhận từ TXD của USB-UART |
| `UART_TX` | out | PIN_F17 (GPIO[1], JP3 chân 2) | 3.3-V LVTTL | Phát tới RXD của USB-UART |
| `LEDR[17:0]` | out | xem `.qsf` | 2.5 V | Trạng thái (mục 3.4) |

### 3.4 LED trạng thái ([kalman_top.v:76-96](../fpga/de2i150/uart_top/rtl/kalman_top.v#L76-L96))

| LED | Ý nghĩa |
|---|---|
| `LEDR[17]` | Nhịp tim, bit 24 của bộ đếm, khoảng 1,5 Hz |
| `LEDR[16]` | Đảo trạng thái mỗi gói đúng |
| `LEDR[15]` | Đã có gói sai checksum (giữ đến khi reset) |
| `LEDR[14]` | Gói gần nhất là “mất mẫu đo” |
| `LEDR[13]` | Đã có lỗi khung UART (stop bit = 0) |
| `LEDR[11:0]` | Số chu kỳ của lần lọc gần nhất (nhị phân; 152 = `0000 1001 1000`) |

---

## 4. Cơ sở toán học Kalman Filter 2D

🟦 Bộ lọc Kalman là bộ ước lượng **tối ưu theo nghĩa bình phương trung bình** cho hệ tuyến tính có nhiễu Gauss. Ở mỗi bước $k$ nó duy trì:

- $\hat{x}_k$: ước lượng trạng thái (vị trí và vận tốc),
- $P_k$: ma trận hiệp phương sai sai số ước lượng (độ “không chắc chắn”).

Chu trình gồm 2 pha:

1. **Prediction:** dùng mô hình chuyển động để đoán trạng thái kế tiếp. Độ không chắc chắn tăng thêm $Q$.
2. **Update (correction):** so sánh dự đoán với phép đo $z_k$, trộn hai nguồn theo **độ lợi Kalman** $K_k$. Nguồn nào tin cậy hơn (phương sai nhỏ hơn) thì được trọng số lớn hơn.

Trong bài toán theo dõi vật thể 2D trên ảnh, phép đo chỉ có vị trí (từ bộ detection). Vận tốc là đại lượng **ẩn**, được bộ lọc tự suy ra từ chuỗi vị trí.

---

## 5. Mô hình không gian trạng thái

### 5.1 Mô hình rút ra từ code 🟩

**Vectơ trạng thái** ([kalman_core.v:6](../rtl/kalman/kalman_core.v#L6), [kalman_core.v:403-407](../rtl/kalman/kalman_core.v#L403-L407)): thứ tự lưu trong thanh ghi `xh[0..3]`:

$$
x_k = \begin{bmatrix} x \\ v_x \\ y \\ v_y \end{bmatrix}
\qquad (\texttt{xh[0]}=x,\ \texttt{xh[1]}=v_x,\ \texttt{xh[2]}=y,\ \texttt{xh[3]}=v_y)
$$

**Ma trận chuyển trạng thái** $A$ (trong code gọi `A_c`, bài báo gọi $A$, tương đương $F$ trong nhiều tài liệu), [kalman_core.v:98-102](../rtl/kalman/kalman_core.v#L98-L102):

$$
A = \begin{bmatrix} 1 & \Delta t & 0 & 0 \\ 0 & 1 & 0 & 0 \\ 0 & 0 & 1 & \Delta t \\ 0 & 0 & 0 & 1 \end{bmatrix},\qquad \Delta t = \texttt{DT} = 1{,}0
$$

**Ma trận điều khiển** $B$: **không dùng** (không có đầu vào điều khiển $u_k$).

**Ma trận quan sát** $H$: không lưu thành ma trận. Nó được hiện thực **ngầm** bằng nối dây trong `positional_transform.v`:

$$
H = \begin{bmatrix} 1 & 0 & 0 & 0 \\ 0 & 0 & 1 & 0 \end{bmatrix}
$$

**Nhiễu quá trình, nhiễu đo, hiệp phương sai ban đầu** ([kalman_core.v:103](../rtl/kalman/kalman_core.v#L103), [kalman_core.v:201](../rtl/kalman/kalman_core.v#L201), [kalman_core.v:287](../rtl/kalman/kalman_core.v#L287)):

$$
Q = 1{,}0\cdot I_4,\qquad R = 50\cdot I_2,\qquad P_0 = 100\cdot I_4,\qquad \hat{x}_0 = \mathbf{0}
$$

### 5.2 Hệ quả cấu trúc quan trọng 🟩

Vì $A$ khối chéo (trục $x$ và $y$ độc lập), còn $Q$, $R$, $P_0$ đều chéo, ma trận $P$ **luôn khối chéo** theo hai cặp $(x, v_x)$ và $(y, v_y)$. Các hiệp phương sai chéo giữa hai trục, ví dụ $P_{02}$, bằng **đúng 0** ở mọi bước, kể cả trong FP32: tích với 0 và tổng các số 0 đều cho 0 chính xác.

Hệ quả là ma trận đổi mới $S$ luôn **chéo**. Thiết kế khai thác điều này để chỉ cần 2 phép chia (xem 6.2 và phát hiện **R-03**).

### 5.3 Khác biệt so với mô hình CV “chuẩn” 🟦

Mô hình CV rời rạc chuẩn thường lấy $Q$ từ nhiễu gia tốc trắng:

$$
Q_{\text{CV}} = \sigma_a^2 \begin{bmatrix} \tfrac{\Delta t^4}{4} & \tfrac{\Delta t^3}{2} \\ \tfrac{\Delta t^3}{2} & \Delta t^2 \end{bmatrix} \ \text{(mỗi trục)}
$$

Project dùng $Q = I_4$ theo bài báo. Đây là lựa chọn đơn giản hoá, **không phải lỗi**, nhưng cần ghi rõ khi trình bày.

---

## 6. Phương trình Prediction và Update

### 6.1 Dạng lý thuyết 🟦

**Prediction**

$$
\hat{x}_k^- = A\,\hat{x}_{k-1} \qquad\qquad P_k^- = A\,P_{k-1}\,A^T + Q
$$

**Update**

$$
\begin{aligned}
\tilde{y}_k &= z_k - H\hat{x}_k^- &&\text{(innovation / residual)}\\
S_k &= H P_k^- H^T + R &&\text{(innovation covariance, 2×2)}\\
K_k &= P_k^- H^T S_k^{-1} &&\text{(Kalman gain, 4×2)}\\
\hat{x}_k &= \hat{x}_k^- + K_k\,\tilde{y}_k &&\text{(state correction)}\\
P_k &= (I - K_k H)\,P_k^- &&\text{(covariance update)}
\end{aligned}
$$

| Ký hiệu | Kích thước | Ý nghĩa |
|---|---|---|
| $\hat{x}_k^-$, $\hat{x}_k$ | 4×1 | Trạng thái dự đoán / sau cập nhật |
| $P_k^-$, $P_k$ | 4×4 | Hiệp phương sai dự đoán / sau cập nhật |
| $z_k$ | 2×1 | Vị trí đo được (px) |
| $\tilde{y}_k$ | 2×1 | Độ lệch giữa đo và dự đoán |
| $S_k$ | 2×2 | Hiệp phương sai của innovation |
| $K_k$ | 4×2 | Độ lợi Kalman |

### 6.2 Dạng **thực sự được hiện thực** 🟩

Lõi tính theo 7 bước, với 3 điểm khác dạng lý thuyết:

**(a) Nghịch đảo $S$ dạng chéo** ([kalman_core.v:117-119](../rtl/kalman/kalman_core.v#L117-L119), [kalman_core.v:269-273](../rtl/kalman/kalman_core.v#L269-L273)):

$$
\det S \approx S_{00}\,S_{11}, \qquad
S^{-1} \approx \frac{1}{S_{00}S_{11}}\begin{bmatrix} S_{11} & 0 \\ 0 & S_{00}\end{bmatrix}
= \begin{bmatrix} 1/S_{00} & 0 \\ 0 & 1/S_{11}\end{bmatrix}
$$

Công thức đầy đủ là $S^{-1} = \frac{1}{S_{00}S_{11}-S_{01}S_{10}}\begin{bmatrix} S_{11} & -S_{01}\\ -S_{10} & S_{00}\end{bmatrix}$. Hai dạng **trùng nhau chính xác** khi $S_{01}=S_{10}=0$, và điều này luôn đúng với mô hình hiện tại (mục 5.2).

Lưu ý: phần cứng tính $S_{11}/\det$ chứ không tính $1/S_{00}$ trực tiếp. Hai cách khác nhau ở bit làm tròn, và mô hình `kalman_hw_f32` làm đúng như phần cứng ([kalman_ref.py:67-70](../model/kalman_ref.py#L67-L70)).

**(b) Cập nhật trạng thái dạng phân phối** ([kalman_core.v:227-241](../rtl/kalman/kalman_core.v#L227-L241)):

$$
\hat{x}_k = \hat{x}_k^- + \big(K z_k - K (H\hat{x}_k^-)\big)
$$

Về toán học, công thức này tương đương $\hat{x}_k^- + K(z_k - H\hat{x}_k^-)$. Về số học FP32 thì khác: phải trừ hai số lớn gần bằng nhau (xem **R-07**).

**(c) Cập nhật hiệp phương sai dạng đơn giản**

$$
P_k = P_k^- - (KH)\,P_k^-
$$

Đây là dạng “simple form”, không phải dạng Joseph $(I-KH)P^-(I-KH)^T + KRK^T$.

**Mất mẫu đo** (`meas_valid = 0`, khi $z_x$ là NaN): chỉ chạy bước 1-2, rồi gán $\hat{x}_k = \hat{x}_k^-$, $P_k = P_k^-$ ([kalman_core.v:340-347](../rtl/kalman/kalman_core.v#L340-L347)).

---

## 7. Ánh xạ phép toán sang RTL

### 7.1 Bảng ánh xạ chi tiết 🟩

Chu kỳ đo trong ModelSim ([transcript](../results/v1/modelsim_transcript.txt), log chạy lại ngày 23/11/2026), cho mẫu có đo:

| Bước (`step`) | Trạng thái FSM | Phép toán | Khối phần cứng | Toán hạng → kết quả (thanh ghi) | Số lượt (issue) | Chu kỳ |
|---|---|---|---|---|---|---|
| 1 | `ST_S1` | $\hat{x}^- = A\hat{x}$ **song song** $AP$ | `u_mm1` (mode 0) ‖ `u_mm2` (mode 0) | `A_c`,`xh_col` → `xp[0..3]` ‖ `A_c`,`P_f` → `AP[0..15]` | 4 ‖ 16 | 25 |
| 2 | `ST_S2` | $(AP)A^T$ | `u_mm2` (mode 0) | `AP_f`,`At_c` → `APAt[0..15]` | 16 | 29 (S2+S2A) |
| 2 | `ST_S2A` | $P^- = APA^T + Q$ | `u_add1` (16 làn) | `APAt_f`,`Q_c` → `Pp[0..15]` | 1 | ⤴ |
| 3 | `ST_S3A` | $S = HP^-H^T + R$ | `positional_transform` + `u_add1` (4 làn đầu) | `HPHt_v`, `{R,0,0,R}` → `Sm[0..3]` | 1 | 14 (S3A+S3D) |
| 3 | `ST_S3D` | $\det = S_{00}S_{11}$ | 1 bộ nhân của `u_mm2` | `detA_f`,`detB_f` → `det` | 1 | ⤴ |
| 4 | `ST_S4` | $S^{-1}$ chéo: $S_{11}/\det$, $S_{00}/\det$ | `u_div0` ‖ `u_div1` | `Sm[3]`,`Sm[0]`,`det` → `Si0`,`Si1` | 1 | 29 |
| 5 | `ST_S5` | $K = (P^-H^T)S^{-1}$ | `positional_transform` + `u_mm2` (mode 1) | `PHt_f`,`Si_f` → `K[0..7]` | 4 | 13 |
| 6 | `ST_S6` | $Kz$ | `u_mm1` (mode 2) | `K_f`,`z_col` → `Kz[0..3]` | 2 | 11 |
| 7 | `ST_S7` | $K(H\hat{x}^-)$ ‖ $(KH)P^-$ ‖ $Kz-KH\hat{x}^-$ → $\hat{x}^-+(\cdot)$ ‖ $P^- - KHP^-$ | `u_mm1` (mode 2) ‖ `u_mm2` (mode 0) → `u_add2` → `u_add3` ‖ `u_add1` | → `KHx`, `KHP`, `xh`, `P` | 2 ‖ 16 | 30 (gồm `ST_DONE`) |
| | | | | **Tổng chu kỳ bận** | **61 lượt nhân ma trận** | **151 (+1) = 152** |

Khi mất mẫu đo: chỉ bước 1 (25) và bước 2 (29), cộng chu kỳ `ST_DONE`, nên tổng là **56 chu kỳ**.

Định nghĩa “152 chu kỳ”: số sườn clock tính từ sườn lõi nhận `start` đến sườn `done` lên 1 (biến `ncyc` trong [tb_kalman_core.v:64](../tb/core/tb_kalman_core.v#L64)). Con số này trùng với thanh ghi `cycles` của lõi.

### 7.2 Phép toán nào song song, phép nào tuần tự 🟩

- **Song song:**
  - Bước 1: hai bộ nhân ma trận chạy đồng thời.
  - Bước 4: hai bộ chia chạy đồng thời.
  - Bước 7: nhánh trạng thái (`mm1 → add2 → add3`) chạy song song với nhánh hiệp phương sai (`mm2 → add1`). Hai cờ `xph`, `pph` theo dõi tiến độ từng nhánh ([kalman_core.v:377-393](../rtl/kalman/kalman_core.v#L377-L393)).
- **Song song mức phần tử:**
  - Mỗi lượt `mat_mul` tính 1 tích vô hướng 4 phần tử (mode 0) hoặc 2 phần tử kết quả (mode 1/2) bằng 4 bộ nhân.
  - `mat_add` cộng 16 hoặc 4 phần tử trong cùng một chu kỳ.
- **Pipeline:** `mat_mul` nhận **1 lượt mới mỗi chu kỳ** (độ trễ 8). Nhờ đó 16 lượt của phép nhân 4×4·4×4 chỉ mất khoảng 16 + 8 chu kỳ.
- **Tuần tự:** các bước 2 → 3 → 4 → 5 → 6 phụ thuộc dữ liệu nối tiếp nhau. FSM chờ `mm_idle` (không còn lượt nào đang chạy) trước khi chuyển bước.

---

## 8. Kiến trúc RTL và mô tả module

### 8.1 Bảng module 🟩

| Module | File | Chức năng | Độ trễ / thông lượng | Ghi chú |
|---|---|---|---|---|
| `kalman_top` | [fpga/de2i150/uart_top/rtl/kalman_top.v](../fpga/de2i150/uart_top/rtl/kalman_top.v) | Nối UART ↔ parser ↔ lõi ↔ builder, đồng bộ reset, LED | — | `start = pkt_valid & ~kf_busy` (L56) |
| `kalman_core` | [rtl/kalman/kalman_core.v](../rtl/kalman/kalman_core.v) | FSM 11 trạng thái, thanh ghi ma trận, MUX toán hạng | 152 / 56 chu kỳ | Giữ $\hat{x}$, $P$ giữa các mẫu |
| `mat_mul` | [rtl/kalman/mat_mul.v](../rtl/kalman/mat_mul.v) | 4 × `fp32_mul` + cây cộng 2 tầng, 3 chế độ | LAT = 8, 1 lượt/chu kỳ | Có `tag` đi kèm để ghi kết quả đúng chỗ |
| `mat_add` | [rtl/kalman/mat_add.v](../rtl/kalman/mat_add.v) | N × `fp32_add` song song | LAT = 3 | N = 16 hoặc 4 |
| `positional_transform` | [rtl/kalman/positional_transform.v](../rtl/kalman/positional_transform.v) | $P^-H^T$, $HP^-H^T$, $KH$, $H\hat{x}^-$ | 0 (chỉ nối dây) | Nhân với ma trận 0/1 = chọn phần tử |
| `fp32_mul` | [rtl/fp32/fp32_mul.v](../rtl/fp32/fp32_mul.v) | Nhân FP32 | 2 chu kỳ, pipeline | Suy ra 24×24 trên DSP |
| `fp32_add` | [rtl/fp32/fp32_add.v](../rtl/fp32/fp32_add.v) | Cộng / trừ FP32 | 3 chu kỳ, pipeline | G/R/S, đếm số 0 đầu (CLZ) |
| `fp32_div` | [rtl/fp32/fp32_div.v](../rtl/fp32/fp32_div.v) | Chia FP32 (restoring) | 28 chu kỳ, không pipeline | 1 bit thương / chu kỳ |
| `uart_rx` | [rtl/uart/uart_rx.v](../rtl/uart/uart_rx.v) | Nhận 8N1, oversampling 16× | — | Đồng bộ 2 FF |
| `uart_tx` | [rtl/uart/uart_tx.v](../rtl/uart/uart_tx.v) | Phát 8N1 | 434 chu kỳ/bit | — |
| `packet_parser` | [rtl/uart/packet_parser.v](../rtl/uart/packet_parser.v) | Tách gói 11 byte, kiểm checksum, phát hiện NaN | 1 chu kỳ sau byte cuối | — |
| `packet_builder` | [rtl/uart/packet_builder.v](../rtl/uart/packet_builder.v) | Đóng gói 19 byte, điều khiển `uart_tx` | 19 khung UART | Chỉ nhận `send` khi `S_IDLE` |

### 8.2 `kalman_core`: giao diện ([kalman_core.v:25-38](../rtl/kalman/kalman_core.v#L25-L38))

| Tín hiệu | Hướng | Rộng | Mô tả |
|---|---|---|---|
| `clk`, `rst_n` | in | 1 | Clock, reset bất đồng bộ mức thấp |
| `start` | in | 1 | Xung 1 chu kỳ: có mẫu đo mới (chỉ nhận ở `ST_IDLE`) |
| `meas_valid` | in | 1 | 0 = mất mẫu đo, chỉ dự đoán |
| `z_x`, `z_y` | in | 32 | Phép đo FP32 |
| `done` | out | 1 | Xung 1 chu kỳ: $\hat{x}_k$ sẵn sàng |
| `busy` | out | 1 | `state != ST_IDLE` |
| `x_est`, `vx_est`, `y_est`, `vy_est` | out | 32 | `xh[0..3]` |
| `step` | out | 3 | Bước đang chạy 1..7 (0 = rảnh) |
| `cycles` | out | 16 | Số chu kỳ của lần lọc vừa xong |

### 8.3 Thanh ghi dữ liệu trong lõi ([kalman_core.v:73-86](../rtl/kalman/kalman_core.v#L73-L86))

| Thanh ghi | Phần tử FP32 | Vai trò | Giữ giữa các mẫu? |
|---|---|---|---|
| `xh` | 4 | $\hat{x}_{k-1} \to \hat{x}_k$ | **Có** |
| `P` | 16 | $P_{k-1} \to P_k$ | **Có** |
| `xp` | 4 | $\hat{x}^-$ | không |
| `AP`, `APAt`, `Pp`, `KHP` | 16 mỗi loại | Trung gian 4×4 | không |
| `Sm` | 4 | $S$ (2×2) | không |
| `det`, `Si0`, `Si1` | 1 mỗi loại | $\det S$, $S^{-1}$ chéo | không |
| `K` | 8 | $K$ (4×2) | không |
| `Kz`, `KHx` | 4 mỗi loại | $Kz$, $KH\hat{x}^-$ | không |
| `zx`, `zy` | 1 mỗi loại | Phép đo đã chốt | không |

Tổng cộng **113 thanh ghi FP32 = 3.616 bit** dữ liệu. Báo cáo fitter cho thấy `kalman_core` dùng 3.625 thanh ghi ở cấp riêng của nó (dữ liệu + FSM/bộ đếm, sau physical synthesis).

Ma trận được “trải phẳng” thành bus 512 bit theo quy ước: phần tử $(r,c)$ nằm ở bit `[32*(4r+c) +: 32]`. Ma trận nhỏ hơn được đặt ở góc trên-trái, phần dư điền 0 ([kalman_core.v:91-134](../rtl/kalman/kalman_core.v#L91-L134)).

### 8.4 `mat_mul`: 3 chế độ MUX ([mat_mul.v:54-75](../rtl/kalman/mat_mul.v#L54-L75), [mat_mul.v:119-120](../rtl/kalman/mat_mul.v#L119-L120))

| `mode` | Dùng cho | 4 bộ nhân tính | Kết quả |
|---|---|---|---|
| 0 | $4{\times}4\cdot4{\times}4$, $4{\times}4\cdot4{\times}1$ | $A_{r0}B_{0c},\dots,A_{r3}B_{3c}$ | `c0` = $(p_0+p_1)+(p_2+p_3)$ |
| 1 | $K = (P^-H^T)_{4\times2}\cdot S^{-1}_{2\times2}$ | hàng $r$ × 2 cột | `c0` = $p_0+p_1$, `c1` = $p_2+p_3$ |
| 2 | $K z$, $K(H\hat{x}^-)$ | 2 hàng $r, r{+}1$ × 1 cột | `c0` (hàng $r$), `c1` (hàng $r{+}1$) |

Tổng tầng 1 (`s01`, `s23`) được làm trễ 3 chu kỳ để thẳng hàng với `s0123`. Quartus suy ra phần trễ này thành `altshift_taps` (M9K) trong `u_mm2`. Cờ `valid`, `tag`, `mode` đi qua thanh ghi dịch dài 8 chu kỳ, song song với dữ liệu.

---

## 9. Datapath và Control path

### 9.1 FSM của `kalman_core` 🟩 ([kalman_core.v:46-56](../rtl/kalman/kalman_core.v#L46-L56), [kalman_core.v:318-399](../rtl/kalman/kalman_core.v#L318-L399))

```mermaid
stateDiagram-v2
    [*] --> ST_IDLE
    ST_IDLE --> ST_S1 : start (chốt z, mv)
    ST_S1 --> ST_S1 : idx < 16 (phát lượt)
    ST_S1 --> ST_S2 : idx = 16 & mm_idle
    ST_S2 --> ST_S2A : idx = 16 & mm_idle
    ST_S2A --> ST_S3A : a1_ov & mv = 1
    ST_S2A --> ST_DONE : a1_ov & mv = 0 (chỉ dự đoán: xh = xp, P = P⁻)
    ST_S3A --> ST_S3D : a1_ov (chốt S)
    ST_S3D --> ST_S4 : mm_idle (có det)
    ST_S4 --> ST_S5 : d0_done (chốt Si0, Si1)
    ST_S5 --> ST_S6 : idx = 4 & mm_idle
    ST_S6 --> ST_S7 : idx = 2 & mm_idle
    ST_S7 --> ST_DONE : xph = 3 & pph = 2
    ST_DONE --> ST_IDLE : done = 1, cycles = cnt + 1
```

Các bộ đếm điều khiển:

| Tín hiệu | Vai trò |
|---|---|
| `idx` (5 bit) | Chỉ số lượt đang phát vào `mat_mul` |
| `infl1`, `infl2` (5 bit) | Số lượt đang “bay” trong `u_mm1` / `u_mm2`: +1 khi `in_valid`, −1 khi `out_valid` ([L292-293](../rtl/kalman/kalman_core.v#L292-L293)) |
| `mm_idle` | `infl1 == 0 && infl2 == 0`, điều kiện chuyển bước |
| `xph`, `pph` | Pha của 2 nhánh song song trong bước 7 |
| `cnt` | Đếm chu kỳ khi `state != ST_IDLE` |

### 9.2 Datapath 🟩

Kiến trúc là **time-shared datapath**: dùng ít khối tính toán, tái sử dụng chúng qua nhiều bước.

- **MUX toán hạng tổ hợp** ([kalman_core.v:169-245](../rtl/kalman/kalman_core.v#L169-L245)): theo `state` và `idx`, chọn ma trận nào đưa vào `mm1`/`mm2`/`add1`, chế độ nào, và gán `tag` đích.
- **Ghi kết quả theo `tag`** ([kalman_core.v:295-314](../rtl/kalman/kalman_core.v#L295-L314)): mỗi lượt mang tag 7 bit `{đích[2:0], chỉ số[3:0]}`. Khi `out_valid`, kết quả được ghi vào đúng thanh ghi và đúng phần tử. FSM vì vậy không cần đếm độ trễ pipeline.
- **`positional_transform`**: không tốn tài nguyên tính toán, vì $H$ chỉ gồm 0 và 1.

```mermaid
flowchart LR
    REG["Thanh ghi ma trận<br/>xh, P, xp, AP, APAt, Pp,<br/>Sm, det, Si, K, Kz, KHx, KHP"]
    PT[positional_transform]
    MUX["MUX toán hạng<br/>(state, idx)"]
    MM1["u_mm1<br/>LAT 8"]
    MM2["u_mm2<br/>LAT 8"]
    AD1["u_add1 ×16<br/>LAT 3"]
    AD2["u_add2 ×4"] --> AD3["u_add3 ×4"]
    DV["u_div0, u_div1<br/>28 chu kỳ"]
    WB["Ghi theo tag / theo state"]
    REG --> PT --> MUX
    REG --> MUX
    MUX --> MM1 & MM2 & AD1 & AD2 & DV
    MM1 & MM2 -- "c0, c1, out_tag" --> WB
    AD1 & AD3 & DV --> WB
    WB --> REG
```

### 9.3 Đường găng thời gian 🟩

Theo báo cáo TimeQuest ([kalman_de2i_150.sta.summary](../results/v1/quartus/uart_top/kalman_de2i_150.sta.summary), model Slow 1200 mV 85 °C), đường găng đi từ `kalman_core:u_kf|state.ST_S3A` đến `mat_add:u_add1|fp32_add:g_lane[3]|my1[3]`. Đường này gồm:
- giải mã `state`,
- MUX toán hạng,
- tầng 0 tổ hợp của `fp32_add`: so sánh, hoán đổi, dịch căn mũ, tính sticky.

Trễ dữ liệu 16,83 ns, **slack +3,052 ns**, **Fmax = 59,0 MHz**.

---

## 10. Thiết kế số học Floating-Point

### 10.1 Định dạng 🟩

Project **không dùng fixed-point**. Toàn bộ datapath dùng IEEE-754 single precision:

| Trường | Bit | Ghi chú |
|---|---|---|
| Dấu | `[31]` | |
| Mũ | `[30:23]`, bias 127 | |
| Phần định trị | `[22:0]` + bit ẩn | Độ chính xác 24 bit, tương đương $2^{-24} \approx 6\cdot10^{-8}$ tương đối |

### 10.2 Hành vi của các khối số học 🟩

| Đặc tính | `fp32_mul` | `fp32_add` | `fp32_div` |
|---|---|---|---|
| Làm tròn | RNE (guard + sticky) | RNE (G, R, S) | RNE (G, R + sticky = số dư ≠ 0) |
| Subnormal vào | coi = 0 | coi = 0 | coi = 0 |
| Kết quả quá nhỏ | → ±0 (FTZ) | → ±0 | → ±0 |
| Tràn | → ±∞ | → ±∞ | → ±∞ |
| NaN | canonical `7FC00000` | `7FC00000` | `7FC00000` |
| ∞ − ∞, 0·∞, 0/0, ∞/∞ | NaN | NaN | NaN |
| Chia cho 0 | — | — | ±∞ (cùng chu kỳ sau) |
| Cờ ngoại lệ | Không có | Không có | Không có |
| Hiện thực | Nhân 24×24 → 48 bit (DSP), chuẩn hoá 1 bit | Hoán đổi để $|X|\ge|Y|$, dịch phải căn mũ (sticky), cộng/trừ 28 bit, CLZ 27 bit, dịch trái | Restoring, 26 vòng lặp, 1 bit/chu kỳ |
| Độ trễ | 2 (pipeline) | 3 (pipeline) | 28 (không pipeline) |

### 10.3 Phân tích độ chính xác 🟩

- **So với mô hình FP32 cùng thứ tự phép tính:** khớp từng bit (mục 14). Vì vậy mọi khác biệt so với float64 chỉ đến từ việc làm tròn FP32, không có lỗi logic.
- **So với Kalman float64** (`kalman_f64` dùng `np.linalg.inv` đầy đủ): lệch tuyệt đối tối đa $1{,}42\cdot10^{-4}$ px (tc04), lệch tương đối tối đa **$1{,}96\cdot10^{-5}$** (tc03). Mức này đạt ngưỡng $10^{-4}$ của `compare.py`. Sai số tương đối vẫn lớn hơn khoảng 300 lần độ phân giải $2^{-24}$, do tích luỹ qua khoảng 100 phép toán mỗi mẫu và qua phép trừ triệt tiêu $Kz - KH\hat{x}^-$.
- **Miền giá trị:** toạ độ ảnh khoảng $10^0$–$10^3$, $P$ khoảng $10^0$–$10^2$, $\det S \approx 10^3$–$10^4$, $K \in (0,1)$. Các giá trị này rất xa ngưỡng tràn và ngưỡng subnormal của FP32, nên **không có rủi ro overflow/underflow** trong vùng làm việc.
- **Chia cho 0:** $S_{00} = P^-_{00} + R \ge 50 > 0$ vì $P^-_{00}\ge 0$. Do đó $\det S > 0$ và **không thể chia cho 0** với tham số hiện tại.
- **Thứ tự cộng:** cây cộng là $(p_0+p_1)+(p_2+p_3)$. Do phép cộng FP không kết hợp, mô hình tham chiếu `dot4` phải làm đúng thứ tự này ([kalman_ref.py:29-32](../model/kalman_ref.py#L29-L32)).

### 10.4 Tác động tài nguyên của FP32 so với fixed-point 🟦

Một `fp32_add` tốn khoảng **830–890 LE**, chủ yếu cho bộ dịch căn mũ và CLZ. 30 bộ cộng chiếm khoảng **25.200 / 33.586 LE (≈ 75 %)** của thiết kế. Bộ nhân FP32 thì gọn (khoảng 250 LE + 7 phần tử DSP 9-bit), vì phần nhân định trị nằm trong DSP.

Nếu dùng fixed-point (ví dụ Q16.16), mỗi bộ cộng chỉ còn khoảng 32 LE. Đổi lại phải phân tích dải động của $P$, $K$, $\det S$ và chấp nhận sai số lượng tử. FP32 được chọn để **không cần phân tích scaling** và **kiểm chứng bit-exact dễ dàng** với NumPy.

---

## 11. Kiến trúc giao tiếp UART

### 11.1 Lớp vật lý 🟩

| Thông số | RX ([uart_rx.v](../rtl/uart/uart_rx.v)) | TX ([uart_tx.v](../rtl/uart/uart_tx.v)) |
|---|---|---|
| Khung | 8N1, LSB trước | 8N1, LSB trước |
| Tạo nhịp | `DIV = 50e6/(115200·16) = 27`, tick 16× | `BIT_CLKS = 50e6/115200 = 434` |
| Chu kỳ bit thực tế | 16 × 27 = 432 chu kỳ = 8,64 µs (−0,47 % so với danh định) | 434 chu kỳ = 8,68 µs (baud thực 115.207, +0,006 %) |
| Lấy mẫu | 1 mẫu ở giữa bit (tick thứ 8 của start, tick 16 các bit sau) | — |
| Đồng bộ | 2 FF trên chân `rx`, mặc định 1 | — |
| Phát hiện lỗi | `frame_err` khi stop bit = 0; start giả (nhiễu) bị bỏ qua | — |

### 11.2 Giao thức gói 🟩

**PC → FPGA, 11 byte** ([packet_parser.v](../rtl/uart/packet_parser.v)):

| Byte | 0 | 1 | 2..5 | 6..9 | 10 |
|---|---|---|---|---|---|
| Nội dung | `AA` | `55` | $z_x$ FP32 little-endian | $z_y$ FP32 little-endian | CS = XOR 8 byte payload |

**FPGA → PC, 19 byte** ([packet_builder.v](../rtl/uart/packet_builder.v)):

| Byte | 0 | 1 | 2..5 | 6..9 | 10..13 | 14..17 | 18 |
|---|---|---|---|---|---|---|---|
| Nội dung | `55` | `AA` | $\hat{x}$ | $v_x$ | $\hat{y}$ | $v_y$ | CS = XOR 16 byte payload |

Header hai chiều đảo nhau (`AA 55` / `55 AA`) để không nhầm khi debug bằng loopback.

### 11.3 Đồng bộ và handshake 🟩

- **Dò header:** chuỗi `AA AA 55` vẫn được nhận đúng ([packet_parser.v:45](../rtl/uart/packet_parser.v#L45)). Byte rác ngoài gói bị bỏ qua.
- **Sai checksum:** phát `pkt_err`, không phát `pkt_valid`. Lõi **giữ nguyên trạng thái** và FPGA **không trả lời**.
- **Mất vật thể:** $z_x$ là NaN (`exp = FF`, `mantissa ≠ 0`) thì `meas_valid = 0` ([packet_parser.v:32](../rtl/uart/packet_parser.v#L32), [L56](../rtl/uart/packet_parser.v#L56)).
- **Parser → lõi:** `start = pkt_valid & ~kf_busy` ([kalman_top.v:56](../fpga/de2i150/uart_top/rtl/kalman_top.v#L56)). Nếu lõi bận thì gói bị bỏ, không có cờ báo (xem R-08).
- **Lõi → builder:** `send = kf_done`. Builder chốt $\{v_y, y, v_x, x\}$ ở `S_IDLE` rồi phát lần lượt 19 byte theo bắt tay `tx_start`/`tx_busy` (trạng thái `S_SEND → S_HOLD → S_WAIT`). Nếu `kf_done` đến khi builder **không** ở `S_IDLE` thì kết quả bị bỏ (xem **R-01**).
- **Không có:** flow control phần cứng (RTS/CTS), số thứ tự gói, timeout giữa các byte, lệnh reset mềm.

---

## 12. Luồng dữ liệu và trình tự xử lý

### 12.1 Trình tự một vòng 🟩

```mermaid
sequenceDiagram
    participant PC as Laptop
    participant RX as uart_rx
    participant PP as packet_parser
    participant KF as kalman_core
    participant PB as packet_builder
    participant TX as uart_tx
    PC->>RX: 11 byte (110 bit, 954,9 µs)
    RX->>PP: rx_valid × 11 (byte cuối chốt ở giữa stop bit)
    PP->>PP: kiểm CS (1 chu kỳ)
    PP->>KF: pkt_valid, z_x, z_y, meas_valid
    Note over KF: 7 bước, 152 chu kỳ = 3,04 µs<br/>(56 chu kỳ nếu z = NaN)
    KF->>PB: done, x̂, vx, ŷ, vy
    PB->>TX: 19 × (tx_start ↔ tx_busy)
    TX->>PC: 19 byte (190 bit, 1650,3 µs)
```

### 12.2 Ngân sách thời gian (tính theo RTL) 🟩

| Chặng | Thời gian |
|---|---|
| PC phát 11 byte trên dây | 954,86 µs |
| `uart_rx` chốt byte cuối ở giữa stop bit | −4,67 µs |
| Parser + khởi động lõi + builder | ≈ 0,08 µs (4 chu kỳ) |
| `kalman_core` | **3,04 µs** |
| `uart_tx` phát 19 byte (19·10·434 + 18·3 chu kỳ) | 1650,28 µs |
| **Tổng trên dây + FPGA** | **≈ 2,604 ms** (mô phỏng `tb_kalman_top`: 2,599 ms) |

---

## 13. Phương pháp kiểm chứng

### 13.1 Chiến lược tổng thể 🟩

Kiểm chứng theo **3 tầng, từ dưới lên**, mỗi tầng so **bit-exact** với một mô hình tham chiếu phần mềm:

```mermaid
flowchart TB
    subgraph REF["Mô hình tham chiếu (Python, scripts/)"]
        NP["NumPy float32 + FTZ<br/>(gen_fp_vectors.py)"]
        HW32["kalman_hw_f32()<br/>đúng thứ tự phép tính phần cứng"]
        F64["kalman_f64()<br/>Kalman chuẩn float64"]
    end
    TC1["TC-01 tb_fp32_units.v<br/>từng khối mul/add/sub/div"] --- NP
    TC2["TC-02..06 tb_kalman_core.v<br/>lõi, 5 kịch bản"] --- HW32
    TC2 -. "độ lệch, RMSE (compare.py)" .- F64
    TC7["TC-07 tb_kalman_top.v<br/>toàn hệ thống qua UART"] --- HW32
```

### 13.2 Các testbench 🟩

| TC | Testbench | DUT | Kích thích | Tham chiếu | So sánh | Tự kiểm tra? |
|---|---|---|---|---|---|---|
| TC-01 | [tb_fp32_units.v](../tb/unit/tb_fp32_units.v) | `fp32_mul`, `fp32_add` (add/sub), `fp32_div` | `fp_vectors.hex`: ngẫu nhiên + ca khó + giá trị đặc biệt | NumPy float32, ép subnormal về 0 | Bit-exact (NaN khớp mọi NaN) | Có, đếm lỗi trong Verilog |
| TC-02..06 | [tb_kalman_core.v](../tb/core/tb_kalman_core.v) | `kalman_core` | `<tc>_meas.hex` | `<tc>_exp.hex` từ `kalman_hw_f32` | Bit-exact 4 phần tử + lệch float64 + RMSE | **Không**: ghi `<tc>_hw.txt`, so offline bằng `compare.py` |
| TC-07 | [tb_kalman_top.v](../tb/system/tb_kalman_top.v) | `kalman_top` | Laptop giả lập phát UART 115200 | `tc07_uart_exp.hex` | Bit-exact, kiểm header + CS gói về | Có, đếm lỗi |

### 13.3 Vector kiểm tra 🟩

**TC-01** ([gen_fp_vectors.py](../scripts/gen_fp_vectors.py)):

| Phép | Ngẫu nhiên | Ca khó | Đặc biệt (0, −0, ±1, 2, 0,5, ±∞, NaN, ±3,4e38, 1,2e-38) | Tổng |
|---|---|---|---|---|
| mul | 40.000 (mũ ±60) | — | 144 | 40.144 |
| div | 40.000 (mũ ±60) | — | 144 | 40.144 |
| add | 40.000 (mũ ±30) | 160.000: cùng mũ, gần triệt tiêu, lệch 1-2 mũ, lệch > 27 | 144 | 200.144 |
| sub | như add | như add | 144 | 200.144 |
| | | | **Tổng** | **480.576** |

**TC-02..07** ([gen_vectors.py](../scripts/gen_vectors.py)). Nhiễu đo Gauss $\sigma = \sqrt{50}$, khớp với $R$, seed cố định 2026:

| TC | Quỹ đạo | Mẫu | Mục đích |
|---|---|---|---|
| tc02_cv | Thẳng đều, $v=(10,5)$ px/khung | 60 | Hội tụ cơ bản |
| tc03_zigzag | Gập 90° mỗi 20 khung | 80 | Đổi hướng đột ngột (sai mô hình) |
| tc04_occlusion | Thẳng đều, **mất mẫu 40-54** (15 mẫu NaN) | 80 | Chỉ dự đoán |
| tc05_outlier | Thẳng đều, **2 mẫu lệch 150 px** | 60 | Nhiễu đột biến |
| tc06_circle | Tròn, $r = 150$ | 120 | Gia tốc hướng tâm liên tục |
| tc07_uart | Thẳng đều, 3 mẫu NaN | 16 | Toàn hệ thống qua UART |

TC-07 còn chèn **byte rác trước gói đầu** và **1 gói sai checksum** ([tb_kalman_top.v:88](../tb/system/tb_kalman_top.v#L88), [L91-97](../tb/system/tb_kalman_top.v#L91-L97)).

### 13.4 Kiểm chứng trên phần cứng thật 🟩

Phần này là kết quả đo trên board. Mã test nằm ngoài project lõi và không được mô tả trong tài liệu này.

- **Qua JTAG (In-System Sources & Probes):** đưa đúng 400 mẫu vào lõi `kalman_core` gốc trên chip, đọc lại kết quả và **số chu kỳ đo bằng bộ đếm phần cứng**. Ngoài ra có chế độ tự kiểm tra 400 mẫu từ ROM trên chip.
- **Qua UART (CP2102):** dùng chính bitstream `kalman_de2i_150.sof`. Chạy 5 kịch bản, stress 2000 mẫu ngẫu nhiên, gửi liên tục 1000 gói, và kiểm tra gói lỗi.

### 13.5 Khoảng trống kiểm chứng 🟨

| Chưa kiểm | Rủi ro liên quan |
|---|---|
| $z_y$ = NaN khi $z_x$ hợp lệ; $z$ = ±∞ | R-02 |
| Gói đến khi builder đang phát (tốc độ cao hơn khoảng 576 gói/s) | R-01 |
| Reset giữa lúc lõi đang tính | — |
| Sai lệch baud lớn, lỗi bit trên đường truyền | R-09 |
| Toán hạng subnormal ngẫu nhiên, mũ ngoài ±60 cho chia | FTZ đã được mô hình hoá, chỉ có ca đặc biệt 1,2e-38 |
| Chạy dài so với float64 (> 120 mẫu) | R-05 |
| Assertion / functional coverage / testbench tự kiểm cho lõi | R-10 |

---

## 14. Kết quả mô phỏng và hiện thực FPGA

### 14.1 Kết quả mô phỏng 🟩

Mô phỏng chạy bằng ModelSim – Intel FPGA Edition 2020.1. Bằng chứng gồm file [transcript](../results/v1/modelsim_transcript.txt) (26/10/2026) và **log chạy lại trên RTL hiện tại ngày 23/11/2026**.

**TC-01, khối số học:**

| Khối | Số vector | Sai |
|---|---|---|
| `fp32_mul` | 40.144 | **0** |
| `fp32_add` | 200.144 | **0** |
| `fp32_sub` | 200.144 | **0** |
| `fp32_div` | 40.144 | **0** |

**TC-02..06, lõi** (`compare.py`, lần chạy lại 23/11/2026):

| Kịch bản | Mẫu | Bit-exact vs `kalman_hw_f32` | Lệch tuyệt đối max vs float64 | Lệch tương đối max | RMSE đo → lọc (px, bỏ 10 mẫu đầu) | Chu kỳ/mẫu |
|---|---|---|---|---|---|---|
| tc02_cv | 60 | **60/60** | 5,98e-05 | 3,38e-06 | 10,40 → **6,48** | 152 |
| tc03_zigzag | 80 | **80/80** | 4,92e-05 | 1,96e-05 | 11,35 → **8,81** | 152 |
| tc04_occlusion | 80 | **80/80** | 1,42e-04 | 2,06e-06 | 10,38 → **7,40** | 152 / 56 |
| tc05_outlier | 60 | **60/60** | 4,49e-05 | 3,28e-06 | 43,61 → **24,84** | 152 |
| tc06_circle | 120 | **120/120** | 3,72e-05 | 1,05e-05 | 9,45 → **5,86** | 152 |
| **Tổng** | **400** | **400/400** | | | | |

Ghi chú: RMSE “đo” của tc04 chỉ tính trên các mẫu có đo, trong khi RMSE “lọc” tính cả đoạn mất mẫu.

Chu kỳ theo bước (từ transcript, mẫu có đo): **25 / 29 / 14 / 29 / 13 / 11 / 30**.

**TC-07, toàn hệ thống qua UART:** 16 gói, **0 lỗi**. Gói sai checksum bị bỏ qua (`LEDR[15] = 1`). 3 mẫu NaN cho `chu kỳ = 56` và `LEDR[14] = 1`. Mỗi vòng **2,599 ms** (mẫu NaN: 2,597 ms).

Waveform: project **không lưu ảnh waveform**. Có thể mở GUI bằng `sim/run_top.do` khi bỏ cờ `-c`.

### 14.2 Kết quả tổng hợp FPGA 🟩

Quartus II 13.0sp1 Web Edition, EP4CGX150DF31C7. Tối ưu `SPEED`, bật physical synthesis (combo logic + register retiming).

| Tài nguyên | Sử dụng | Tỉ lệ |
|---|---|---|
| Logic elements (LUT 4 đầu vào) | **33.586** / 149.760 | 22 % |
| – trong đó LUT-only / register-only | 23.582 / 1.456 | |
| Registers | **10.004** / 152.165 | 7 % |
| Embedded multiplier 9-bit | **56** / 720 (= 24 × 18×18 + 8 × 9×9) | 8 % |
| Memory bits | 462 (5 M9K, do `altshift_taps` trong `u_mm2`) | < 1 % |
| PLL | 0 | |
| Pins | 22 / 508 | 4 % |
| Peak interconnect usage | 63 % | |

Phân bố theo module (Fitter, *Resource Utilization by Entity*):

| Module | LE | Registers | DSP 9-bit |
|---|---|---|---|
| `kalman_core` (riêng cấp này: MUX + thanh ghi + FSM) | 4.554 | 3.625 | — |
| `mat_add u_add1` (16 làn) | **13.558** | 2.616 | — |
| `mat_add u_add2` / `u_add3` (4 làn) | 3.295 / 3.319 | 617 / 669 | — |
| `mat_mul u_mm1` / `u_mm2` | 4.007 / 4.545 | 935 / 903 | 28 / 28 |
| – mỗi `fp32_mul` | ≈ 240–300 | 91–125 | 7 |
| – mỗi `fp32_add` | ≈ 820–890 | 153–171 | — |
| `fp32_div` × 2 | 332 + 347 | 128 + 128 | — |
| `uart_rx` / `uart_tx` | 59 / 42 | 37 / 24 | — |
| `packet_parser` / `packet_builder` | 159 / 200 | 146 / 145 | — |

**Timing** (TimeQuest):

| Model | Setup slack | Hold slack | Fmax |
|---|---|---|---|
| Slow 1200 mV 85 °C | **+3,052 ns** | +0,274 ns | **59,0 MHz** |
| Recovery / Removal | +13,003 / +6,107 ns | | |

Ràng buộc trong [kalman_de2i_150.sdc](../fpga/de2i150/uart_top/kalman_de2i_150.sdc): clock 20 ns. `KEY[0]`, `UART_RX`, `UART_TX`, `LEDR[*]` được đặt false-path vì đã đồng bộ 2 FF hoặc là tín hiệu chậm.

### 14.3 Kết quả đo trên board DE2i-150 🟩

| Thử nghiệm | Kết quả | Nguồn |
|---|---|---|
| Lõi qua JTAG, PC gửi 400 mẫu | **400/400 bit-exact** vs FP32 và ModelSim | `results/v1/board_jtag/report_kf.txt` |
| Số chu kỳ đo bằng phần cứng | **152 × 385 mẫu, 56 × 15 mẫu**: khớp mô phỏng 400/400 | như trên |
| Tự kiểm tra trên chip (ROM, 50 MHz liên tục) | 400/400; 61.401 clock cho 400 mẫu (≈ 325.700 mẫu/s kể cả overhead) | như trên |
| UART, 5 kịch bản | **400/400 bit-exact**, RMSE giống hệt mô phỏng | `results/v1/board_uart/report_uart.md` |
| UART, stress 2000 mẫu ngẫu nhiên (97 NaN) | **2000/2000** bit-exact, 0 mất gói | như trên |
| UART, gửi liên tục 1000 gói | 1000/1000, **574 mẫu/s** | như trên |
| UART, gói sai CS / byte rác / NaN | Đúng hành vi thiết kế | như trên |

---

## 15. Đánh giá hiệu năng

| Chỉ số | Giá trị | Ghi chú |
|---|---|---|
| Độ trễ lõi (có đo) | **152 chu kỳ = 3,04 µs** @ 50 MHz | Đo trên chip |
| Độ trễ lõi (mất đo) | 56 chu kỳ = 1,12 µs | |
| Thông lượng lõi tối đa | 50 MHz / 152 ≈ **328.900 mẫu/s** | Lõi không pipeline giữa các mẫu (1 mẫu một lúc) |
| Fmax (STA) | 59,0 MHz, tức tối đa ≈ 388.000 mẫu/s | **Chưa đo trên board** ở > 50 MHz |
| Phân bổ chu kỳ | Bước 1+2 (dự đoán $P$): 54 (36 %); bước 4 (chia): 29 (19 %); bước 7: 30 (20 %) | |
| Vòng PC → FPGA → PC (mô phỏng) | 2,599 ms | Chỉ thời gian trên dây |
| Vòng PC → FPGA → PC (board, 2400 mẫu) | trung vị **3,93 ms**, TB 3,86 ms, p99 4,90 ms | Thêm ≈ 1,32 ms do USB/Windows |
| Tỉ lệ thời gian lõi / vòng | **0,08 %** | Nút cổ chai là UART |
| Thông lượng ping-pong / streaming | 259 / **574** mẫu/s | Giới hạn TX 115200: 606 mẫu/s |
| Chất lượng lọc | RMSE giảm 22–43 % (tc02: 10,40 → 6,48 px) | |
| Công suất | **Chưa đo** (chưa chạy PowerPlay) | |

---

## 16. Kết quả code review

Mức độ: **Critical** = sai chức năng hoặc hỏng hệ thống; **Major** = ảnh hưởng đáng kể độ tin cậy / độ chính xác / hiệu năng; **Minor** = dễ bảo trì, tối ưu; **Enhancement** = tuỳ chọn.

Loại: ✅ **Lỗi xác nhận** (chắc chắn xảy ra khi đủ điều kiện, suy ra trực tiếp từ code) · ⚠️ **Rủi ro tiềm ẩn** (chỉ xảy ra khi đổi tham số hoặc đầu vào bất thường) · 💡 **Khuyến nghị**.

> **Không phát hiện lỗi mức Critical** trong điều kiện vận hành của project: tham số hiện tại, PC gửi gói và chờ trả lời. Mọi kiểm thử mô phỏng và trên board đều đạt.

| ID | Mức | Loại | Vấn đề | Vị trí |
|---|---|---|---|---|
| R-01 | **Major** | ✅ | Mất gói trả lời khi PC gửi nhanh hơn tốc độ phát | `kalman_top.v:56`, `packet_builder.v:53` |
| R-02 | **Major** | ✅ | NaN ở $z_y$ hoặc ±∞ làm hỏng trạng thái vĩnh viễn | `packet_parser.v:32`, `kalman_core.v` |
| R-03 | **Major** | ⚠️ | $S^{-1}$ chỉ đúng khi $S$ chéo (giả định ngầm) | `kalman_core.v:117-119, 203-209, 269-273` |
| R-04 | Minor | ⚠️ | `ST_S4` chỉ chờ `d0_done` | `kalman_core.v:361-366` |
| R-05 | Minor | ⚠️ | Cập nhật $P$ dạng đơn giản, không ép đối xứng | `kalman_core.v:236-238` |
| R-06 | Minor | 💡 | Không có reset mềm / cấu hình $Q$, $R$, $P_0$ lúc chạy | `kalman_core.v:19-24`, `kalman_top.v` |
| R-07 | Minor | 💡 | $Kz - K(H\hat{x}^-)$: thêm 1 phép nhân và có trừ triệt tiêu | `kalman_core.v:220-241` |
| R-08 | Minor | ✅ | Gói đến khi lõi bận bị bỏ, không có cờ báo | `kalman_top.v:56` |
| R-09 | Minor | 💡 | UART RX lấy 1 mẫu/bit, không timeout giữa các byte | `uart_rx.v`, `packet_parser.v` |
| R-10 | Minor | 💡 | Testbench lõi không tự kiểm; TC-07 chỉ 16 mẫu | `tb_kalman_core.v` |
| R-11 | Enhancement | 💡 | `u_add1` 16 làn chiếm 40 % LE nhưng chỉ dùng 3 lần/mẫu | `kalman_core.v:262` |
| R-12 | Enhancement | 💡 | $APA^T$ tính bằng 32 tích vô hướng đầy đủ dù $A$ thưa | `kalman_core.v:178-192` |
| R-13 | Enhancement | 💡 | Đường găng state → MUX → căn mũ `fp32_add` | `kalman_core.v:169-245` |

### R-01 — Mất gói trả lời khi gói vào nhanh hơn gói ra (Major, lỗi xác nhận)

1. **Mô tả:** `packet_builder` chỉ nhận `send` khi ở `S_IDLE` ([packet_builder.v:53](../rtl/uart/packet_builder.v#L53)). Còn `kalman_top` khởi động lõi chỉ dựa vào `~kf_busy` mà không xét `pb_busy` ([kalman_top.v:56](../fpga/de2i150/uart_top/rtl/kalman_top.v#L56)). Một gói vào mất 0,95 ms, nhưng một gói ra mất 1,65 ms. Nếu PC gửi gói mới khi builder còn đang phát, lõi vẫn cập nhật $\hat{x}$, $P$ nhưng **kết quả không được gửi về**.
2. **Module:** `kalman_top`, `packet_builder`.
3. **Tín hiệu:** `pkt_valid & ~kf_busy`, `send = kf_done`, `state != S_IDLE`.
4. **Ảnh hưởng:** PC và FPGA lệch nhau một mẫu mà không bên nào biết. Không có số thứ tự gói nên không phát hiện được. Ở chế độ ping-pong (PC chờ trả lời) lỗi không xảy ra. Khi đo trên board, chế độ gửi liên tục phải chèn 9 byte đệm để tránh lỗi này.
5. **Giải pháp:** đưa `pb_busy` vào điều kiện `start`, kèm FIFO nhỏ cho gói vào; hoặc thêm FIFO kết quả; thêm số thứ tự hoặc cờ “overrun” trong gói trả lời.
6. **Ưu tiên:** Cao, nếu hệ thống chạy ở tốc độ khung hình cao hoặc PC không chờ trả lời.

### R-02 — Đầu vào NaN/∞ không được kiểm đầy đủ (Major, lỗi xác nhận)

1. **Mô tả:** `meas_valid` chỉ xét **$z_x$ là NaN** ([packet_parser.v:32](../rtl/uart/packet_parser.v#L32)). Nếu $z_y$ là NaN còn $z_x$ hợp lệ, hoặc nếu $z$ là ±∞, lõi vẫn chạy bước update. Khi đó $Kz$ thành NaN/∞, dẫn tới $\hat{x}$ thành NaN, và vì $\hat{x}$ được giữ giữa các mẫu nên **mọi mẫu sau đều NaN** cho tới khi nhấn KEY0. $P$ không bị ảnh hưởng vì không phụ thuộc $z$. Testbench `tb_kalman_core` cũng chỉ xét $z_x$ ([tb_kalman_core.v:59](../tb/core/tb_kalman_core.v#L59)).
2. **Module:** `packet_parser` (và `kalman_core` không có cơ chế bảo vệ).
3. **Tín hiệu:** `x_nan`, `meas_valid`, `xh[]`.
4. **Ảnh hưởng:** một gói lỗi từ phần mềm detection (checksum vẫn đúng) làm hỏng bộ lọc vĩnh viễn.
5. **Giải pháp:** đặt `meas_valid = 0` khi **$z_x$ hoặc $z_y$** có mũ = `FF` (NaN hoặc ∞); thêm lệnh reset mềm; tuỳ chọn tự reset khi phát hiện $\hat{x}$ là NaN.
6. **Ưu tiên:** Cao, sửa ít.

### R-03 — Nghịch đảo $S$ dạng chéo là giả định ngầm (Major, rủi ro tiềm ẩn)

1. **Mô tả:** $\det S = S_{00}S_{11}$ và $S^{-1} = \mathrm{diag}(S_{11}, S_{00})/\det$, bỏ qua $S_{01}S_{10}$ ([kalman_core.v:117-119](../rtl/kalman/kalman_core.v#L117-L119), [L203-209](../rtl/kalman/kalman_core.v#L203-L209), [L269-273](../rtl/kalman/kalman_core.v#L269-L273)). Khi tính $K$ cũng không dùng $S_{01}$, $S_{10}$.
2. **Hiện tại đúng chính xác** vì $P_{02}=P_{20}=0$ (mục 5.2). Kết quả cũng khớp float64 dùng `np.linalg.inv` đầy đủ ở mức $2\cdot10^{-5}$.
3. **Ảnh hưởng:** nếu sau này dùng $R$ hoặc $P_0$ không chéo, mô hình có liên kết x–y, hay $Q$ có số hạng chéo giữa hai trục, $K$ sẽ **sai mà không có cảnh báo**. Mô hình `kalman_hw_f32` cũng dùng cùng giả định, nên test bit-exact vẫn “đạt”. Chỉ phép so với `kalman_f64` mới phát hiện được.
4. **Giải pháp:** ghi rõ giả định trong tài liệu và tham số; thêm assertion mô phỏng `Sm[1] == 0 && Sm[2] == 0`; hoặc hiện thực nghịch đảo 2×2 đầy đủ (thêm 1 phép nhân và 1 phép trừ cho det, 2 phép đổi dấu).
5. **Ưu tiên:** Trung bình (quan trọng khi mở rộng mô hình).

### R-04 — `ST_S4` chỉ chờ bộ chia thứ nhất (Minor, rủi ro tiềm ẩn)

- **Mô tả:** chuyển sang `ST_S5` khi `d0_done` ([kalman_core.v:365](../rtl/kalman/kalman_core.v#L365)). `Si1` chỉ được ghi nếu `d1_done` xảy ra **trong** `ST_S4`. Hai bộ chia luôn mất 28 chu kỳ, **trừ** khi toán hạng đặc biệt (0, ∞, NaN) làm bộ chia trả kết quả sớm sau 1 chu kỳ ([fp32_div.v:61-66](../rtl/fp32/fp32_div.v#L61-L66)).
- **Ảnh hưởng:** nếu chỉ `Sm[3]` là giá trị đặc biệt, `u_div0` xong sớm và `Si1` giữ giá trị cũ. Với $R = 50$, $S$ không thể bằng 0, ∞ hay NaN, nên hiện **không xảy ra**.
- **Giải pháp:** chờ cả hai cờ done (chốt từng cờ vào thanh ghi riêng).

### R-05 — Cập nhật hiệp phương sai dạng đơn giản (Minor, rủi ro tiềm ẩn)

- **Mô tả:** $P = P^- - (KH)P^-$ tính đủ 16 phần tử độc lập. Không ép $P$ đối xứng, không dùng dạng Joseph.
- **Ảnh hưởng:** với FP32 và chạy rất lâu, $P$ có thể mất đối xứng hoặc mất tính bán xác định dương. Kiểm chứng float64 hiện chỉ dài tối đa 120 mẫu. Stress 2000 mẫu trên board chỉ so với mô hình FP32, chưa so với float64.
- **Giải pháp:** ép đối xứng $P_{ij} = P_{ji}$ (chỉ tính 10 phần tử, giảm cả 6 lượt nhân); thêm test 10⁴–10⁵ mẫu so float64.

### R-06 — Không reset mềm, tham số cố định (Minor, khuyến nghị)

- `DT`, `Q_DIAG`, `R_DIAG`, `P0_DIAG` là `parameter`. Muốn đổi phải tổng hợp lại (khoảng 7 phút).
- Muốn bắt đầu một track mới phải **nhấn KEY0**, không có lệnh qua UART.
- **Giải pháp:** thêm loại gói lệnh (reset, nạp $Q$/$R$), dùng thanh ghi thay cho `parameter`.

### R-07 — Thứ tự tính cập nhật trạng thái (Minor, khuyến nghị)

- Hiện tại $\hat{x} = \hat{x}^- + (Kz - K(H\hat{x}^-))$ cần **2 phép nhân ma trận-vectơ** (bước 6 và bước 7). Hai tích $Kz$ và $KH\hat{x}^-$ đều lớn (cỡ toạ độ × $K$) và gần bằng nhau, nên phép trừ triệt tiêu làm tăng sai số tương đối.
- Dạng $\hat{x}^- + K(z - H\hat{x}^-)$ chỉ cần 1 phép trừ 2 làn và 1 phép nhân ma trận-vectơ. Cách này ít phép toán hơn, chính xác hơn, và rút ngắn bước 6.
- Thay đổi này phải sửa cả mô hình tham chiếu để giữ bit-exact.

### R-08 — Gói bị bỏ khi lõi bận (Minor, lỗi xác nhận nhưng không thể xảy ra ở 115200)

`start = pkt_valid & ~kf_busy` ([kalman_top.v:56](../fpga/de2i150/uart_top/rtl/kalman_top.v#L56)). Một gói cần ≥ 954 µs, lõi chỉ bận 3 µs, nên ở 115200 baud không thể xảy ra. Rủi ro chỉ xuất hiện nếu thay UART bằng giao tiếp nhanh (PCIe, DMA). **Khuyến nghị:** thêm cờ overrun.

### R-09 — Độ bền của UART RX và parser (Minor, khuyến nghị)

- Lấy 1 mẫu giữa bit, không bầu chọn đa số (3/16). Chu kỳ bit RX lệch −0,47 % so với danh định, vẫn chấp nhận được.
- Parser không có timeout giữa các byte. Một gói bị cắt ngắn sẽ “nuốt” byte của gói sau, cho checksum sai rồi tự đồng bộ lại, mất 1–2 gói.
- `frame_err` chỉ báo bằng LED, không ảnh hưởng parser: byte lỗi khung bị bỏ nên parser chờ byte tiếp theo.

### R-10 — Khoảng trống kiểm chứng (Minor, khuyến nghị)

- `tb_kalman_core` không tự so sánh. Kết quả đạt/không đạt phụ thuộc bước `compare.py` chạy riêng.
- TC-07 chỉ 16 mẫu.
- Không có assertion (ví dụ `infl` không âm, `start` không đến khi `busy`), không có coverage FSM.
- Xem bảng 13.5.

### R-11 — Tài nguyên `u_add1` (Enhancement)

`mat_add #(16) u_add1` dùng **13.558 LE (40 % thiết kế)** nhưng chỉ được kích hoạt 3 lần mỗi mẫu (bước 2, 3, 7). Phương án dùng 4 làn và phát 4 lượt sẽ giảm khoảng 10.000 LE, đổi lại thêm khoảng 6–9 chu kỳ. Tương tự, `u_add2` và `u_add3` (≈ 6.600 LE) có thể gộp với nhau.

### R-12 — Khai thác cấu trúc thưa của $A$ (Enhancement)

$A$ chỉ có 6 phần tử khác 0, nhưng $AP$ và $(AP)A^T$ được tính bằng 32 lượt nhân đầy đủ, chiếm **54/152 chu kỳ (36 %)**. Dạng đóng theo từng khối 2×2:

$$
P^-_{xx} = P_{xx} + \Delta t (P_{xv}+P_{vx}) + \Delta t^2 P_{vv} + q,\quad
P^-_{xv} = P_{xv} + \Delta t P_{vv},\quad
P^-_{vv} = P_{vv} + q
$$

Cách này chỉ cần vài phép cộng và nhân vô hướng, giảm độ trễ mạnh.

### R-13 — Đường găng thời gian (Enhancement)

Đường găng (16,8 ns) đi từ `state` qua MUX toán hạng 512 bit vào tầng tổ hợp đầu của `fp32_add`. Chèn 1 tầng thanh ghi sau MUX toán hạng, hoặc tách bộ dịch căn mũ làm 2 tầng, sẽ nâng Fmax lên trên 59 MHz. Đổi lại độ trễ tăng khoảng 1 chu kỳ mỗi lượt.

---

## 17. Hạn chế hiện tại

1. **Mô hình cố định:** CV, 4 trạng thái, $\Delta t = 1$, $Q = I$, $R = 50I$, $P_0 = 100I$ đều cố định lúc tổng hợp. Không thể chỉnh $Q/R$ khi chạy.
2. **Giả định x–y độc lập** (R-03): không mở rộng được sang $R$ hay $Q$ có tương quan nếu không sửa RTL.
3. **Một mục tiêu:** lõi theo dõi 1 vật thể; không có data association hay nhiều bộ trạng thái.
4. **Giao tiếp là nút cổ chai:** UART 115200 baud giới hạn khoảng 260 mẫu/s (ping-pong) hoặc 574 mẫu/s (streaming), trong khi lõi đạt khoảng 329.000 mẫu/s.
5. **Không có flow control / số thứ tự gói** (R-01), **không reset mềm** (R-06).
6. **Kiểm tra đầu vào chưa đầy đủ** (R-02).
7. **Diện tích lớn so với khối lượng tính toán:** 33.586 LE, trong đó khoảng 75 % là bộ cộng FP32 (R-11).
8. **Không có cờ ngoại lệ FP** (overflow, invalid). Subnormal bị flush về 0. Không ảnh hưởng ở miền giá trị hiện tại.

---

## 18. Đề xuất cải tiến

🟨 Tất cả mục dưới đây **chưa được hiện thực**.

| Nhóm | Đề xuất | Lợi ích | Liên quan |
|---|---|---|---|
| Độ tin cậy | Kiểm NaN/∞ ở cả $z_x$, $z_y$; reset mềm qua UART | Không hỏng trạng thái do 1 gói lỗi | R-02, R-06 |
| Độ tin cậy | FIFO vào/ra + `pb_busy` trong điều kiện start + số thứ tự gói | Không mất kết quả khi gửi nhanh | R-01, R-08 |
| Độ đúng | Assertion `S01 = S10 = 0` hoặc nghịch đảo 2×2 đầy đủ; chờ cả 2 bộ chia | An toàn khi mở rộng mô hình | R-03, R-04 |
| Số học | $\hat{x}^- + K(z-H\hat{x}^-)$; ép đối xứng $P$ hoặc dùng dạng Joseph | Chính xác hơn, ít phép toán hơn | R-05, R-07 |
| Hiệu năng | Dạng đóng cho $APA^T$; chỉ tính 10 phần tử của $P$ | Giảm khoảng 40–50 % chu kỳ | R-12 |
| Diện tích | Time-share `u_add1` (4 làn), gộp `u_add2/3` | Giảm ≈ 10.000–13.000 LE | R-11 |
| Tần số | Pipeline MUX toán hạng / căn mũ | Fmax > 59 MHz | R-13 |
| Giao tiếp | Baud 921600 (CP2102 hỗ trợ) hoặc PCIe tới CPU Atom trên DE2i-150 | Vòng từ 2,6 ms xuống ≈ 0,33 ms hoặc cỡ µs | §15 |
| Mô hình | $Q$ theo nhiễu gia tốc ($\sigma_a$), tham số qua thanh ghi | Mô hình vật lý đúng hơn | §5.3 |
| Kiểm chứng | Testbench tự kiểm cho lõi, assertion, coverage FSM, test dài so float64, test NaN ở $z_y$/∞/gói dồn dập | Đóng các khoảng trống ở 13.5 | R-10 |

---

## 19. Lộ trình phát triển

```mermaid
flowchart LR
    P1["Giai đoạn 1 — Độ tin cậy<br/>R-02, R-04, R-06, R-08<br/>+ test bổ sung (13.5)"] --> P2["Giai đoạn 2 — Giao thức<br/>FIFO, số thứ tự, overrun (R-01)<br/>baud 921600"]
    P2 --> P3["Giai đoạn 3 — Tối ưu lõi<br/>dạng đóng APAᵀ, P đối xứng,<br/>K(z − Hx̂⁻), time-share add1"]
    P3 --> P4["Giai đoạn 4 — Mở rộng hệ thống<br/>Q/R cấu hình được, đa mục tiêu,<br/>tích hợp detection (ADV7180) / PCIe"]
```

| Giai đoạn | Nội dung | Tiêu chí hoàn thành |
|---|---|---|
| 1 | Sửa R-02, R-04; thêm reset mềm; testbench tự kiểm + assertion | Test NaN ở $z_y$/∞ đạt; vẫn bit-exact 400/400 |
| 2 | FIFO + số thứ tự gói; tăng baud | Streaming ở tốc độ tối đa không mất gói |
| 3 | Tối ưu thuật toán và diện tích (cập nhật đồng thời mô hình `kalman_hw_f32`) | Độ trễ < 100 chu kỳ, LE < 20.000, vẫn bit-exact với mô hình mới |
| 4 | Tham số hoá, đa mục tiêu, tích hợp pipeline camera | Demo theo dõi thời gian thực |

---

## 20. Kết luận

Project đã hiện thực thành công **một lõi Kalman 2D số thực FP32 hoàn chỉnh trên FPGA**. Các điểm chính:

- **Tự xây dựng toàn bộ khối số học IEEE-754** (nhân, cộng/trừ, chia, RNE, FTZ). Kiểm chứng **480.576 vector, 0 sai** so với NumPy.
- **Kiến trúc time-shared** theo lịch 7 bước của bài báo: 2 bộ nhân ma trận pipeline có `tag`, xử lý song song ở bước 1, 4 và 7, biến đổi vị trí không tốn phần cứng. Độ trễ **152 chu kỳ (3,04 µs)** ở 50 MHz, đạt timing với slack +3,05 ns (Fmax 59 MHz), dùng 22 % LE và 8 % DSP.
- **Kiểm chứng nhiều tầng có mô hình tham chiếu bit-exact**, đã được xác nhận **trên chip thật**: 400/400 mẫu khớp từng bit qua JTAG và qua UART, 2000/2000 mẫu stress, số chu kỳ đo trên chip khớp mô phỏng.
- Bộ lọc giảm RMSE vị trí 22–43 %, vẫn dự đoán tốt khi mất 15 mẫu đo liên tiếp.

Các điểm cần ưu tiên tiếp theo không nằm ở độ đúng của lõi trong điều kiện hiện tại. Chúng nằm ở **độ bền giao thức và kiểm tra đầu vào** (R-01, R-02), **giả định ngầm $S$ chéo** khi mở rộng mô hình (R-03), và **hiệu quả diện tích / độ trễ** (R-11, R-12).

---

## Phụ lục A — Thông tin chưa có

| Thông tin | Trạng thái |
|---|---|
| Ảnh waveform mô phỏng | Không có trong project |
| MAE (sai số tuyệt đối trung bình) | Chưa tính; chỉ có RMSE và sai số tuyệt đối max |
| Công suất tiêu thụ (PowerPlay / đo thực) | Chưa đo |
| Chạy board ở tần số > 50 MHz | Chưa đo (chỉ có Fmax từ STA) |
| Timing model Fast 0 °C cho thiết kế `kalman_top` | Có trong `.sta.rpt` nhưng không trích trong tài liệu này |
| So sánh chạy dài (> 120 mẫu) với float64 | Chưa có |
| Kiểm chứng với dữ liệu camera thật (detection thật) | Chưa có; toàn bộ dữ liệu là quỹ đạo tổng hợp |
| Tài nguyên theo đơn vị ALM / LUT6 | Không áp dụng (Cyclone IV dùng LE với LUT 4 đầu vào) |

## Phụ lục B — Nguồn bằng chứng

| Kết quả | File |
|---|---|
| TC-02..06 (26/10/2026) | [transcript](../results/v1/modelsim_transcript.txt) |
| TC-01, TC-02..07 (chạy lại 23/11/2026, RTL hiện tại) | Log ModelSim của phiên review (không lưu vào project) |
| Vector + đầu ra mô phỏng | `tb/vectors/<tc>_meas.hex`, `_exp.hex`, `_hw.txt`, `fp_vectors.hex` |
| Tài nguyên, timing | `fpga/de2i150/uart_top/output_files/kalman_de2i_150.fit.summary`, `.fit.summary`, `.sta.rpt`, `.sta.summary` |
| Đo trên board qua JTAG | `../results/v1/board_jtag/report_kf.txt` (ngoài project lõi) |
| Đo trên board qua UART | `../results/v1/board_uart/report_uart.md`, `roundtrip_breakdown.png` (ngoài project lõi) |
| Đồ thị quỹ đạo mô phỏng | `results/<tc>_hw.png` |
