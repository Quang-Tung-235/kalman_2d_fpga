# ModelSim: mô phỏng kf_jtag_top. Chạy trong thư mục fpga/de2i150/jtag_selftest/ (để $readmemh thấy rom_*.hex):
#   vsim -c -do sim/run_sim.do
# Đường dẫn trong rtl/filelists/*.f tính từ gốc repo, nên thêm tiền tố $ROOT.
set ROOT ../../..
set S sim
set files {}
set fh [open $ROOT/rtl/filelists/kalman_core.f r]
foreach l [split [read $fh] "\n"] {
    set l [string trim $l]
    if {$l ne "" && ![string match "//*" $l]} { lappend files $ROOT/$l }
}
close $fh
if {![file exists $S/work]} { vlib $S/work }
vmap work $S/work
eval vlog -quiet $files ../common/rtl/hex7seg.v rtl/kf_jtag_top.v $S/altsource_probe_stub.v $S/tb_kf_jtag_top.v
vsim -quiet -c work.tb_kf_jtag_top
run -all
quit -f
