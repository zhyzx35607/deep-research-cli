# 来源阅读状态

本示例复用 [`local_import`](../local_import/) 中的虚构研究材料，演示从项目来源中挑选条目加入阅读清单、调整顺序、记录阅读备注、推进阅读状态，并查看下一篇来源对应的本地快照位置或原始链接。运行时所有输出都写入临时目录，退出后自动清理。

在仓库根目录执行：

```sh
bash examples/reading_list/run.sh
```

脚本会分别启动 CLI 进程来加入、调整和更新来源；还会用项目中已保存的正文生成本地快照，验证 `next` 能显示快照路径或原始链接。也可以按需手动执行：

```sh
deep-research import examples/local_import --name willow-creek --output willow-creek.json
deep-research reading-list sources --run willow-creek.json
deep-research reading-list add local-1 --run willow-creek.json
deep-research reading-list add local-2 --run willow-creek.json
deep-research reading-list move local-2 --position 1 --run willow-creek.json
deep-research reading-list note local-2 --note "先核对样本范围，再比较观测结果。" --run willow-creek.json
deep-research reading-list next --run willow-creek.json
deep-research reading-list set local-2 --status 阅读中 --run willow-creek.json
deep-research reading-list set local-2 --status 已读 --run willow-creek.json
deep-research reading-list next --run willow-creek.json
deep-research report-export willow-creek.json --out willow-creek.report.md
```

状态、顺序和备注保存在研究项目旁的 `willow-creek.json.reading.json` 中；快照文件位于 `willow-creek.json.snapshots/`，报告仍从原研究项目读取来源及引用信息。
