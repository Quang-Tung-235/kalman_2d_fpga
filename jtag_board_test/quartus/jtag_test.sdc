# ============================================================================
# jtag_test.sdc — Ràng buộc timing chung cho 2 thiết kế test
# ============================================================================
create_clock -name CLOCK_50 -period 20.000 [get_ports {CLOCK_50}]

# Clock JTAG (USB-Blaster tối đa 6 MHz; khai 10 MHz cho chắc) — miền không đồng bộ với CLOCK_50
if {[get_collection_size [get_ports -nowarn {altera_reserved_tck}]] > 0} {
    create_clock -name altera_reserved_tck -period 100.000 [get_ports {altera_reserved_tck}]
    set_clock_groups -asynchronous -group {altera_reserved_tck} -group {CLOCK_50}
}
derive_clock_uncertainty

# Nút / công tắc / LED / HEX: tín hiệu chậm, đã đồng bộ 2 FF trong RTL
set_false_path -from [get_ports {KEY[*] SW[*]}]
set_false_path -to   [get_ports {LEDR[*] LEDG[*] HEX0[*] HEX1[*] HEX2[*] HEX3[*] HEX4[*] HEX5[*] HEX6[*] HEX7[*]}]
