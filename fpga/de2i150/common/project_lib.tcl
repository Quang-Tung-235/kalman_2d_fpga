# ============================================================================
# project_lib.tcl — Hàm dùng chung cho các project Quartus II 13.0 trên DE2i-150.
#   source từ create_project.tcl của từng project (uart_top, jtag_selftest, io_test).
#   Mọi đường dẫn ghi vào .qsf là TƯƠNG ĐỐI so với thư mục project, nên clone repo
#   ở thư mục nào (Windows/Linux) cũng build được.
# ============================================================================
set ::common_dir [file dirname [file normalize [info script]]]
set ::repo_root  [file normalize [file join $::common_dir .. .. ..]]
# từ thư mục project fpga/de2i150/<project>/ về gốc repo
set ::to_repo    ../../..

# Đọc rtl/filelists/<name>.f (nguồn duy nhất của danh sách file RTL), trả danh sách đường dẫn
# tương đối so với thư mục project.
proc filelist_paths {name} {
    set f [file join $::repo_root rtl filelists $name.f]
    set fh [open $f r]
    set text [read $fh]
    close $fh
    set out {}
    foreach line [split $text "\n"] {
        set l [string trim $line]
        if {$l eq "" || [string match "//*" $l] || [string match "#*" $l]} { continue }
        if {![file exists [file join $::repo_root $l]]} { error "filelist $name.f: thiếu file $l" }
        lappend out "$::to_repo/$l"
    }
    return $out
}

# Tạo/cập nhật project test (io_test, kf_jtag): thiết bị, file nguồn, SDC chung, gán chân chung.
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
    set_global_assignment -name SDC_FILE ../common/board_test.sdc
    set_global_assignment -name RESERVE_ALL_UNUSED_PINS_WEAK_PULLUP "AS INPUT TRI-STATED"
    set_global_assignment -name STRATIX_DEVICE_IO_STANDARD "2.5 V"
    foreach f $files { set_global_assignment -name VERILOG_FILE $f }
    foreach {k v} $extra { set_global_assignment -name $k $v }
    source [file join $::common_dir de2i150_pins.tcl]
    export_assignments
    project_close
    puts "Da tao project $dir/$name.qpf"
}
