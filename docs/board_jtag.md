# Test DE2i-150 chỉ bằng USB-Blaster (không cần mạch USB-UART)

Bộ test JTAG dùng chung RTL với thiết kế chính và không sao chép file nào:
- RTL lõi lấy theo danh sách `rtl/filelists/kalman_core.f` (`rtl/fp32/`, `rtl/kalman/`).
- Vector lấy từ `tb/vectors/<tc>_meas.hex`, `_exp.hex`, `_hw.txt`.

PC nói chuyện với FPGA qua chính cáp USB-Blaster (JTAG), dùng khối *In-System Sources & Probes*
của Quartus. Không cần thêm dây, không cần mạch USB-UART.

## Cấu trúc

```
fpga/de2i150/
├── common/          project_lib.tcl  de2i150_pins.tcl (gán chân)  board_test.sdc  rtl/hex7seg.v
├── io_test/         create_project.tcl  io_test.qpf/.qsf  rtl/board_io_test_top.v
│                    (Quartus sinh output_files/io_test.sof)
└── jtag_selftest/   create_project.tcl  kf_jtag.qpf/.qsf  rom_meas.hex  rom_exp.hex
                     rtl/kf_jtag_top.v  sim/ (testbench + run_sim.do cho ModelSim)
                     (Quartus sinh output_files/kf_jtag.sof)
host/jtag/           run_tests.py  gen_rom.py  common.py
└── tcl/             issp_lib.tcl  io_test.tcl  kf_host.tcl  kf_selftest.tcl   (chạy trong quartus_stp)
results/v2/board_jtag/   kết quả lần chạy mới (kết quả V1 ở results/v1/board_jtag/)
```

## Chạy

```powershell
cd F:\kalman_2d_fpga                              # gốc repo
python host\jtag\run_tests.py check          # 1. driver + chuỗi JTAG có thấy EP4CGX150 không
python host\jtag\run_tests.py build all      # 2. tạo ROM + tạo project + biên dịch 2 file .sof
python host\jtag\run_tests.py io             # 3. test phần cứng board (LED, HEX, SW, KEY, clock)
python host\jtag\run_tests.py kf             # 4. test lõi Kalman: 400 mẫu qua JTAG + tự kiểm tra
python host\jtag\run_tests.py all            #    = check + io + kf
```

### Bài test 1 — phần cứng board (`io_test.sof`)
| Bước | Nội dung | Cách xác nhận |
|---|---|---|
| [1] | Đọc SW[17:0], KEY[3:0] qua JTAG | in ra màn hình |
| [2] | Đo tần số CLOCK_50 (bộ đếm Gray 32 bit trên chip + đồng hồ PC, 3 s) | tự động, sai lệch < 1 % |
| [3] | PC bật tất cả LED, chạy đèn LEDR 0→17, LEDG 0→8, HEX đếm 0..F, `01234567`, `89ABCDEF` | **nhìn board** |
| [4] | Gạt lên-xuống 18 SW, nhấn 4 KEY trong 40 s (`--sec N` để đổi) | tự động đếm SW/KEY đã hoạt động |

Không có PC thì sau khi nạp `io_test.sof`, board vẫn tự chạy: LEDR = SW, LEDG[3:0] = KEY đang nhấn,
HEX7-6 đếm giây (đúng 1 s/lần ⇒ clock đúng), HEX5-4 = số lần nhấn KEY, HEX3-0 = SW[15:0] (hex).

### Bài test 2 — lõi Kalman (`kf_jtag.sof`)
- **2A, PC điều khiển từng mẫu** (thay `board_run.py`): PC ghi z = (X, Y) đúng từng bit như
  `<tc>_meas.hex` → lõi chạy → PC đọc x̂, vx, ŷ, vy và **số chu kỳ đo bằng phần cứng**
  (start → done, cùng định nghĩa `ncyc` trong `tb_kalman_core.v`). Lõi được reset đầu mỗi kịch bản.
  So với `_exp.hex` (mô hình FP32) và `_hw.txt` (mô phỏng RTL), kỳ vọng **400/400 bit-exact**.
  ROM v2 gồm 378 mẫu cập nhật (**131 chu kỳ**) và 15 mẫu mất đo sau khi có track (**56 chu kỳ**).
  Hai mẫu bị gate mất **102 chu kỳ**. Năm mẫu khởi tạo mất **2 chu kỳ**.
- **2B, tự kiểm tra trên chip**: 400 mẫu + kết quả kỳ vọng nằm sẵn trong ROM, FSM chạy liên tục
  ở 50 MHz, so từng bit. Kích bằng lệnh JTAG hoặc **nhấn KEY1** (không cần PC).
  Mô phỏng Icarus đạt **400/400** và hiển thị `400P 131` trên HEX.
  Số 400 là số mẫu khớp, P báo đạt (F báo lỗi) và 131 là số chu kỳ lần lọc cuối.
  SW0 = 1: HEX hiện tổng số clock cả lần chạy (hex) · SW1 = 1: số lần lọc đã chạy.
  LEDG0 = đang chạy, LEDG1 = ĐẠT, LEDG2 = LỖI · KEY0 = reset.
  `LEDG[3]` và bit 55 của probe `KFIN` báo `gated`. `LEDG[4]` báo `trk`.

Thời gian vòng PC → FPGA → PC qua JTAG (vài chục ms) chủ yếu do USB-Blaster.
Độ trễ cập nhật của lõi v2 ở 50 MHz là **2,62 µs** (131 × 20 ns).
Để tổng hợp báo cáo tài nguyên và timing cho cả UART và `kf_jtag`, chạy
[build_v2.ps1](../fpga/de2i150/build_v2.ps1) với tùy chọn `-Jtag`.

## Sửa driver USB-Blaster (Windows 11 báo Code 39)

Máy này có driver USB-Blaster **v2.4.16 (2013)** đi kèm Quartus 13.0. Windows 11 chặn nó
(Code Integrity: *"Microsoft Windows Cross Certificates for Code Integrity Exceptions Policy"*),
nên Device Manager hiện dấu ⚠ và `jtagconfig` báo *No JTAG hardware available*.

**Cách 1 — cài driver mới (khuyên dùng, lâu dài):**
1. Tải **Quartus Prime Programmer and Tools** (miễn phí, bản Lite/Standard mới) từ Intel FPGA Download Center, cài đặt.
2. Device Manager → *Altera USB-Blaster* (dấu ⚠) → *Update driver* → *Browse my computer* →
   chọn thư mục `<thư mục cài>\qprogrammer\drivers\usb-blaster` (tick *Include subfolders*).
3. Rút/cắm lại cáp, chạy `python host\jtag\run_tests.py check`.
   Quartus 13.0 vẫn dùng bình thường với driver mới (biên dịch, quartus_pgm, quartus_stp).

**Cách 2 — tạm thời, chỉ thử khi chưa làm được cách 1 (không chắc vượt qua được chính sách
mới của Windows; mất tác dụng sau lần khởi động lại):**
Settings → System → Recovery → *Advanced startup* → Troubleshoot → Advanced options →
Startup Settings → Restart → nhấn **7** (*Disable driver signature enforcement*).
Sau đó rút/cắm lại USB-Blaster rồi chạy `check`.
