#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../.." || exit 1
project=$PWD
audit="$project/verification/rtl-audit"
jtag=fpga/de2i150
rom="$project/$jtag/jtag_selftest"
jtag_files=("$jtag/jtag_selftest/rtl/kf_jtag_top.v" "$jtag/common/rtl/hex7seg.v" "$jtag/jtag_selftest/sim/altsource_probe_stub.v")
core=$(grep -v "^//" rtl/filelists/kalman_core.f | tr "\n" " ")
uart=$(grep -v "^//" rtl/filelists/uart.f | tr "\n" " ")
top=fpga/de2i150/uart_top/rtl/kalman_top.v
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
run lint-core.log verilator --lint-only -Wall --top-module kalman_core $core
run lint-uart.log verilator --lint-only -Wall --top-module kalman_top $core $uart $top
run lint-jtag.log verilator --lint-only -Wall --top-module kf_jtag_top $core "${jtag_files[@]}"
run yosys-core.log yosys -p "read_verilog $core; synth -top kalman_core -run begin:fine; check -assert; stat"
run yosys-uart.log yosys -p "read_verilog $core $uart $top; synth -top kalman_top -run begin:fine; check -assert; stat"
(
    cd "$rom" || exit 1
    run yosys-jtag.log yosys -p "read_verilog $(for f in $core; do printf '%s ' "$project/$f"; done) rtl/kf_jtag_top.v ../common/rtl/hex7seg.v sim/altsource_probe_stub.v; synth -top kf_jtag_top -noabc; check -assert"
    exit "$status"
) || status=1
exit "$status"
