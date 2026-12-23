# 报告来源链接检查本地样例

本例直接运行正式 `citation-link-check` 命令，从已保存的研究项目 JSON 和 Markdown 报告中检查引用链接。资料和网页均为原创的虚构样例；只访问本机，不需要模型、API 凭据或外网。

## 手动运行

在仓库根目录的第一个终端启动本地 HTTP 服务，保持运行：

```sh
python examples/source_link_check/site.py
```

默认监听 `127.0.0.1:8769`。在第二个终端运行已安装的正式 CLI，把生成的清单放入临时目录，不改动样例输入：

```sh
DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/source-link-check-demo.XXXXXX")"
deep-research citation-link-check examples/source_link_check/project.json \
  --report examples/source_link_check/report.md \
  --timeout 0.25 \
  --out "$DEMO_DIR/来源链接检查.md"
cat "$DEMO_DIR/来源链接检查.md"
rm -rf -- "$DEMO_DIR"
```

省略 `--out` 可直接向终端输出完整 Markdown 清单。尚未安装入口命令时，可在仓库根目录用 `PYTHONPATH=src python -m deep_research` 替换上述 `deep-research`；仍调用同一个正式 CLI。

| 路径 | 本地 HTTP 行为 | 清单中的预期结果 |
| --- | --- | --- |
| `/success` | 200 | 可访问；多个引用编号和每次正文引用的位置合并在同一个 URL 结果中。 |
| `/redirect` | 302，跳转到返回 200 的 `/redirect-target` | 可访问，并显示已跟随重定向和最终地址。 |
| `/missing` | 404 | 明确失效。 |
| `/restricted` | 403 | 访问受限，不能认定链接失效。 |
| `/timeout` | 延迟 2 秒后才响应，超过示例的 0.25 秒超时 | 请求失败，依据为请求超时，不能认定链接失效。 |

本报告有 6 个来源条目、8 处正文引用，只应检查 5 个不同的 URL。成功生成清单时退出码为 `0`，即使包含 404、受限或超时结果；请查看分类与依据，不要仅凭退出码判断链接。HTTP 可访问不代表内容真实、来源可靠或报告主张得到支持。离线检查引用编号请用 `citation-audit`，不要与此处的显式联网检查混淆。

结束时在第一个终端按 Ctrl+C，关闭服务。若更改服务器端口，需同步更改项目 JSON 与报告中的 `8769`。

## 自动冒烟验收

```sh
python scripts/smoke_research_source_link_check.py
```

脚本从上述样例复制输入到 `$TMPDIR` 下的临时目录（未设置时使用系统临时目录），改用自动分配的本机端口，并通过真实子进程调用 `python -m deep_research citation-link-check`。它核验终端与文件导出一致、五类响应与重定向最终地址、URL 去重后的实际请求数、全部引用位置，以及每次 CLI 调用前后项目 JSON 和报告的原始字节不变。输入使用含中文的 UTF-8 CRLF 字节，以便发现意外换行转换。

无论成功或失败，脚本都会关闭本地服务、等待相关线程并清理临时输入和导出结果；不会调用内部检查函数或模拟 HTTP 请求。
