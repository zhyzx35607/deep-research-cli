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

python3 -c 'import sys; from deep_research.source_snapshots import save_snapshot; save_snapshot(sys.argv[1], sys.argv[2])' \
  "$project" local-2

python3 -m deep_research reading-list add local-1 --run "$project"
python3 -m deep_research reading-list add local-2 --run "$project"
python3 -m deep_research reading-list move local-2 --position 1 --run "$project"
python3 -m deep_research reading-list note local-2 \
  --note '先核对样本范围，再比较观测结果。' --run "$project"
python3 -m deep_research reading-list list --run "$project" \
  >"${work_dir}/queued.txt"
grep -Fq '[local-2]' "${work_dir}/queued.txt"
grep -Fq '先核对样本范围，再比较观测结果。' "${work_dir}/queued.txt"

python3 -m deep_research reading-list next --run "$project" \
  >"${work_dir}/next-snapshot.txt"
grep -Fq '[local-2]' "${work_dir}/next-snapshot.txt"
grep -Fq '本地快照：willow-creek.json.snapshots/local-2.md' "${work_dir}/next-snapshot.txt"

python3 -m deep_research reading-list set local-2 --run "$project" --status 阅读中
python3 -m deep_research reading-list list --run "$project" --status 阅读中 \
  >"${work_dir}/in-progress.txt"
grep -Fq '[local-2]' "${work_dir}/in-progress.txt"
grep -Fq '阅读中' "${work_dir}/in-progress.txt"

python3 -m deep_research reading-list set local-2 --run "$project" --status 已读
python3 -m deep_research reading-list list --run "$project" --status 已读 \
  >"${work_dir}/read.txt"
python3 -m deep_research reading-list next --run "$project" \
  >"${work_dir}/next-link.txt"
grep -Fq '[local-2]' "${work_dir}/read.txt"
grep -Fq '已读' "${work_dir}/read.txt"
grep -Fq '[local-1]' "${work_dir}/next-link.txt"
grep -Fq '原始链接：file://' "${work_dir}/next-link.txt"

python3 -m deep_research report-export "$project" --out "$report"
grep -Fq '[1](#source-local-1)' "$report"
grep -Fq '<a id="source-local-1"></a>' "$report"

echo '验证通过：来源加入清单后可排序、备注、推进状态并获取下一篇快照或链接，报告仍包含来源引用。'
