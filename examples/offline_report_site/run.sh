#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../.." && pwd)
python_bin=${PYTHON:-python3}
output_dir="$repo_root/.offline-report-site-demo"

mkdir -p "$output_dir"

PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python_bin" -m deep_research report-site \
  "$repo_root/examples/renewables-run.json" \
  --report "$script_dir/report.md" \
  --out "$output_dir/renewables.html"

PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python_bin" -m deep_research report-site \
  "$repo_root/examples/renewables-run.json" \
  --report "$script_dir/report.md" \
  --section "新增装机" --section "三倍目标" \
  --out "$output_dir/renewables-selected.html"
