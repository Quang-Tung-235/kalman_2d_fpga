#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/kalman_2d_fpga"
cp -a "$root/kalman_2d_fpga/tb" "$root/kalman_2d_fpga/rtl" "$scratch/kalman_2d_fpga/"
cp -a "$root/jtag_board_test" "$scratch/"
cd "$scratch"
export PYTHONDONTWRITEBYTECODE=1
set -x
"$root/.venv/bin/python" jtag_board_test/scripts/gen_rom.py
cd jtag_board_test/quartus/kf_jtag
cmp rom_meas.hex "$root/jtag_board_test/quartus/kf_jtag/rom_meas.hex"
cmp rom_exp.hex "$root/jtag_board_test/quartus/kf_jtag/rom_exp.hex"
iverilog -g2005 -s tb_kf_jtag_top -o "$scratch/kf_jtag.vvp" \
  ../../../kalman_2d_fpga/rtl/core/*.v ../../rtl/hex7seg.v ../../rtl/kf_jtag_top.v \
  ../../sim/altsource_probe_stub.v ../../sim/tb_kf_jtag_top.v
vvp -n "$scratch/kf_jtag.vvp"
