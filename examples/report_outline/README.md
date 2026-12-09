# 来源关联报告大纲示例

本示例使用仓库中的原创研究项目 [`event_timeline/saved-run.json`](../event_timeline/saved-run.json)，从已保存的来源正文生成分层大纲。生成过程读取本地 JSON，不需要网络或模型 API；每条要点都保留支持它的来源 ID，导出时会显示引用标记和来源链接。

在仓库根目录安装项目后，生成 JSON 大纲、修改一条要点，再导出 Markdown：

```sh
python -m pip install -e .
mkdir -p runs
deep-research outline generate examples/event_timeline/saved-run.json \
  --title "西港市中央图书馆翻修报告" --out runs/library-outline.json
deep-research outline edit runs/library-outline.json \
  --item item-001 --text "议会批准翻修计划并提出服务与无障碍要求。"
deep-research outline export runs/library-outline.json \
  --out runs/library-outline.md
```

`runs/library-outline.json` 是可直接编辑的中间文件。`item-001` 是按来源顺序生成的第一条要点；编辑不会移除它已有的出处。打开 Markdown 文件可看到“背景与目标”等章节、要点后的 `[1]` 引用，以及文末按编号列出的来源标题、链接和来源 ID。也可以在编辑器中直接修改 JSON 中的章节、要点文字或顺序，再次导出。

若要查看其他命令选项，运行 `deep-research outline --help`。示例项目及其他功能无需联网即可使用。
