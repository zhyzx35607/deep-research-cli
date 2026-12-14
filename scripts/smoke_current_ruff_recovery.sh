#!/usr/bin/env bash
set -Eeuo pipefail

repo_root=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
temp_root=${TMPDIR:-/tmp}
mkdir -p "$temp_root"
work_dir=$(mktemp -d "$temp_root/current-ruff-recovery.XXXXXX")
venv="$work_dir/venv"

cleanup() {
    local status=$?
    trap - EXIT
    rm -rf "$work_dir"
    printf '冒烟验证最终退出码：%s\n' "$status"
    exit "$status"
}
trap cleanup EXIT

run() {
    printf '+ '
    printf '%q ' "$@"
    printf '\n'
    local status
    if "$@"; then
        status=0
    else
        status=$?
    fi
    printf '命令退出码：%s\n' "$status"
    return "$status"
}

cd "$repo_root"
printf '受测提交 SHA：%s\n' "$(git rev-parse HEAD)"
run python3 -m venv "$venv"
run "$venv/bin/python" -m pip install --disable-pip-version-check -e ".[dev]"
run env "PATH=$venv/bin:$PATH" "$venv/bin/python" scripts/smoke_report_comparison.py
