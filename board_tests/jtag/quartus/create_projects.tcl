# ============================================================================
# create_projects.tcl — Tạo 2 project Quartus II 13.0:
#     quartus/io_test/  : board_io_test_top  (test LED, SW, KEY, HEX, clock, JTAG)
#     quartus/kf_jtag/  : kf_jtag_top        (lõi Kalman gốc + JTAG + tự kiểm tra)
#   Chạy:  quartus_sh -t create_projects.tcl        (trong thư mục quartus/)
#   RTL lõi Kalman được THAM CHIẾU (chỉ đọc) từ <gốc repo>/rtl/core — không sao chép.
# ============================================================================
set here [file dirname [file normalize [info script]]]
set kf_core [file normalize [file join $here .. .. .. rtl core]]
if {![file exists [file join $kf_core kalman_core.v]]} {
    error "Khong tim thay RTL loi Kalman o $kf_core"
}

proc make_project {dir name top files extra} {
    file mkdir $dir
    cd $dir
    if {[project_exists $name]} { project_open $name -force } else { project_new $name }
    # xóa danh sách file cũ (nếu tạo lại)
    foreach_in_collection a [get_all_global_assignments -name VERILOG_FILE] {
        set_global_assignment -name VERILOG_FILE [lindex $a 2] -remove
    }
    set_global_assignment -name FAMILY "Cyclone IV GX"
    set_global_assignment -name DEVICE EP4CGX150DF31C7
    set_global_assignment -name TOP_LEVEL_ENTITY $top
    set_global_assignment -name PROJECT_OUTPUT_DIRECTORY output_files
    set_global_assignment -name SDC_FILE ../jtag_test.sdc
    set_global_assignment -name RESERVE_ALL_UNUSED_PINS_WEAK_PULLUP "AS INPUT TRI-STATED"
    set_global_assignment -name STRATIX_DEVICE_IO_STANDARD "2.5 V"
    foreach f $files { set_global_assignment -name VERILOG_FILE $f }
    foreach {k v} $extra { set_global_assignment -name $k $v }
    source [file join $::here de2i150_pins.tcl]
    export_assignments
    project_close
    puts "Da tao project $dir/$name.qpf"
}

# Đường dẫn TƯƠNG ĐỐI so với thư mục project (quartus/<project>/), để .qsf dùng được trên máy khác
set rtl ../../rtl
set kf_core_rel ../../../../rtl/core

make_project [file join $here io_test] io_test board_io_test_top \
    [list $rtl/hex7seg.v $rtl/board_io_test_top.v] {}

set kf_files [list]
foreach f {fp32_mul.v fp32_add.v fp32_div.v mat_mul.v mat_add.v positional_transform.v kalman_core.v} {
    lappend kf_files $kf_core_rel/$f
}
lappend kf_files $rtl/hex7seg.v $rtl/kf_jtag_top.v

# cùng thiết lập tối ưu như project KF (đã đạt timing 50 MHz)
make_project [file join $here kf_jtag] kf_jtag kf_jtag_top $kf_files {
    CYCLONEII_OPTIMIZATION_TECHNIQUE SPEED
    PHYSICAL_SYNTHESIS_COMBO_LOGIC ON
    PHYSICAL_SYNTHESIS_REGISTER_RETIMING ON
}
