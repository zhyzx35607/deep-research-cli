#!/bin/sh
set -eu

mkdir -p examples/report_pdf_export/.output
deep-research report-pdf-export examples/renewables-run.json \
  --out examples/report_pdf_export/.output/renewables-report.pdf \
  --title "可再生能源增长与 2030 年三倍目标"
