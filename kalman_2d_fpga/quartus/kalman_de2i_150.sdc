# ============================================================================
# kalman_de2i_150.sdc — Ràng buộc timing
# ============================================================================
# Clock 50 MHz của board: chu kỳ 20 ns
create_clock -name CLOCK_50 -period 20.000 [get_ports {CLOCK_50}]
derive_clock_uncertainty

# Các chân không đồng bộ với clock (đã qua 2 FF đồng bộ trong RTL) -> không kiểm tra timing
set_false_path -from [get_ports {KEY[0]}]
set_false_path -from [get_ports {UART_RX}]
set_false_path -to   [get_ports {UART_TX}]
set_false_path -to   [get_ports {LEDR[*]}]
