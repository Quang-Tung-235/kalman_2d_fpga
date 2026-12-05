# Tcl mock records file assignments and checks regeneration of pre-existing QSFs.
proc project_exists {name} { file exists $name.qpf }
proc project_new {name args} { set ::project $name; set ::globals [dict create] }
proc project_open {name args} {
    project_new $name
    set handle [open $name.qsf r]
    set text [read $handle]
    close $handle
    # QSF names such as KEY[0] are parsed by Quartus and are not Tcl scripts.
    foreach line [split $text "\n"] {
        if {[regexp {^set_global_assignment -name VERILOG_FILE (.+)$} $line -> value]} {
            set_global_assignment -name VERILOG_FILE [string trim [string trim $value] \"]
        }
    }
}
proc export_assignments {} {}
proc set_location_assignment args {}
proc set_instance_assignment args {}
proc foreach_in_collection {name items body} { uplevel 1 [list foreach $name $items $body] }
proc set_global_assignment {flag key val args} {
    if {$key eq "VERILOG_FILE"} {
        if {[lsearch -exact $args -remove] >= 0} {
            set current [dict get $::globals $key]
            set index [lsearch -exact $current $val]
            if {$index >= 0} {
                dict set ::globals $key [lreplace $current $index $index]
            }
        } else {
            dict lappend ::globals $key $val
        }
    } elseif {$key eq "SDC_FILE" || $key eq "TOP_LEVEL_ENTITY" || $key eq "DEVICE"} {
        dict set ::globals $key $val
    }
}
proc get_all_global_assignments {flag key} {
    set assignments {}
    if {[dict exists $::globals $key]} {
        foreach item [dict get $::globals $key] { lappend assignments [list {} {} $item] }
    }
    return $assignments
}
proc project_close {} {
    puts "CONFIG\t$::project\t[dict get $::globals TOP_LEVEL_ENTITY]\t[dict get $::globals DEVICE]"
    foreach item [dict get $::globals VERILOG_FILE] {
        puts "RTL\t$::project\t[file normalize $item]"
    }
    puts "SDC\t$::project\t[file normalize [dict get $::globals SDC_FILE]]"
}
source [lindex $argv 0]
