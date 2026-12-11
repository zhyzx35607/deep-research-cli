# 来源阅读状态

本示例复用 [`local_import`](../local_import/) 中的虚构研究材料，演示筛选来源、设置主题和优先级、记录个人备注、导出带可点击链接的 Markdown 阅读清单、调整顺序和推进阅读状态。运行时所有输出都写入临时目录，退出后自动清理。

在仓库根目录执行：

```sh
bash examples/reading_list/run.sh
```

脚本会分别启动 CLI 进程来加入、调整和更新来源；还会用项目中已保存的正文生成本地快照，验证 `next` 能显示快照路径或原始链接。也可以按需手动执行：

```sh
deep-research import examples/local_import --name willow-creek --output willow-creek.json
deep-research 阅读清单 来源 --run willow-creek.json
deep-research 阅读清单 筛选 --source local-1 --source local-2 --run willow-creek.json
deep-research 阅读清单 主题 local-2 --topic "样本与观测" --run willow-creek.json
deep-research 阅读清单 优先级 local-2 --priority 高 --run willow-creek.json
deep-research 阅读清单 排序 local-2 --position 1 --run willow-creek.json
deep-research 阅读清单 备注 local-2 --note "先核对样本范围，再比较观测结果。" --run willow-creek.json
deep-research 阅读清单 导出 --group-by priority --run willow-creek.json \
  --out willow-creek-reading-list.md
deep-research 阅读清单 下一篇 --run willow-creek.json
deep-research 阅读清单 状态 local-2 --status 阅读中 --run willow-creek.json
deep-research 阅读清单 状态 local-2 --status 已读 --run willow-creek.json
deep-research 阅读清单 下一篇 --run willow-creek.json
deep-research report-export willow-creek.json --out willow-creek.report.md
```

`deep-research 阅读清单` 也可写作 `deep-research reading-list`，中文子命令都有对应英文别名。状态、顺序和备注保存在研究项目旁的 `willow-creek.json.reading.json` 中；快照文件位于 `willow-creek.json.snapshots/`，报告仍从原研究项目读取来源及引用信息。
