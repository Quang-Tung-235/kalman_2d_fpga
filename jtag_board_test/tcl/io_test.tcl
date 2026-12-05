# ============================================================================
# io_test.tcl — BÀI TEST 1 (chạy với board đã nạp io_test.sof)
#   quartus_stp -t io_test.tcl [so_giay_test_nut=40] [bo_qua_hien_thi=0] [file_ket_qua]
#
#   1. Đọc SW/KEY qua JTAG
#   2. Đo tần số CLOCK_50 bằng bộ đếm Gray trong FPGA + đồng hồ PC
#   3. PC điều khiển LEDR, LEDG, HEX (người dùng nhìn board để xác nhận)
#   4. Người dùng gạt hết SW và nhấn từng KEY; PC ghi nhận cái nào hoạt động
# ============================================================================
source [file join [file dirname [file normalize [info script]]] issp_lib.tcl]

set args [issp_args]
set in_sec  [expr {[llength $args] > 0 ? [lindex $args 0] : 40}]
set no_vis  [expr {[llength $args] > 1 ? [lindex $args 1] : 0}]
set outfile [expr {[llength $args] > 2 ? [lindex $args 2] : ""}]

proc gray2bin {g} {
    set b $g
    set s [expr {$g >> 1}]
    while {$s} { set b [expr {$b ^ $s}]; set s [expr {$s >> 1}] }
    return $b
}
proc rd_io {} {
    set v [expr "0x[issp_read IOT0]"]
    return [list [expr {$v & 0x3FFFF}] [expr {($v >> 18) & 0xF}] [gray2bin [expr {($v >> 24) & 0xFFFFFFFF}]]]
}
# ghi đè: ledr 18 bit, ledg 9 bit, hex = chuỗi 8 ký tự hex (HEX7..HEX0)
proc wr_io {led_ov ledr ledg hex_ov hex} {
    set lo [expr {($hex_ov << 28) | ($led_ov << 27) | (($ledg & 0x1FF) << 18) | ($ledr & 0x3FFFF)}]
    issp_write IOT0 "${hex}[format %08X $lo]"
}
proc bits {v n} {
    set s ""
    for {set i [expr {$n - 1}]} {$i >= 0} {incr i -1} { append s [expr {($v >> $i) & 1}] }
    return $s
}

set report [list]
proc rep {s} { lappend ::report $s; puts $s; flush stdout }

if {[catch {
    issp_open
    issp_need {IOT0}

    # ---------- 1. đọc SW / KEY ----------
    lassign [rd_io] sw key cnt
    rep "\[1\] SW\[17:0\] = [bits $sw 18]   KEY\[3:0\] = [bits $key 4] (1 = nha)"

    # ---------- 2. tần số clock ----------
    set t0a [clock microseconds]; lassign [rd_io] - - c0; set t0b [clock microseconds]
    after 3000
    set t1a [clock microseconds]; lassign [rd_io] - - c1; set t1b [clock microseconds]
    set dt [expr {(($t1a + $t1b) - ($t0a + $t0b)) / 2.0 * 1e-6}]
    set dc [expr {($c1 - $c0) & 0xFFFFFFFF}]
    set f  [expr {$dc / $dt / 1e6}]
    set err [expr {abs($f - 50.0) / 50.0 * 100.0}]
    set jt  [expr {(($t0b - $t0a) + ($t1b - $t1a)) / 2.0 / 1000.0}]
    rep [format "\[2\] CLOCK_50 do duoc = %.3f MHz (sai lech %.2f%%, 1 lan doc JTAG ~%.1f ms) -> %s" \
            $f $err $jt [expr {$err < 1.0 ? "DAT" : "KIEM TRA LAI"}]]

    # ---------- 3. LED / HEX do PC điều khiển ----------
    if {!$no_vis} {
        puts "\n\[3\] NHIN BOARD: PC dang dieu khien LED va HEX..."; flush stdout
        puts "    a) Tat ca LED do + xanh sang, 8 HEX hien 88888888 (3 s)"; flush stdout
        wr_io 1 0x3FFFF 0x1FF 1 88888888; after 3000
        puts "    b) LED do chay 0 -> 17, LED xanh chay 0 -> 8"; flush stdout
        for {set i 0} {$i < 18} {incr i} { wr_io 1 [expr {1 << $i}] 0 1 00000000; after 120 }
        for {set i 0} {$i < 9}  {incr i} { wr_io 1 0 [expr {1 << $i}] 1 00000000; after 150 }
        puts "    c) HEX dem 0..F tren ca 8 so"; flush stdout
        foreach d {0 1 2 3 4 5 6 7 8 9 A B C D E F} { wr_io 1 0 0 1 [string repeat $d 8]; after 250 }
        puts "    d) HEX7..HEX0 = 01234567 roi 89ABCDEF (kiem tra thu tu tung so)"; flush stdout
        wr_io 1 0 0 1 01234567; after 2000
        wr_io 1 0 0 1 89ABCDEF; after 2000
        wr_io 0 0 0 0 00000000
        rep "\[3\] Da chay xong mau LED/HEX (xac nhan bang mat)"
    }

    # ---------- 4. kiểm tra SW / KEY ----------
    puts "\n\[4\] Trong $in_sec s: GAT LEN-XUONG tung SW0..SW17 va NHAN tung KEY0..KEY3"
    puts "    (board dang o che do tu chay: LEDR = SW, LEDG\[3:0\] = KEY dang nhan)"
    flush stdout
    set sw0 [expr {$sw ^ 0x3FFFF}]; set sw1 $sw          ; # đã thấy ở mức 0 / mức 1
    set kp 0
    set prev_sw $sw; set prev_key $key
    set tend [expr {[clock milliseconds] + $in_sec * 1000}]
    while {[clock milliseconds] < $tend} {
        lassign [rd_io] s k -
        set sw0 [expr {$sw0 | ($s ^ 0x3FFFF)}]
        set sw1 [expr {$sw1 | $s}]
        set kp  [expr {$kp | ($k ^ 0xF)}]
        set done_sw [expr {$sw0 & $sw1}]
        if {$s != $prev_sw || $k != $prev_key} {
            puts [format "    SW=%s KEY=%s | SW da gat: %2d/18 | KEY da nhan: %s" \
                    [bits $s 18] [bits $k 4] [llength [regexp -all -inline 1 [bits $done_sw 18]]] [bits $kp 4]]
            flush stdout
            set prev_sw $s; set prev_key $k
        }
        if {$done_sw == 0x3FFFF && $kp == 0xF} break
        after 30
    }
    set done_sw [expr {$sw0 & $sw1}]
    set miss_sw [list]; set miss_k [list]
    for {set i 0} {$i < 18} {incr i} { if {!(($done_sw >> $i) & 1)} { lappend miss_sw SW$i } }
    for {set i 0} {$i < 4}  {incr i} { if {!(($kp >> $i) & 1)}      { lappend miss_k KEY$i } }
    rep "\[4\] SW gat ca 2 chieu: [expr {18 - [llength $miss_sw]}]/18 [expr {[llength $miss_sw] ? "(chua: $miss_sw)" : ""}]"
    rep "\[4\] KEY da nhan     : [expr {4 - [llength $miss_k]}]/4 [expr {[llength $miss_k] ? "(chua: $miss_k)" : ""}]"
} err]} {
    issp_close
    puts "LOI: $err"
    exit 1
}
issp_close
if {$outfile ne ""} {
    set fo [open $outfile w]; puts $fo [join $report "\n"]; close $fo
}
exit 0
