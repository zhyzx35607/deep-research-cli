# 研究报告比较示例

本示例用两份虚构的社区图书馆夜间开放报告，演示比较修订前后的 Markdown 正文和引用。报告只用虚构数字与 `example.org` 占位链接，不对应真实机构或研究结论。

在仓库根目录安装 CLI 后，运行完整命令：

```sh
python3 -m pip install -e .
mkdir -p reports
deep-research compare-reports \
  examples/report_comparison/old.md \
  examples/report_comparison/new.md \
  --out reports/夜间开放报告比较.md
```

比较结果保存到 `reports/夜间开放报告比较.md`，输入文件保持不变。示例中各类变化如下：

- `使用情况` 正文修改：夜间平均到馆人数从 42 人改为 47 人，并补充复核说明。
- `末班接驳` 为新增章节，引用新增的末班车时刻核对表。
- `读者反馈` 为删除章节；它引用的读者意见摘要也从新报告参考文献中删除。
- `夜间值守` 正文保持不变，排班说明仍指向同一 URL，但引用编号从 `[2]` 变为 `[3]`，用于演示仅编号变化。

也可以不提供 `--out`，直接在终端查看比较结果：

```sh
deep-research compare-reports \
  examples/report_comparison/old.md \
  examples/report_comparison/new.md
```
