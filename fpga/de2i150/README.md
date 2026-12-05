# fpga/de2i150 — project Quartus cho Terasic DE2i-150

Thiết bị: Cyclone IV GX **EP4CGX150DF31C7**, Quartus II **13.0sp1**, clock 50 MHz (`CLOCK_50`, PIN_AJ16).
RTL dùng chung nằm ở `rtl/` và được lấy theo `rtl/filelists/*.f`. Ở đây chỉ có phần riêng của board:
top-level, gán chân, ràng buộc timing và script tạo project.

| Thư mục | Top-level | Mục đích | Script PC |
|---|---|---|---|
| `uart_top/` | `kalman_top` | Thiết kế chính: lõi Kalman + UART 115200 (GPIO[0]/GPIO[1]) | `host/uart/` |
| `jtag_selftest/` | `kf_jtag_top` | Lõi + ROM 400 mẫu + In-System Sources & Probes (chỉ cần USB-Blaster) | `host/jtag/` |
| `io_test/` | `board_io_test_top` | Kiểm tra LED, HEX, SW, KEY, clock qua JTAG | `host/jtag/` |
| `uart_diag/` | `uart_diag_top` | Chẩn đoán đường dây USB-UART | `host/uart/run_diag.py` |
| `common/` | — | `project_lib.tcl` (hàm tạo project), `de2i150_pins.tcl` (gán chân), `board_test.sdc`, `rtl/hex7seg.v` | |

## Tạo project, gán chân, biên dịch

```powershell
cd fpga\de2i150\uart_top            # hoặc jtag_selftest, io_test, uart_diag
quartus_sh -t create_project.tcl    # thiết bị, file nguồn, chân, SDC, tùy chọn tối ưu -> .qpf/.qsf
quartus_sh --flow compile kalman_de2i_150
```

Hoặc chạy `build_v2.ps1` (thêm `-Jtag` để build cả `kf_jtag`). Script ghi tóm tắt tài nguyên và timing vào
`results\v2\quartus_v2_summary.txt`.

`.qpf/.qsf` được lưu sẵn để mở thẳng trong Quartus GUI. Mọi đường dẫn trong đó tương đối so với thư mục project.
`output_files/`, `db/`, `incremental_db/` là file sinh ra và không lưu trong git.

## Nạp lên kit

```powershell
quartus_pgm -c "USB-Blaster [USB-0]" -m JTAG -o "p;fpga\de2i150\uart_top\output_files\kalman_de2i_150.sof@1"
```

Lệnh này nạp `.sof` vào SRAM của FPGA, cấu hình mất khi tắt nguồn. Repo không ghi flash cấu hình.
Hướng dẫn đầy đủ: [docs/reports/BAO_CAO_V2.md §8](../../docs/reports/BAO_CAO_V2.md).
