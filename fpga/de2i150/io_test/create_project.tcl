# Tạo project io_test (test LED, SW, KEY, HEX, clock, JTAG của DE2i-150).
#   Chạy trong thư mục này:  quartus_sh -t create_project.tcl
set here [file dirname [file normalize [info script]]]
source [file join $here .. common project_lib.tcl]
make_project $here io_test board_io_test_top \
    [list ../common/rtl/hex7seg.v rtl/board_io_test_top.v] {}
