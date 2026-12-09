# 来源阅读状态

本示例复用 [`local_import`](../local_import/) 中的虚构研究材料，演示导入来源、更新阅读状态、筛选待读材料，并通过现有报告导出流程保留来源引用。运行时所有输出都写入临时目录，退出后自动清理。

在仓库根目录执行：

```sh
bash examples/reading_list/run.sh
```

脚本会分别启动 CLI 进程来列出、更新和重新查询状态，因此也会验证状态写入后仍可读取。也可以按需手动执行：

```sh
deep-research import examples/local_import --name willow-creek --output willow-creek.json
deep-research reading-list list --run willow-creek.json --status 待读
deep-research reading-list set local-1 --run willow-creek.json --status 阅读中
deep-research reading-list set local-1 --run willow-creek.json --status 已读
deep-research reading-list list --run willow-creek.json --status 待读
deep-research report-export willow-creek.json --out willow-creek.report.md
```

阅读状态保存在研究项目旁的 `willow-creek.json.reading.json` 中；报告仍从原研究项目读取来源及引用信息。
