# quartus_stp -t diag.tcl clear | read | tx <chan> | txoff
source [file join [file dirname [file normalize [info script]]] .. .. jtag_board_test tcl issp_lib.tcl]
set a [issp_args]
set cmd [lindex $a 0]
if {[catch {
    issp_open
    issp_need {UDG0}
    switch -- $cmd {
        clear { issp_write UDG0 01; after 50; issp_write UDG0 00 }
        tx    { set p [lindex $a 1]; issp_write UDG0 [format %02X [expr {0x80 | ($p << 1)}]] }
        txoff { issp_write UDG0 00 }
        read  {
            set h [issp_read UDG0]
            puts "RESULT seen=[hfield $h 0 9] level=[hfield $h 36 9] c0=[hval $h 72 4] c1=[hval $h 88 4]"
        }
    }
} err]} { issp_close; puts "LOI: $err"; exit 1 }
issp_close
exit 0
