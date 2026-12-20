# 已有研究报告的离线 BibTeX 导出示例

`report.md` 是已保存的中文报告，`run.json` 是现有来源映射。正文有 5 处引用：两个不同来源故意都先标为 `[7]`，同一试点又以 `[42]` 重复引用，以检查来源合并及引文键冲突处理。`[99]` 无法匹配；背景材料只列在文末，不能导出。第二个来源没有作者或可识别日期，不应补造这些字段。

在仓库根目录安装后复制运行：

```sh
export TMPDIR="${TMPDIR:-/tmp}"
workdir="$(mktemp -d "$TMPDIR/research-bibtex-example.XXXXXX")"
python3 -m venv "$workdir/venv"
. "$workdir/venv/bin/activate"
python -m pip install -e ".[dev]"
cp examples/research_bibtex_export/report.md "$workdir/report.md"
cp examples/research_bibtex_export/run.json "$workdir/run.json"
(
  cd "$workdir"
  deep-research citation-index report.md --project run.json \
    --format bibtex --out citations.bib
  cat citations.bib
)
printf 'BibTeX 文件：%s\n' "$workdir/citations.bib"
python scripts/smoke_research_bibtex_export.py \
  --evidence-dir "$workdir/evidence"
```

开发依赖中的 `bibtexparser` 是独立第三方解析器，供 smoke 验证使用，不是产品运行时依赖。smoke 必须找到已经安装的 `deep-research` executable；不会使用 `python -m deep_research` 或 `PYTHONPATH` 兜底。它在仓库外的 `$TMPDIR` 临时工作目录中执行正式命令，打印完整命令、返回码和原始提示，并核对：

- 恰好导出 2 条实际引用的来源，重复引用合并，文末未引用来源和 `[99]` 不生成条目。
- 两条来源首次引用编号相同，但引文键唯一；重复导出时键和文件逐字节一致。
- 第三方解析器能读取中文题名、完整 URL、已知作者/年份及 BibTeX 特殊字符转义。
- 未知作者、未知日期没有被补造；显式 `--project` 与自动读取 `report.md.sources.json` 结果一致。
- 原始示例、暂存报告、项目及来源 sidecar 均逐字节未变。

不传 `--evidence-dir` 时临时文件自动清理。传入的证据目录必须尚不存在；它会保留 `citations.bib`、重复导出、输入副本、`verification.json` 和含精确命令及返回码的 `transcript.txt`。
