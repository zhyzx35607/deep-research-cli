# BibTeX 文献综述示例

本目录提供三条原创的模拟 BibTeX 题录、一份明确指定的本地文本附件和一份可离线查看的阅读清单。示例内容仅用于演示软件流程，不代表真实发表的研究。附件是短篇模拟片段，综述依据实际读取的文本，并将其标记为本地文本附件。

在仓库根目录执行安装命令。

```sh
python -m pip install -e .
```

运行以下命令预览文献条目、摘要和附件的可用情况。

```sh
deep-research literature-review preview examples/literature_review/library.bib \
  --attachment liu2024shadeexposure=examples/literature_review/attachments/liu2024shadeexposure.txt
```

预览会列出中文题名、作者和稳定引文键。`wang2022heatbehavior` 没有摘要或附件，清单会将其标为缺少可分析内容。`reading-list.md` 是这份示例文库的本地预览，运行上面的命令可查看当前解析结果。

配置与项目其余功能相同的 OpenAI 兼容模型后，可生成综述并导出引用到的 BibTeX 条目。

```sh
deep-research literature-review create examples/literature_review/library.bib \
  --question "城市街区增加树荫能否降低夏季居民热暴露？" \
  --attachment liu2024shadeexposure=examples/literature_review/attachments/liu2024shadeexposure.txt \
  --out examples/literature_review/review.md \
  --bibtex-out examples/literature_review/selected.bib
```

模型只会收到摘要和用户显式提供的附件文本。仅有题录的条目不会作为已阅读证据。综述会将可读材料按主题归纳，并列出共识、差异及需要补充的资料，同时通过稳定引文键指向 BibTeX 原条目。附件是否完整由使用者提供的信息决定，命令不会推断文件之外的内容。
