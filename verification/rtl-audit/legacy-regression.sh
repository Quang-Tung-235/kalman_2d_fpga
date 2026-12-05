#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
cp -a "$root/kalman_2d_fpga" "$sandbox/"
cd "$sandbox"
printf '%s\n' '$ make -C kalman_2d_fpga core fp top'
# The legacy recipes invoke python3 and overwrite tracked vectors.
PATH="$root/.venv/bin:$PATH" make -C kalman_2d_fpga core fp top
