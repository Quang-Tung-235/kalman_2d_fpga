#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cp -a "$root/kalman_2d_fpga" "$scratch/"
cd "$scratch"
export PYTHONDONTWRITEBYTECODE=1
export PATH="$root/.venv/bin:$PATH"
printf '%s\n' '$ make -C kalman_2d_fpga core fp top'
stdbuf -oL make -C kalman_2d_fpga core fp top
# Preserve and compare complete per-sample states, cycle fields and gate fields.
for expected in "$root"/kalman_2d_fpga/tb/vectors/*_hw.txt; do
  name=${expected##*/}
  if [[ -f kalman_2d_fpga/tb/vectors/$name ]]; then
    "$root/.venv/bin/python" - "$expected" "kalman_2d_fpga/tb/vectors/$name" <<'PY'
from pathlib import Path
import sys
old, new = map(Path, sys.argv[1:])
a, b = [path.read_text().splitlines() for path in [old, new]]
assert [line.split() for line in a] == [line.split() for line in b], old.name
print(f"{old.name}: {len(a)} unchanged state/cycle/gate rows")
PY
  fi
done
