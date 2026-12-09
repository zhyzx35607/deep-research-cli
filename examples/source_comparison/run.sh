#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../.." && pwd)
python_bin=${PYTHON:-python3}

PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python_bin" -m deep_research 来源对照 \
  "$repo_root/examples/renewables-run.json" \
  --source iea-renewables-2024 \
  --source irena-statistics-2024 \
  --source cop28-tripling-pledge \
  --out "$script_dir/renewables-comparison.md"

cat "$script_dir/renewables-comparison.md"
