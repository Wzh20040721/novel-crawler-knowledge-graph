# novel-crawler-knowledge-graph

小说爬虫 + 知识图谱构建工具集。

以网络小说《诡秘之主》为例，演示一条完整的文本处理流水线：

1. **爬虫**：从小说 API 抓取章节目录和正文，清洗水印、合并为纯文本；
2. **知识图谱**：用本地大模型（Ollama + `kg-gen`）从文本中自动抽取实体和关系，构建知识图谱，并生成交互式可视化网页和结构化 JSON。

> 本项目只提供「代码 + 少量样例输出」。小说原文数据可用仓库内的爬虫脚本自行抓取（见下文「使用方式」）。

---

## 目录结构

```
novel-crawler-knowledge-graph/
├── crawler/                 # 爬虫与数据清洗
│   ├── get_list.py          # 获取章节目录，生成 guimi.csv（目录、章节号、空内容三列）
│   ├── get_content.py       # 按章节号抓取正文（同步版，断点续爬）
│   ├── get_content_async.py # 按章节号抓取正文（异步版，aiohttp 并发）
│   ├── clean_marks.py       # 去除正文中的水印（xx.cc / xx.com 等）
│   ├── merge_to_txt.py      # 将 CSV 中的标题+正文合并输出为 .txt
│   └── del.py               # 删除 txt 文件中的空行
├── knowledge_graph/         # 知识图谱构建
│   ├── knowledge_graph.py   # 单次构建：文本 → 实体/关系 → HTML + JSON
│   ├── build_with_chapter.py      # 按章节增量构建（逐章追加，保存每章快照）
│   ├── build_with_chapter_re.py   # 增量构建 + 回溯修正（证据强度、合并重复实体、解决矛盾关系）
│   └── install_ollama.ps1   # 一键安装 Ollama（Windows PowerShell 脚本）
├── examples/                # 样例输出（展示数据格式）
│   ├── test_knowledge_graph.json  # 知识图谱结构化输出示例
│   ├── test_knowledge_graph.html  # 知识图谱交互式可视化示例（浏览器打开）
│   └── stats_output.json          # 人物/势力/道具/序列/地名 出现频次统计示例
├── requirements.txt
└── .gitignore
```

> `data/` 目录为运行时生成（存放抓取的小说文本、清洗结果等），已加入 `.gitignore`，不随仓库分发。

---

## 工作原理

### 1. 爬虫部分（`crawler/`）

数据来源为小说 API（`https://apibi.cc`），通过请求参数指定书籍 ID 和章节 ID：

```
booklist  获取章节目录
    │
    ▼
chapter   逐章获取正文（同步 or 异步）
    │
    ▼
清洗水印、合并为 txt、删除空行
    │
    ▼
得到干净的纯文本语料
```

| 脚本 | 作用 |
|------|------|
| `get_list.py` | 调用 `api/booklist`，把章节目录写入 `guimi.csv`（表头：`list, chapterid, content`） |
| `get_content.py` | 逐章请求 `api/chapter`，把正文写回 CSV 的 `content` 列；已有内容自动跳过，每 50 章存一次进度 |
| `get_content_async.py` | 同上，但用 `aiohttp` + `asyncio.Semaphore` 并发抓取，速度快、可重试 |
| `clean_marks.py` | 用正则去除正文里以字母/数字开头、`cc/com/net/org` 结尾的盗版水印 |
| `merge_to_txt.py` | 读取清洗后的 CSV，输出 `标题\n正文` 的纯文本文件 |
| `del.py` | 删除 txt 中的空行 |

### 2. 知识图谱部分（`knowledge_graph/`）

知识图谱构建基于 [kg-gen](https://github.com/shubhams/pykg2vec)（此处为 `kg-gen` 包）+ 本地 Ollama 大模型：

```
纯文本语料
    │
    ▼
KGGen.generate()  调用 Ollama(qwen2.5:7b) 抽取 (实体, 关系, 实体) 三元组
    │
    ▼
networkx 构建有向图  →  pyvis 生成交互式 HTML 可视化
    │
    ▼
导出 JSON（entities + relations）
```

| 脚本 | 特点 |
|------|------|
| `knowledge_graph.py` | 一次性把整段文本喂给模型，抽取实体/关系并可视化 |
| `build_with_chapter.py` | 按章节增量构建，每章在上一章基础上追加，保存每章独立快照（JSON + HTML） |
| `build_with_chapter_re.py` | 在增量构建基础上加入「回溯修正」：记录关系证据强度、合并重复实体（字符串包含判断）、解决互斥关系矛盾 |

三个脚本内置了实体类型推断（`PERSON / LOCATION / ORGANIZATION / EVENT / CONCEPT`），并用不同颜色/大小/粗细在图里区分实体类型与关系证据强度。

---

## 环境依赖

- **Python 3.9+**
- **Ollama**（本地大模型运行时）以及一个可用模型，例如：

```bash
ollama pull qwen2.5:7b-instruct-q4_0
```

- **Python 包**（见 `requirements.txt`）：

```bash
pip install -r requirements.txt
```

> 说明：Windows 用户可运行 `knowledge_graph/install_ollama.ps1` 一键安装并启动 Ollama 服务（需管理员权限）。

---

## 使用方式

### 第一步：抓取小说原文

所有脚本会通过自身路径定位到仓库根目录下的 `data/` 文件夹（不存在会自动创建），因此从任意目录运行都可以：

```bash
# 1. 获取章节目录，生成 data/guimi.csv
python crawler/get_list.py

# 2. 抓取正文（异步版更快；同步版用 crawler/get_content.py）
python crawler/get_content_async.py

# 3. 清洗水印 → 生成 data/guimi_cleaned.csv
python crawler/clean_marks.py

# 4. 合并为纯文本 → 生成 data/诡秘之主.txt
python crawler/merge_to_txt.py
```

> 也可以先 `cd crawler` 再直接 `python get_list.py`，脚本同样会定位到仓库根目录的 `data/`。

### 第二步：构建知识图谱

确保 Ollama 已启动且已拉取模型，并且 `data/诡秘之主.txt` 已由第一步生成，然后运行：

```bash
# 单次构建（读取 data/诡秘之主.txt，输出 data/诡秘之主.html 和 .json）
python knowledge_graph/knowledge_graph.py

# 按章节增量构建（输出到仓库根目录 chapters_graphs/）
python knowledge_graph/build_with_chapter.py

# 增量构建 + 回溯修正（输出到仓库根目录 chapters_graphs_corrected/）
python knowledge_graph/build_with_chapter_re.py
```

输出结果：

- `*.html` — 用浏览器打开的交互式知识图谱（可缩放、拖动、悬停查看关系）
- `*.json` — 结构化实体/关系数据，便于后续分析或入库

---

## 样例输出说明

`examples/` 目录下是几份可参考的样例：

- `test_knowledge_graph.json`：从一段《诡秘之主》简介文本中抽取出的 14 个实体、12 条关系；
- `test_knowledge_graph.html`：对应的交互式可视化网页；
- `stats_output.json`：全书主要人物、势力、道具、序列、地名的出现频次统计。

---

## 免责声明

本项目仅用于**技术学习与自然语言处理/知识图谱研究**。代码本身不包含任何小说正文；如需数据，请通过合法渠道获取，并遵守相关网站的服务条款与当地版权法律法规。
