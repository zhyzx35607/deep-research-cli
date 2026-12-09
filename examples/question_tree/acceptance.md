# CLI 验收记录

按本目录 README 中的完整命令流程，使用三份原创虚构资料运行 `deep-research import`、`questions create/add/edit/move/link/status/show/export`。研究项目和导出文件写入临时目录，没有改动示例来源文件。

导入得到三个来源：`local-1` 屋面温度观测、`local-2` 教室热环境抽样、`local-3` 试点预算摘录。创建问题树后添加总问题 `q1` 和三个子问题 `q2` 至 `q4`；编辑 `q3`，再将 `q4` 移到同级第 2 位。最终提纲顺序为屋面温度、维护成本、室内热暴露。三条证据分别关联 `q2/local-1`、`q3/local-2`、`q4/local-3`。

`questions show` 显示：`总计 4 项，待查 2 项，进行中 1 项，已回答 1 项`。状态分别为 `q1` 进行中、`q2` 已回答、`q3` 和 `q4` 待查。

已打开并检查 `questions export` 生成的 Markdown：编辑后的问题文本和重排顺序正确；三条证据均显示摘要、原文摘录和来源 ID。引用定位为 `local-1` 第 5 行、字符偏移 `[100, 145)`；`local-2` 第 5 行、字符偏移 `[97, 130)`；`local-3` 第 7 行、字符偏移 `[129, 158)`。对生成的 JSON、进度文本和 Markdown 执行了断言检查，结果通过。

实际运行还发现 CLI 有两类错误：阅读清单命令引用了未导入的 `STATUSES` 和 `update_status`，列表处理器也使用了与模块 API 不符的函数名；`outline` 子命令则被重复注册。本轮补齐阅读清单导入并改为调用公开的 `list_sources`，同时移除重复的 outline 注册和分发，保留原有报告大纲命令及其验证逻辑。
