# Chạy từ thư mục quartus/kf_jtag:  vsim -c -do ../../sim/run_sim.do
set KF ../../../kalman_2d_fpga/rtl/core
set R  ../../rtl
set S  ../../sim
if {![file exists $S/work]} { vlib $S/work }
vmap work $S/work
vlog -quiet $KF/fp32_mul.v $KF/fp32_add.v $KF/fp32_div.v $KF/mat_mul.v $KF/mat_add.v \
     $KF/positional_transform.v $KF/kalman_core.v \
     $R/hex7seg.v $R/kf_jtag_top.v $S/altsource_probe_stub.v $S/tb_kf_jtag_top.v
vsim -quiet -c work.tb_kf_jtag_top
run -all
quit -f
