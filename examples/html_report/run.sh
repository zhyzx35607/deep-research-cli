#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../.." && pwd)
python_bin=${PYTHON:-python3}
output_dir="${TMPDIR:-/tmp}/deep-research-html-report-demo"

mkdir -p "$output_dir"

PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python_bin" -m deep_research 导出网页报告 \
  "$script_dir/report.md" \
  --title "社区图书馆夜间开放试点（脱敏示例）" \
  --out "$output_dir/report.html"
