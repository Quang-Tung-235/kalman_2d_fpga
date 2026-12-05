# ============================================================================
# kf_host.tcl — BÀI TEST 2A: PC gửi từng mẫu đo cho lõi Kalman trên chip qua JTAG
#   quartus_stp -t kf_host.tcl <job.txt> <out.txt>
#     job.txt : mỗi dòng "rst zx zy"  (rst = 1 -> reset lõi trước mẫu này; zx, zy hex FP32)
#     out.txt : mỗi dòng "x vx y vy lat cycles rt_us"
#       lat    = số chu kỳ start -> done đo bằng phần cứng (cùng định nghĩa với testbench)
#       cycles = thanh ghi 'cycles' bên trong kalman_core
#       rt_us  = thời gian 1 vòng PC -> FPGA -> PC qua JTAG (chủ yếu là độ trễ USB-Blaster)
# ============================================================================
source [file join [file dirname [file normalize [info script]]] issp_lib.tcl]

lassign [issp_args] jobfile outfile
if {$outfile eq ""} { puts "Cach dung: quartus_stp -t kf_host.tcl job.txt out.txt"; exit 2 }

set jobs [list]
set fi [open $jobfile r]
while {[gets $fi line] >= 0} { if {[llength $line] >= 3} { lappend jobs $line } }
close $fi

proc status {} {
    set h [issp_read KFIN]
    return [list [hval $h 0 4] [hval $h 16 4] [hval $h 32 4] [hfield $h 56 2]]
}

if {[catch {
    issp_open
    issp_need {KFIN KFCT KFOU}
    lassign [status] dc - - magic
    if {$magic ne "C5"} { error "Ma nhan dang = $magic (can C5) -> FPGA chua nap kf_jtag.sof" }

    set fo [open $outfile w]
    set tog 0
    set n 0
    set nerr 0
    foreach j $jobs {
        lassign $j rst zx zy
        if {$rst} {
            issp_write KFCT 2                         ; # soft_rst = 1 : x̂ = 0, P = 100·I
            issp_write KFIN "0[string repeat 0 16]"   ; # đưa bit start về 0 khi lõi đang reset
            set tog 0
            issp_write KFCT 0
            lassign [status] dc - - -
        }
        set tog [expr {$tog ^ 1}]
        set want [expr {($dc + 1) & 0xFFFF}]
        set t0 [clock microseconds]
        issp_write KFIN [format "%d%s%s" $tog [string toupper $zy] [string toupper $zx]]
        set ok 0
        for {set p 0} {$p < 50} {incr p} {
            lassign [status] dc lat cyc -
            if {$dc == $want} { set ok 1; break }
        }
        if {!$ok} { error "Mau $n: loi khong bao 'done' (done_cnt=$dc, can $want)" }
        set o [issp_read KFOU]
        set rt [expr {[clock microseconds] - $t0}]
        set x  [string tolower [string range $o 24 31]]
        set vx [string tolower [string range $o 16 23]]
        set y  [string tolower [string range $o 8 15]]
        set vy [string tolower [string range $o 0 7]]
        puts $fo "$x $vx $y $vy $lat $cyc $rt"
        incr n
        if {$n % 40 == 0} { puts "  ... $n/[llength $jobs] mau"; flush stdout }
    }
    close $fo
} err]} {
    issp_close
    puts "LOI: $err"
    exit 1
}
issp_close
puts "Xong $n mau -> $outfile"
exit 0
