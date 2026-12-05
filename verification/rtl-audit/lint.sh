#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../../kalman_2d_fpga" || exit 1
project=$PWD
audit="$project/../verification/rtl-audit"
jtag=../jtag_board_test
rom="$project/$jtag/quartus/kf_jtag"
jtag_files=("$jtag/rtl/kf_jtag_top.v" "$jtag/rtl/hex7seg.v" "$jtag/sim/altsource_probe_stub.v")
status=0
run() {
    local log=$1
    shift
    { printf 'cwd=%s\n' "$PWD"; printf '$'; printf ' %q' "$@"; printf '\n'; "$@"; } > "$audit/$log" 2>&1
    local result=$?
    printf 'exit=%s\n' "$result" >> "$audit/$log"
    printf '%s exit=%s\n' "$log" "$result"
    if ((result != 0)); then status=1; fi
}
run lint-core.log verilator --lint-only -Wall --top-module kalman_core rtl/core/*.v
run lint-uart.log verilator --lint-only -Wall --top-module kalman_top rtl/core/*.v rtl/comm/*.v rtl/top/kalman_top.v
run lint-jtag.log verilator --lint-only -Wall --top-module kf_jtag_top rtl/core/*.v "${jtag_files[@]}"
run yosys-core.log yosys -p 'read_verilog rtl/core/*.v; synth -top kalman_core -run begin:fine; check -assert; stat'
run yosys-uart.log yosys -p 'read_verilog rtl/core/*.v rtl/comm/*.v rtl/top/kalman_top.v; synth -top kalman_top -run begin:fine; check -assert; stat'
(
    cd "$rom" || exit 1
    run yosys-jtag.log yosys -p "read_verilog $project/rtl/core/*.v ../../rtl/kf_jtag_top.v ../../rtl/hex7seg.v ../../sim/altsource_probe_stub.v; synth -top kf_jtag_top -noabc; check -assert"
    exit "$status"
) || status=1
exit "$status"
