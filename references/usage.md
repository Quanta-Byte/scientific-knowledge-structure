# 使用与方法说明

## 1. 环境与依赖

| 项目 | 说明 |
|-|-|
| 运行环境 | Python **3.8+**，仅标准库（json / re / argparse / csv / glob / hashlib / unicodedata / subprocess） |
| 可选依赖 | `PyMuPDF`（`import fitz`）：只有材料是 **PDF** 时才需要；没有它 PDF 会在索引里记为 `pdf_extract_unavailable`，不影响其余格式 |
| 安装 | 无需安装。把整个 Skill 目录放到任意位置，脚本按 `scripts/` 相对路径导入 `kg_lib` |
| 调用方式 | `python <Skill目录>/scripts/<脚本>.py [参数]`；评测环境里已装到 `/skills/weekly-skill`，即 `python /skills/weekly-skill/scripts/start.py` |
| 默认路径 | 输入 `/input`、工作目录 `/app/work`、输出 `/app/output`、案例 `/input/case.json`；这些目录不存在时退回当前目录下的 `input/`、`work/`、`output/`。所有路径都可用参数覆盖 |
| 编码 | 全部文件按 UTF-8 读写；脚本启动时把标准输出切到 UTF-8 |
| 耗时 | 两篇论文（约 120 段）建索引 < 1 s，校验与构建 < 1 s，不调用任何外部服务 |

版本：`1.0.0`（schema `literature-knowledge-graph/v1`）。脚本来源：本仓库自研，无第三方代码。

## 2. 脚本一览

| 脚本 | 作用 | 典型调用 |
|-|-|-|
| `start.py` | 一步启动：建索引 + 输出简报（案例结构、契约字段、来源元数据、异常、跨篇同名候选、段落大纲） | `python scripts/start.py` |
| `inspect_case.py` | 单独查看 case.json 的结构、`output_contract`、材料引用；case.json 缺失或损坏时也能跑 | `python scripts/inspect_case.py [--root /input] [--case 路径] [--task 路径]` |
| `build_index.py` | 只建索引（`start.py` 内部调用的就是它） | `python scripts/build_index.py [--input 目录] [--work 目录] [--out 目录]` |
| `grep_corpus.py` | 在索引里定位与阅读原文 | `python scripts/grep_corpus.py --outline` 等，见第 4 节 |
| `check_and_build.py` | 校验草稿、执行查询、生成全部输出 | `python scripts/check_and_build.py [--base-graph 旧图谱]` |
| `kg_lib.py` | 共享库，不单独运行 | — |
| `kg_render.py` | 把图谱画成 SVG 与 PNG 预览（自带点阵字体与 PNG 编码，仅标准库）；由 `check_and_build.py` 自动调用 | — |
| `scripts/selftest` → 见 `tests/run_tests.py` | 自测：正常示例、定位工具、19 项异常草稿、7 项增量更新、7 种输入形态与无法开展的情况 | `python tests/run_tests.py [临时目录]`（见 `tests/README.md`） |

退出码约定（全部脚本一致）：`0` 正常；`1` 没找到/没匹配到/case.json 不可用；`2` 草稿有 error（结果已写出，`status` 为 `partial`）；
`3` 无法开展（没有材料文件、没有任何草稿）。脚本的诊断信息一律输出 JSON。

## 3. 标准流程与输入输出

### 第 1 步 `start.py`

```
python scripts/start.py [--input /input] [--work /app/work] [--out /app/output] [--max-outline 50]
```

输出一份 JSON 简报（stdout），同时在工作目录生成索引。简报字段：

| 字段 | 含义 |
|-|-|
| `case` | `case_path`、识别到的 `case_id`、case.json 的根键 |
| `output_contract` | `fields`（契约字段名）/ `auto_mapped`（脚本会自动填的契约字段）/ `need_contract_extra`（要你自己写的字段及原要求） |
| `task_md` | `chars` 与 `focus_sentences`：task.md 里与实体、关系、合并、证据、查询、边界有关的句子 |
| `sources[]` | 每篇论文：`source_id`（S1、S2…）、题名、DOI、作者、许可证、段落数、材料文件、`mapping_confidence` |
| `alignment_hints` | 跨篇同名候选 `shared_terms`、已定义的缩写 `abbreviations_defined`、含义不明的缩写 `ambiguous_abbreviations` |
| `anomalies` | 索引阶段的异常（PDF 无法解析、来源归属靠推断、同篇多格式已合并等），**这些要写进结果的说明里** |
| `outline` | 每篇的段落列表：编号、所在小节、字数、首句 |
| `input_files` | 输入目录里每个文件被当成论文材料还是题面/说明 |
| `files_in_work` / `next` | 工作目录现状与下一步命令 |

生成的工作文件：`paragraphs.jsonl`（每段一行：来源、段落 ID、小节、正文）、`corpus_S1.md` / `corpus_S2.md`（带段落编号的全文，供通读）、
`corpus_index.json`、`alignment_hints.json`、`changes.jsonl`（操作记录）；并在输出目录先落一份 `status: partial` 的 `result.json`，保证中途失败也有带 `case_id` 的结果。

### 第 2 步 阅读与写草稿

读 `corpus_<S?>.md`，按 `references/schema.md` 写 `work/graph_part_S1.json`、`work/graph_part_S2.json`、`work/graph_part_S0_boundaries.json`、`work/queries.json`。
引文必须逐字复制；拿不准段落编号时用 `grep_corpus.py`。

### 第 3 步 `check_and_build.py`

```
python scripts/check_and_build.py [--work 目录] [--out 目录] [--case 路径] [--drafts 文件…] [--queries 文件] [--base-graph graph.json] [--no-md]
```

stdout 是摘要：`status`、`errors` / `warnings` 计数、节点与边数、输出文件列表。输出文件见 `references/schema.md` 第 4 节。

### 第 4 步 按诊断修改

打开 `validation_report.json`，按 `severity` → `ref` → `message` 逐条修改草稿，重跑第 3 步，直到 `errors` 为 0。error 的含义与改法见 `references/schema.md` 第 5 节。

### 第 5 步 收尾

1. 看一遍 `graph.md`（人可读版），确认每个节点的原文短引确实在说这个节点。
2. `uncertainties` 里写入：索引异常（`anomalies`）、`not_reported`、`conflicts`、无法回答的查询。
3. `need_contract_extra` 里还有字段时，写 `work/contract_extra.json` 后重跑第 3 步。
4. 确认 `result.json` 含 `case_id` 与全部契约字段、`status` 如实。

## 4. `grep_corpus.py` 用法

需要已建好的索引（先跑 `start.py` 或 `build_index.py`）。默认工作目录 `/app/work`，用 `--work` 覆盖。

| 子命令 | 作用 | 示例 |
|-|-|-|
| `--outline [--source S1]` | 列出段落编号、小节、首句 | `--outline --source S2` |
| `--pattern 正则 [--source S1] [--max 30] [--width 220]` | 全文检索，打印 `S1:p42: …命中片段…` | `--pattern "cross[- ]validation\|5[- ]fold" --source S1` |
| `--show p42 p43 [--source S1] [--chars 6000]` | 打印整段正文（默认每段最多 6000 字符，0 为不截断） | `--show p42 --source S1` |
| `--range S1:p05-p10` | 连续读几段（也可写 `--range p05-p10 --source S1`） | `--range S2:p18-p22` |
| `--raw S2:p12` | 打印该段在原材料文件里的原始 `<p>` 元素或 JSON 对象，用于核对被线性化的公式 | `--raw S2:p12` |

正则按 Python `re` 语法、忽略大小写；没匹配到时退出码 1。

## 5. 增量更新（材料增加或修改时）

```
python scripts/check_and_build.py --base-graph /app/output/graph.json --out /app/output
```

- 旧图谱的节点、边、编号、合并记录原样保留；新草稿里 id 相同且内容相同的节点自动跳过，内容不同的记为冲突（`E_ID_COLLISION_BASE`，需换 id 或确认替换）。
- 与既有图谱同名、同类型的节点会提示 `W_SIMILAR_NAME`，需决定 `merge_into` 还是 `not_merged`。
- 输出多一个 `update_report.json`：`id_stability`（既有节点是否全部保留）、`lost_node_ids`、`added_nodes` / `added_edges`、`merged_into_existing`、`conflicts_with_base`、`new_not_merged`、`drafts_already_in_base_skipped`。
- 材料文件变化后先重跑 `start.py`，再用 `--base-graph` 构建并在 `uncertainties` 里说明更新了什么。

## 6. 适用场景与限制

**适用**：2–5 篇论文的材料以 JSON（任意嵌套的段落列表）、JATS/NXML XML、纯文本或 PDF（需 PyMuPDF）给出；需要可核验的逐段证据；输出要人读也要机读。

**限制（如实说明）**

- 实体、关系、合并判断由调用方（Agent 或人）阅读后写入草稿，脚本**不做**自动实体识别；脚本负责的是定位、核验、查询执行和成图。
- 引文核验只认“逐字出现”（忽略空白、大小写、连字符），不做语义匹配；原文里公式被线性化后可能与 PDF 观感不同，用 `--raw` 核对。
- JATS XML 的行内公式、表格内容会以文本形式进入段落，上标下标信息会丢失；需要这些细节时读 `--raw` 输出。
- 没有 PyMuPDF 时 PDF 无法解析；扫描版 PDF 即使有 PyMuPDF 也提不出文字，索引里会出现 `pdf_low_text_pages`。这两种情况都要在结果的 `uncertainties` 里写明是哪一篇、哪些文件。
- 段落编号以材料自带为准；材料没有编号时脚本按“小节 id-p序号”自建，并在结果里标 `synthetic_index`。
- `--base-graph` 增量只针对图谱，不回改已有的 `queries.json`；新问题需追加查询后重跑。

## 7. 失败处理

| 现象 | 处理 |
|-|-|
| `start.py` 退出码 3：输入目录没有可识别的材料文件 | 用 `inspect_case.py` 列出实际文件；材料是别的扩展名时转成 `.txt`/`.json` 后指定 `--input` |
| 简报 `anomalies` 里有 `source_mapping_inferred` | 核对 `corpus_<S?>.md`；不对就用 `build_index.py --source-map '{"文件名": "source_id"}'` 重跑 |
| 简报 `input_files` 里论文文件被标成 `task_or_meta` | `build_index.py --include <文件名>` 重跑 |
| 简报 `anomalies` 里有 `pdf_extract_unavailable` | `pip install pymupdf` 后重跑；装不了就按第 6 节在 `uncertainties` 里说明 |
| `check_and_build.py` 退出码 2 | 按 `validation_report.json` 修改；最常见是 `E_QUOTE_NOT_FOUND`，用 `--show` 重新复制原文 |
| 某篇没有任何可用段落 | 结果 `status` 写 `partial`，`uncertainties` 写明哪篇无法解析，图谱只含可解析的论文，查询里标 `cannot_determine` |
| 所有材料都不可解析 | `status: cannot_determine`，`status_reason` 写明原因，`result.json` 仍带 `case_id` 与空的契约字段 |
| `result.json` 的 `graph_summary.statistics.preview_error` 非空 | 预览图渲染失败，不影响 `result.json` / `graph.json` / `graph.md`；正常输出应同时有 `graph.svg` 与 `graph_preview.png` |
| 查询返回空 | 图谱上确实没有就如实写 `status: no_result` + `reason`；是节点写错就改 `params` |

## 8. 自查方法

1. `check_and_build.py` 摘要里 `errors == 0`，`warnings` 逐条看过（`validation_report.json`）。
2. `result.json` 含 `case_id`，且 `contract_field_names` 列出的每个契约字段都在顶层且不为 `null`。
3. 每个节点至少一条证据、每条边的证据来自两端共有的那篇论文；`graph.md` 里点开几条短引核对。
4. 每个跨篇合并都有 `basis_type` + `reason`；同名但未合并的都在 `alignment_report.json` 的 `not_merged` 里有理由。
5. 查询 `status` 为 `answered` 的都有非空结果，`no_result` / `cannot_determine` 的都有 `reason`。
6. 没有把两篇的条件、样本、数值合成一个结论：任意一条边/结论的证据都只来自同一篇。
7. 索引 `anomalies`、`not_reported`、`conflicts` 都已写入 `uncertainties`。
8. 终检：`python scripts/check_and_build.py` 退出码为 0；`graph.svg` 与 `graph_preview.png` 已生成且能在图片查看器里打开；`graph.dot` 能被 `dot -Tsvg` 渲染。

与“不用本 Skill”的对照方法（供复核，不代替平台评测）：拿同一份输入分别让基础 Agent 和加载本 Skill 的 Agent 各做一遍，逐项比较——
① 抽出的每个节点、每条边是否带 `source_id + paragraph_id + 逐字引文`，且引文能在原文命中（本 Skill 的 `validation_report.json` 给出机器核验数）；
② 是否出现跨篇的错误合并或把两篇的条件/数值合成一个结论（看 `alignment_report.json` 的 merges / not_merged 是否都有理由）；
③ 查询是否在图谱上真实执行并有结果子图（`queries.json`），无结果的是否如实标注；
④ 完成一次构建与 3 个查询各用了多少次工具调用、是否需要返工。

## 9. 本地复现示例

```bash
# 1) 准备两篇公开论文（CC BY 4.0）的 JATS XML 与 case.json，放到 cases/A_manifest_split/
# 2) 一键启动
python scripts/start.py --input cases/A_manifest_split --work work --out output
# 3) 写草稿到 work/，然后
python scripts/check_and_build.py --work work --out output
# 4) 增量
python scripts/check_and_build.py --work work --out output --base-graph output/graph.json
# 5) 自测（生成测试语料并跑全部用例，不联网）
python tests/run_tests.py tmp
```

`examples/` 里放了用同样两篇论文写好的草稿与输出，可直接用第 3 步的命令复现。
