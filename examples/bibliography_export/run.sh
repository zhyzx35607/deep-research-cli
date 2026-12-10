#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
example_dir="${repo_root}/examples/bibliography_export"
output_dir="${1:-${example_dir}/output}"

mkdir -p "$output_dir"

deep-research bibliography preview "${example_dir}/run.json"
deep-research bibliography export "${example_dir}/run.json" \
  --format markdown --out "${output_dir}/references.md"
deep-research bibliography export "${example_dir}/run.json" \
  --format bibtex --out "${output_dir}/references.bib"

printf '已生成：\n  %s\n  %s\n' \
  "${output_dir}/references.md" \
  "${output_dir}/references.bib"
