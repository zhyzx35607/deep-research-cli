#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PYTHONPATH="${repo_root}/src${PYTHONPATH:+:${PYTHONPATH}}"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

project="${work_dir}/willow-creek.json"
report="${work_dir}/willow-creek.report.md"

python3 -m deep_research import "${repo_root}/examples/local_import" \
  --name willow-creek --output "$project"

python3 -m deep_research reading-list list --run "$project" --status 待读 \
  >"${work_dir}/unread-before.txt"
grep -Fq '[local-1]' "${work_dir}/unread-before.txt"
grep -Fq '[local-2]' "${work_dir}/unread-before.txt"

python3 -m deep_research reading-list set local-1 --run "$project" --status 阅读中
python3 -m deep_research reading-list list --run "$project" --status 阅读中 \
  >"${work_dir}/in-progress.txt"
grep -Fq '[local-1]' "${work_dir}/in-progress.txt"
grep -Fq '阅读中' "${work_dir}/in-progress.txt"

python3 -m deep_research reading-list set local-1 --run "$project" --status 已读
python3 -m deep_research reading-list list --run "$project" --status 已读 \
  >"${work_dir}/read.txt"
python3 -m deep_research reading-list list --run "$project" --status 待读 \
  >"${work_dir}/unread-after.txt"
grep -Fq '[local-1]' "${work_dir}/read.txt"
grep -Fq '已读' "${work_dir}/read.txt"
grep -Fq '[local-2]' "${work_dir}/unread-after.txt"
if grep -Fq '[local-1]' "${work_dir}/unread-after.txt"; then
  echo '状态重新查询后仍出现在待读筛选中。' >&2
  exit 1
fi

python3 -m deep_research report-export "$project" --out "$report"
grep -Fq '[1](#source-local-1)' "$report"
grep -Fq '<a id="source-local-1"></a>' "$report"

echo '验证通过：来源已导入，阅读状态更新与筛选在新进程中生效，报告仍包含来源引用。'
