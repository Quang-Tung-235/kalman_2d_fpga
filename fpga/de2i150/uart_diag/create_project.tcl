# quartus_sh -t create_project.tcl   (trong thư mục fpga/de2i150/uart_diag/) -> project uart_diag
set here [file dirname [file normalize [info script]]]
cd $here
if {[project_exists uart_diag]} { project_open uart_diag -force } else { project_new uart_diag }
set_global_assignment -name FAMILY "Cyclone IV GX"
set_global_assignment -name DEVICE EP4CGX150DF31C7
set_global_assignment -name TOP_LEVEL_ENTITY uart_diag_top
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY output_files
set_global_assignment -name VERILOG_FILE rtl/uart_diag_top.v
set_global_assignment -name SDC_FILE ../common/board_test.sdc
set_global_assignment -name RESERVE_ALL_UNUSED_PINS_WEAK_PULLUP "AS INPUT TRI-STATED"
set_location_assignment PIN_AJ16 -to CLOCK_50
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to CLOCK_50
# GPIO header JP3 — bảng 3-11 DE2i-150 User Manual
set gp {G16 F17 D18 F18 D19 K21 F19 K22 B21 C21 D22 D21 D23 D24 B28 C25 C26 D28 D25 F20
        E21 F23 G20 F22 G22 G24 G23 A25 A26 A19 A28 A27 B30 AG28 AG26 Y21}
set i 0
foreach p $gp {
    set_location_assignment PIN_$p -to "GPIO\[$i\]"
    set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to "GPIO\[$i\]"
    set_instance_assignment -name WEAK_PULL_UP_RESISTOR ON -to "GPIO\[$i\]"
    incr i
}
set ledr {T23 T24 V27 W25 T21 T26 R25 T27 P25 R24 P21 N24 N21 M25 K24 L25 M21 M22}
set i 0
foreach p $ledr {
    set_location_assignment PIN_$p -to "LEDR\[$i\]"
    set_instance_assignment -name IO_STANDARD "2.5 V" -to "LEDR\[$i\]"
    incr i
}
export_assignments
project_close
