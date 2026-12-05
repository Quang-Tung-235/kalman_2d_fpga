#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cp -a "$root/kalman_2d_fpga" "$scratch/"
cd "$scratch"
export PYTHONDONTWRITEBYTECODE=1
export PATH="$root/.venv/bin:$PATH"
set -x
patch -p1 < "$root/research/experiments/EXP-0007/rej-limit.patch"
stdbuf -oL make -C kalman_2d_fpga core fp top issue001 core-fsm AUDIT=.
for expected in "$root"/kalman_2d_fpga/tb/vectors/*_hw.txt; do
    name=${expected##*/}
    if [[ -f kalman_2d_fpga/tb/vectors/$name ]]; then
        python - "$expected" "kalman_2d_fpga/tb/vectors/$name" <<'PY'
from pathlib import Path
import sys
before, after = (Path(arg).read_text().splitlines() for arg in sys.argv[1:])
assert [line.split() for line in before] == [line.split() for line in after], sys.argv[1]
print(f"{Path(sys.argv[1]).name}: {len(before)} unchanged state/cycle/gate rows")
PY
    fi
done
cd kalman_2d_fpga
iverilog -g2001 -Wall -tnull -s kalman_core rtl/core/*.v
iverilog -g2005 -Wall -s tb_nis_corner -o "$scratch/nis.vvp" rtl/core/*.v \
    "$root/verification/rtl-fix-0003/tb_nis_corner.v"
vvp -n "$scratch/nis.vvp"
