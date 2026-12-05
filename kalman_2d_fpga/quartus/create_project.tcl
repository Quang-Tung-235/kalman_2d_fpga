# ============================================================================
# create_project.tcl — Tạo project Quartus cho DE2i-150 (Cyclone IV GX EP4CGX150DF31C7)
#   Chạy trong thư mục quartus/:   quartus_sh -t create_project.tcl
#   Hoặc trong GUI: Tools > Tcl Scripts... > chọn file này > Run
# Chân lấy từ DE2i-150 FPGA User Manual (Terasic), bảng 3-3, 3-4, 3-6, 3-11.
# ============================================================================
project_new kalman_de2i_150 -overwrite

# ---- thiết bị và top-level ----
set_global_assignment -name FAMILY "Cyclone IV GX"
set_global_assignment -name DEVICE EP4CGX150DF31C7
set_global_assignment -name TOP_LEVEL_ENTITY kalman_top
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY output_files

# ---- file nguồn ----
foreach f {
    ../rtl/core/fp32_mul.v
    ../rtl/core/fp32_add.v
    ../rtl/core/fp32_div.v
    ../rtl/core/mat_mul.v
    ../rtl/core/mat_add.v
    ../rtl/core/positional_transform.v
    ../rtl/core/kalman_core.v
    ../rtl/comm/uart_rx.v
    ../rtl/comm/uart_tx.v
    ../rtl/comm/packet_parser.v
    ../rtl/comm/packet_builder.v
    ../rtl/top/kalman_top.v
} { set_global_assignment -name VERILOG_FILE $f }
set_global_assignment -name SDC_FILE kalman_de2i_150.sdc

# ---- gán chân ----
set_location_assignment PIN_AJ16 -to CLOCK_50
set_location_assignment PIN_AA26 -to {KEY[0]}
set_location_assignment PIN_G16  -to UART_RX   ;# GPIO[0]
set_location_assignment PIN_F17  -to UART_TX   ;# GPIO[1]

set ledr_pins {T23 T24 V27 W25 T21 T26 R25 T27 P25 R24 P21 N24 N21 M25 K24 L25 M21 M22}
for {set i 0} {$i < 18} {incr i} {
    set_location_assignment PIN_[lindex $ledr_pins $i] -to LEDR\[$i\]
}

# ---- chuẩn điện áp I/O (theo manual: clock, GPIO 3,3 V; KEY, LED 2,5 V) ----
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to CLOCK_50
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to UART_RX
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to UART_TX
set_instance_assignment -name IO_STANDARD "2.5 V"       -to {KEY[0]}
for {set i 0} {$i < 18} {incr i} {
    set_instance_assignment -name IO_STANDARD "2.5 V" -to LEDR\[$i\]
}

# ---- tối ưu tốc độ ----
#   (OPTIMIZATION_MODE chỉ có từ Quartus 15+, nên dùng các assignment có cả ở Quartus II 13.x)
set_global_assignment -name CYCLONEII_OPTIMIZATION_TECHNIQUE SPEED
set_global_assignment -name PHYSICAL_SYNTHESIS_COMBO_LOGIC ON
set_global_assignment -name PHYSICAL_SYNTHESIS_REGISTER_RETIMING ON

project_close
