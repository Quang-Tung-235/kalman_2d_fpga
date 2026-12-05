# ============================================================================
# issp_lib.tcl — Thư viện nhỏ cho In-System Sources & Probes qua USB-Blaster
#   (dùng trong quartus_stp; thông báo không dấu để console Windows hiển thị đúng)
# ============================================================================

proc issp_args {} {
    if {[info exists ::quartus(args)]} { return $::quartus(args) }
    return $::argv
}

# Tìm cáp USB-Blaster + chip EP4CGX150, nạp danh sách instance, mở phiên ISSP
proc issp_open {} {
    set hws [get_hardware_names]
    if {[llength $hws] == 0} {
        error "Khong thay cap JTAG (USB-Blaster). Kiem tra driver / day cap / nguon board."
    }
    set hw [lindex $hws 0]
    foreach h $hws { if {[string match -nocase "*USB-Blaster*" $h]} { set hw $h; break } }
    set dev ""
    foreach d [get_device_names -hardware_name $hw] {
        if {[string match -nocase "*EP4CGX150*" $d]} { set dev $d }
    }
    if {$dev eq ""} {
        error "Khong thay chip EP4CGX150 tren chuoi JTAG cua '$hw': [get_device_names -hardware_name $hw]"
    }
    array unset ::ISSP
    foreach inst [get_insystem_source_probe_instance_info -hardware_name $hw -device_name $dev] {
        set ::ISSP([lindex $inst 3]) [list [lindex $inst 0] [lindex $inst 1] [lindex $inst 2]]
    }
    start_insystem_source_probe -hardware_name $hw -device_name $dev
    puts "JTAG: $hw | $dev"
    puts "ISSP: [array get ::ISSP]"
    flush stdout
}

proc issp_close {} { catch {end_insystem_source_probe} }

proc issp_need {names} {
    foreach n $names {
        if {![info exists ::ISSP($n)]} {
            error "FPGA khong co instance '$n' -> chua nap dung file .sof? (co: [array names ::ISSP])"
        }
    }
}

# Đọc probe -> chuỗi hex đủ độ dài (ký tự đầu = bit cao nhất)
proc issp_read {name} {
    lassign $::ISSP($name) idx sw pw
    set h [string toupper [read_probe_data -instance_index $idx -value_in_hex]]
    set n [expr {($pw + 3) / 4}]
    while {[string length $h] < $n} { set h "0$h" }
    return $h
}

# Ghi source (chuỗi hex, ký tự đầu = bit cao nhất)
proc issp_write {name hex} {
    lassign $::ISSP($name) idx sw pw
    set n [expr {($sw + 3) / 4}]
    while {[string length $hex] < $n} { set hex "0$hex" }
    write_source_data -instance_index $idx -value $hex -value_in_hex
}

# Lấy trường bit [lo + 4*nnib - 1 : lo] (lo chia hết cho 4) từ chuỗi hex probe -> chuỗi hex
proc hfield {h lo nnib} {
    set L [string length $h]
    set a [expr {$L - $lo/4 - $nnib}]
    return [string range $h $a [expr {$a + $nnib - 1}]]
}
proc hval {h lo nnib} { return [expr "0x[hfield $h $lo $nnib]"] }
