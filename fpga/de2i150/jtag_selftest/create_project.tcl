# Tạo project kf_jtag: lõi Kalman + ROM vector + In-System Sources & Probes (test qua USB-Blaster).
#   Chạy trong thư mục này:  quartus_sh -t create_project.tcl
#   ROM rom_meas.hex / rom_exp.hex nằm cạnh file này, sinh bằng host/jtag/gen_rom.py.
set here [file dirname [file normalize [info script]]]
source [file join $here .. common project_lib.tcl]
set files [filelist_paths kalman_core]
lappend files ../common/rtl/hex7seg.v rtl/kf_jtag_top.v
# cùng thiết lập tối ưu như project UART (đã đạt timing 50 MHz ở v1)
make_project $here kf_jtag kf_jtag_top $files {
    CYCLONEII_OPTIMIZATION_TECHNIQUE SPEED
    PHYSICAL_SYNTHESIS_COMBO_LOGIC ON
    PHYSICAL_SYNTHESIS_REGISTER_RETIMING ON
}
