#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../kalman_2d_fpga"
audit=../verification/rtl-fix-0003
previous=../verification/rtl-audit
jtag=../jtag_board_test
set -x
for scope in core uart jtag; do
    files=(rtl/core/*.v)
    case "$scope" in
        core) top=kalman_core ;;
        uart) top=kalman_top; files+=(rtl/comm/*.v rtl/top/kalman_top.v) ;;
        jtag) top=kf_jtag_top; files+=("$jtag/rtl/kf_jtag_top.v" "$jtag/rtl/hex7seg.v"
                                     "$jtag/sim/altsource_probe_stub.v") ;;
    esac
    lint_status=0
    verilator --lint-only -Wall --top-module "$top" "${files[@]}" > "$audit/lint-$scope.log" 2>&1 || lint_status=$?
    printf 'Verilator %s exit=%d\n' "$scope" "$lint_status"
    diff -u <(sed -nE 's/^(%Warning-[^:]+: .*):[0-9]+:[0-9]+: /\1: /p' "$previous/lint-$scope.log" | sort) \
            <(sed -nE 's/^(%Warning-[^:]+: .*):[0-9]+:[0-9]+: /\1: /p' "$audit/lint-$scope.log" | sort)
    # Distinguish fatal warnings from parser/elaboration errors.
    if rg '^%Error' "$audit/lint-$scope.log" | rg -v '^%Error: Exiting due to [0-9]+ warning\(s\)$'; then
        exit 1
    fi
    rg -c '^%Warning-' "$audit/lint-$scope.log"
done
iverilog -g2001 -Wall -tnull -s kalman_core rtl/core/*.v
yosys -p 'read_verilog rtl/core/*.v; synth -top kalman_core -run begin:fine; check -assert; stat' > "$audit/yosys-core.log" 2>&1
rg 'Found and reported [0-9]+ problems' "$audit/yosys-core.log"
