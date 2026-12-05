# ============================================================================
# kf_selftest.tcl — BÀI TEST 2B: kích FSM tự kiểm tra trên chip (ROM 400 mẫu), đọc thống kê
#   quartus_stp -t kf_selftest.tcl <out.txt>
#   (tương đương nhấn KEY1 trên board; kết quả cũng hiện trên HEX/LED)
# ============================================================================
source [file join [file dirname [file normalize [info script]]] issp_lib.tcl]

set outfile [lindex [issp_args] 0]

if {[catch {
    issp_open
    issp_need {KFIN KFCT KFOU}
    set h [issp_read KFIN]
    if {[hfield $h 56 2] ne "C5"} { error "FPGA chua nap kf_jtag.sof" }
    set dc0 [hval $h 0 4]

    issp_write KFCT 0
    issp_write KFCT 1                     ; # cạnh lên st_go -> bắt đầu tự kiểm tra
    set ok 0
    for {set p 0} {$p < 200} {incr p} {
        set h  [issp_read KFIN]
        set fl [hval $h 52 1]             ; # {0, pass, have, running}
        set s  [issp_read KFCT]
        set nd [hval $s 0 4]
        if {!($fl & 1) && ($fl & 2) && $nd > 0 && (([hval $h 0 4] - $dc0) & 0xFFFF) == $nd} { set ok 1; break }
        after 20
    }
    issp_write KFCT 0
    if {!$ok} { error "Tu kiem tra khong ket thuc (co=$fl, n_done=$nd)" }

    set r [list \
        n_done    [hval $s 0 4] \
        n_match   [hval $s 16 4] \
        n_latok   [hval $s 32 4] \
        lat_min   [hval $s 48 4] \
        lat_max   [hval $s 64 4] \
        first_bad [hval $s 80 4] \
        total_clk [hval $s 96 8] \
        pass      [expr {($fl >> 2) & 1}] \
        last_lat  [hval $h 16 4] ]
    foreach {k v} $r { puts [format "  %-10s = %s" $k $v] }
    if {$outfile ne ""} {
        set fo [open $outfile w]
        foreach {k v} $r { puts $fo "$k $v" }
        close $fo
    }
} err]} {
    issp_close
    puts "LOI: $err"
    exit 1
}
issp_close
exit 0
