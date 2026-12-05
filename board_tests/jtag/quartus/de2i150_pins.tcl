# ============================================================================
# de2i150_pins.tcl — Gán chân Terasic DE2i-150 (EP4CGX150DF31C7)
#   Theo golden-top của DE2i-150; CLOCK_50 / KEY[0] / LEDR trùng với project KF.
#   Dùng trong quartus_sh khi đã mở project:  source de2i150_pins.tcl
# ============================================================================
set_location_assignment PIN_AJ16 -to CLOCK_50
set_instance_assignment -name IO_STANDARD "3.3-V LVTTL" -to CLOCK_50

set pins_key  {AA26 AE25 AF30 AE26}
set pins_sw   {V28 U30 V21 C2 AB30 U21 T28 R30 P30 R29 R26 N26 M26 N25 J26 K25 C30 H25}
set pins_ledr {T23 T24 V27 W25 T21 T26 R25 T27 P25 R24 P21 N24 N21 M25 K24 L25 M21 M22}
set pins_ledg {AA25 AB25 F27 F26 W26 Y22 Y25 AA22 J25}
set pins_hex(0) {E15 E12 G11 F11 F16 D16 F14}
set pins_hex(1) {G14 B13 G13 F12 G12 J9 G10}
set pins_hex(2) {G8 G7 F7 AG30 F6 F4 F10}
set pins_hex(3) {D10 D7 E6 E4 E3 D5 D4}
set pins_hex(4) {A14 A13 C7 C6 C5 C4 C3}
set pins_hex(5) {D3 A10 A9 A7 A6 A11 B6}
set pins_hex(6) {B9 B10 C8 C9 D8 D9 E9}
set pins_hex(7) {E10 F8 F9 C10 C11 C12 D12}

proc _assign_bus {name pins} {
    set i 0
    foreach p $pins {
        set_location_assignment PIN_$p -to "${name}\[$i\]"
        set_instance_assignment -name IO_STANDARD "2.5 V" -to "${name}\[$i\]"
        incr i
    }
}
_assign_bus KEY  $pins_key
_assign_bus SW   $pins_sw
_assign_bus LEDR $pins_ledr
_assign_bus LEDG $pins_ledg
for {set h 0} {$h < 8} {incr h} { _assign_bus HEX$h $pins_hex($h) }
