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
terminal_file="$WORK_DIR/终端结果.md"
saved_stdout="$WORK_DIR/保存命令输出.txt"
saved_stderr="$WORK_DIR/保存命令错误.txt"
terminal_stderr="$WORK_DIR/终端命令错误.txt"
cp "$source_report" "$report_copy"
source_hash_before="$(sha256sum "$source_report" | cut -d ' ' -f 1)"
copy_hash_before="$(sha256sum "$report_copy" | cut -d ' ' -f 1)"

set +e
"$WORK_DIR/venv/bin/deep-research" citation-audit "$report_copy" --out "$result_file" \
  > "$saved_stdout" 2> "$saved_stderr"
defect_status=$?
"$WORK_DIR/venv/bin/deep-research" citation-audit "$report_copy" \
  > "$terminal_file" 2> "$terminal_stderr"
terminal_status=$?
set -e
if [[ "$defect_status" -ne 1 ]]; then
  printf '缺陷报告应以状态 1 退出，实际为 %s\n' "$defect_status" >&2
  exit 1
fi
if [[ "$terminal_status" -ne 1 ]]; then
  printf '终端检查缺陷报告应以状态 1 退出，实际为 %s\n' "$terminal_status" >&2
  exit 1
fi
[[ ! -s "$saved_stderr" ]]
[[ ! -s "$terminal_stderr" ]]
cmp -s "$result_file" "$terminal_file"
grep -Fq '发现 4 项影响交付的问题：' "$result_file"
grep -Fq '无对应来源** `[9]`：第 9 行' "$result_file"
grep -Fq '重复编号** `[2]`：第 15 行' "$result_file"
grep -Fq '正文未使用来源** `[3]`：第 16 行' "$result_file"
grep -Fq '重复来源地址** `[4]`：第 17 行' "$result_file"
grep -Fq '第 14 行来源 [2]“街道遮阴现场记录”指向同一地址：https://example.org/street-shade' \
  "$result_file"
grep -Fq '对应来源：街道遮阴补充记录' "$result_file"
grep -Fq '不认证来源真实性，也不判断报告主张是否准确' \
  <("$WORK_DIR/venv/bin/deep-research" citation-audit --help)

clean_report="$WORK_DIR/clean-report.md"
cat > "$clean_report" <<'EOF'
# 检查样例

结论有对应来源。[1]

## 参考文献

[1] 已整理来源
EOF
set +e
"$WORK_DIR/venv/bin/deep-research" citation-audit "$clean_report" \
  > "$WORK_DIR/clean-result.md" 2> "$WORK_DIR/clean-stderr.txt"
clean_status=$?
set -e
if [[ "$clean_status" -ne 0 ]]; then
  printf '正常报告应以状态 0 退出，实际为 %s\n' "$clean_status" >&2
  exit 1
fi
[[ ! -s "$WORK_DIR/clean-stderr.txt" ]]
grep -Fq '未发现影响交付的引用编号问题' "$WORK_DIR/clean-result.md"

source_hash_after="$(sha256sum "$source_report" | cut -d ' ' -f 1)"
copy_hash_after="$(sha256sum "$report_copy" | cut -d ' ' -f 1)"
[[ "$source_hash_before" == "$source_hash_after" ]]
[[ "$copy_hash_before" == "$copy_hash_after" ]]

printf '%s\n' '--- --out 保存命令 stdout ---'
cat "$saved_stdout"
printf '%s\n' "--- 终端审计结果（退出状态=$terminal_status）---"
cat "$terminal_file"
printf '%s\n' "--- 正常报告结果（退出状态=$clean_status）---"
cat "$WORK_DIR/clean-result.md"
printf '安装式 CLI 冒烟检查通过：保存状态=%s，终端状态=%s；保存结果与终端结果一致；源报告与副本均未变化。\n' \
  "$defect_status" "$terminal_status"
