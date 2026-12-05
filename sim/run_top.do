# ModelSim: toàn hệ thống qua UART (chậm: ~43 ms thời gian mô phỏng).  Từ thư mục gốc:
#   vsim -c -do sim/run_top.do        (bỏ -c để mở GUI xem sóng)
vlib work
vlog -f rtl/filelists/kalman_core.f -f rtl/filelists/uart.f fpga/de2i150/uart_top/rtl/kalman_top.v tb/system/tb_kalman_top.v
vsim -c -onfinish stop work.tb_kalman_top +MEAS=tb/vectors/tc07_uart_meas.hex +EXP=tb/vectors/tc07_uart_exp.hex +N=16
run -all
quit -f
