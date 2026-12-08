# RSS 与 Atom 订阅示例

此示例目录包含原创 RSS、Atom 和文章页面，可通过真实 HTTP 服务演练订阅更新与研究来源导入。订阅更新只读取源中的标题、发布日期、摘要和链接。导入条目时，命令才会抓取文章正文。

需要先安装项目并在两个终端中操作。

## 启动示例站

在第一个终端，从临时目录提供示例文件，避免修改仓库中的订阅内容：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/feed-inbox-demo"
mkdir -p "$DEMO_DIR/site"
cp -R examples/feed_inbox/site/. "$DEMO_DIR/site/"
python examples/feed_inbox/site.py --dir "$DEMO_DIR/site"
```

服务默认监听 `127.0.0.1:8766`。保持此终端运行。

## 添加订阅并查看文章

在第二个终端，创建一个研究项目。初始文章作为 `source-1` 保存，之后导入的新文章会沿用项目的来源编号：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/feed-inbox-demo"
deep-research research "社区储能的调度与回收成本" \
  --source http://127.0.0.1:8766/articles/river-storage.html \
  --out "$DEMO_DIR/储能简报.md" \
  --bundle "$DEMO_DIR/储能研究.json"

deep-research feed add http://127.0.0.1:8766/research.rss \
  --run "$DEMO_DIR/储能研究.json" --name 河湾能源研究站
deep-research feed list --run "$DEMO_DIR/储能研究.json"
deep-research feed update --run "$DEMO_DIR/储能研究.json"
```

更新会显示来源名称、标题、发布日期、摘要和原链接，并记录已见条目。再次更新时只显示新条目，全部已保存文章仍可用 `entries` 查看。关键词可匹配标题或摘要，重复传入 `--keyword` 时任一关键词命中即可：

```sh
deep-research feed update --run "$DEMO_DIR/储能研究.json"
deep-research feed entries --run "$DEMO_DIR/储能研究.json" --keyword 调峰
deep-research feed entries --run "$DEMO_DIR/储能研究.json" --keyword 居民用电
```

## 发布新文章并导入研究来源

在第一个终端之外的任一终端，将包含第三篇文章的 RSS 文件复制到服务目录。原有条目保留，新条目带有不同的 RSS GUID：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/feed-inbox-demo"
cp examples/feed_inbox/site/research.after.rss "$DEMO_DIR/site/research.rss"
deep-research feed update --run "$DEMO_DIR/储能研究.json"
deep-research feed entries --run "$DEMO_DIR/储能研究.json" --keyword 储能
```

更新会突出本次新增文章。`--new` 可将导入范围限定为最近一次更新新增的条目；以下命令按标题或摘要中的“回收”选择该文章，抓取原链接正文并加入同一研究项目：

```sh
deep-research feed import --run "$DEMO_DIR/储能研究.json" --keyword 回收 --new
deep-research bibliography preview "$DEMO_DIR/储能研究.json"
deep-research brief-export "$DEMO_DIR/储能研究.json" \
  --source source-2 --out "$DEMO_DIR/回收研究引用.md"
```

按此步骤从空项目运行时，新文章会成为 `source-2`。导出引用包含来源编号和文章链接。已导入过的链接会跳过。

## Atom 订阅与维护

同一个项目可以添加 Atom 源。`feed list` 可查看订阅标识，更新、查看和移除命令可通过标识指定订阅：

```sh
deep-research feed add http://127.0.0.1:8766/research.atom \
  --run "$DEMO_DIR/储能研究.json"
deep-research feed list --run "$DEMO_DIR/储能研究.json"
deep-research feed update --run "$DEMO_DIR/储能研究.json" --subscription feed-2
deep-research feed entries --run "$DEMO_DIR/储能研究.json" --subscription feed-2
deep-research feed remove feed-2 --run "$DEMO_DIR/储能研究.json"
```

命令帮助可通过 `deep-research feed --help` 查看。更新读取订阅元数据，不读取文章链接全文；文章正文在导入时抓取。
