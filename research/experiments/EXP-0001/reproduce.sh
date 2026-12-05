#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONDONTWRITEBYTECODE=1
experiment=research/experiments/EXP-0001

set -x
for split in dev valid; do
    out="$experiment/$split"
    before=$(sha256sum "$out/dataset.json" "$out/metrics.json" "$out/summary.md")
    printf '%s\n' "$before"
    .venv/bin/python research/bench/run_bench.py --filters v1,v2 --split "$split" --n 100 --out "$out"
    sha256sum --check <<< "$before"
done
before=$(sha256sum "$experiment/held-out.json")
printf '%s\n' "$before"
.venv/bin/python research/bench/scenarios.py --held-out-manifest "$experiment/held-out.json"
sha256sum --check <<< "$before"
