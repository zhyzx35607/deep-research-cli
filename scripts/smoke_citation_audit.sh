#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_ROOT="${TMPDIR:?请将 TMPDIR 指向临时目录}"
WORK_DIR="$(mktemp -d "${TMP_ROOT%/}/citation-audit.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT

python3 -m venv "$WORK_DIR/venv"
export PIP_CACHE_DIR="$WORK_DIR/pip-cache"
"$WORK_DIR/venv/bin/python" -m pip install --disable-pip-version-check -e "$ROOT"

source_report="$ROOT/examples/citation_audit/report.md"
report_copy="$WORK_DIR/report.md"
result_file="$WORK_DIR/检查结果.md"
cp "$source_report" "$report_copy"
source_hash_before="$(sha256sum "$source_report" | cut -d ' ' -f 1)"
copy_hash_before="$(sha256sum "$report_copy" | cut -d ' ' -f 1)"

set +e
"$WORK_DIR/venv/bin/deep-research" citation-audit "$report_copy" --out "$result_file"
defect_status=$?
set -e
if [[ "$defect_status" -ne 1 ]]; then
  printf '缺陷报告应以状态 1 退出，实际为 %s\n' "$defect_status" >&2
  exit 1
fi
grep -Fq '无对应来源** `[9]`：第 9 行' "$result_file"
grep -Fq '重复编号** `[2]`：第 15 行' "$result_file"
grep -Fq '正文未使用来源** `[3]`：第 16 行' "$result_file"
grep -Fq '对应来源：街道遮阴补充记录' "$result_file"

clean_report="$WORK_DIR/clean-report.md"
cat > "$clean_report" <<'EOF'
# 检查样例

结论有对应来源。[1]

## 参考文献

[1] 已整理来源
EOF
"$WORK_DIR/venv/bin/deep-research" citation-audit "$clean_report" > "$WORK_DIR/clean-result.md"
grep -Fq '未发现影响交付的引用编号问题' "$WORK_DIR/clean-result.md"

source_hash_after="$(sha256sum "$source_report" | cut -d ' ' -f 1)"
copy_hash_after="$(sha256sum "$report_copy" | cut -d ' ' -f 1)"
[[ "$source_hash_before" == "$source_hash_after" ]]
[[ "$copy_hash_before" == "$copy_hash_after" ]]

printf '安装式 CLI 冒烟检查通过：缺陷状态=%s，正常状态=0；报告文件未变化。\n' "$defect_status"
