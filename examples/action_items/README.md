# 带来源引用的行动清单

此示例使用仓库附带的可再生能源研究项目及其已保存的 IEA 来源。行动项把研究结论、下一步工作和来源 ID 一起保存到项目 JSON，Markdown 导出会提供可回到原始来源的引用链接。

先将示例项目复制到临时目录，再创建一项行动、筛选待办并导出清单：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-actions-demo"
mkdir -p "$DEMO_DIR"
cp examples/action_items/research.json "$DEMO_DIR/research.json"
PROJECT="$DEMO_DIR/research.json"

deep-research actions add "$PROJECT" "核对本地并网队列与许可周期" \
  --conclusion "IEA指出并网队列和许可延迟可能拖慢可再生能源部署。" \
  --source iea-renewables-2024 \
  --priority 高 --assignee "能源研究组" --due-date 2026-12-20
deep-research actions list "$PROJECT" --status 待办
deep-research actions export "$PROJECT" --out "$DEMO_DIR/行动清单.md"
cat "$DEMO_DIR/行动清单.md"
```

`add` 会输出新行动的 ID。也可以从列表读取 ID，再用于编辑或更新完成状态：

```sh
ACTION_ID="$(deep-research actions list "$PROJECT" | awk '/核对本地并网队列/{print $2; exit}')"
deep-research actions edit "$PROJECT" "$ACTION_ID" --assignee "政策分析组" --priority 中
deep-research actions done "$PROJECT" "$ACTION_ID"
deep-research actions list "$PROJECT" --status 已完成
deep-research actions export "$PROJECT" --status 已完成 --out "$DEMO_DIR/已完成行动.md"
```

可以对一个行动重复传入 `--source` 关联多条出处。执行完毕后重新运行 `actions list`，可以从已保存的项目 JSON 读回行动内容、状态和来源引用。所有命令均使用本地示例文件，无需联网。

`--from-note` 适用于已经保存了阶段性笔记的研究项目；仓库中的示例项目没有笔记，因此先在自己的项目中运行 `resume` 查看可引用的笔记编号，再将实际项目路径传给 `actions add`：

```sh
NOTE_PROJECT="/path/to/已有笔记的研究项目.json"
deep-research resume "$NOTE_PROJECT"
deep-research actions add "$NOTE_PROJECT" "核对并网许可对项目进度的影响" \
  --from-note note-1 --priority 中
```
