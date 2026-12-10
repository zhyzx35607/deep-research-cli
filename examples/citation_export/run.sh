#!/usr/bin/env bash
set -euo pipefail

DEMO_DIR="${TMPDIR:-/tmp}/deep-research-citation-export-demo"
mkdir -p "$DEMO_DIR"

deep-research citation-export examples/renewables-run.json \
  --format bibtex --out "$DEMO_DIR/renewables.bib"
deep-research citation-export examples/renewables-run.json \
  --format csl-json --out "$DEMO_DIR/renewables.json"
deep-research citation-export examples/renewables-run.json \
  --format csl-json --report examples/offline_report_site/report.md \
  --section "新增装机" --out "$DEMO_DIR/新增装机.json"
deep-research citation-export examples/renewables-run.json \
  --format bibtex --report examples/offline_report_site/report.md \
  --section "新增装机" --out "$DEMO_DIR/新增装机.bib"
deep-research citation-export examples/renewables-run.json \
  --format bibtex --source iea-renewables-2024 --out "$DEMO_DIR/iea-only.bib"
deep-research citation-export examples/renewables-run.json \
  --format csl-json --source iea-renewables-2024 --out "$DEMO_DIR/iea-only.json"
