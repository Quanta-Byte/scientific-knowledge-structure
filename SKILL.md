---
name: literature-knowledge-graph
description: 从一篇或多篇论文正文构建带原文证据的文献知识图谱，并真正在图谱上执行查询。用于：文献知识图谱构建、实体与关系抽取、跨篇实体对齐（别名/缩写/同名冲突的合并与不合并）、证据绑定（来源+段落ID+逐字引文）、图谱查询与可读导出、新论文加入时的增量更新。输入是 /input 下的 case.json、task.md、corpus-manifest.json 与论文材料；输出 /app/output/result.json 及 graph.json / graph.md / csv / dot。knowledge graph, entity-relation extraction, entity alignment, evidence binding, graph query, incremental update.
---

# 文献知识图谱构建（literature-knowledge-graph）

把论文正文变成**能回到原文核对**的知识图谱：每个节点、每条边都有 `source_id + paragraph_id + 逐字引文`；
跨篇只合并确实是同一对象的**概念**，实例（样本、模型实例、数据集、结果、结论）各归其文；查询由脚本在图谱上真实执行。

只依赖 Python 3 标准库。下文 `<skill>` 指本 SKILL.md 所在目录（评测环境为 `/skills/weekly-skill`），
脚本一律用 `python3 <skill>/scripts/<脚本名>.py` 调用（没有 `python3` 时用 `python`）。默认路径：输入 `/input`，工作目录 `/app/work`，输出 `/app/output`。

## 交付物

`/app/output/result.json`（含 `case_id` 与 output_contract 的全部字段、`status`、证据、不确定性、变更记录），
以及同目录的 `graph.json`（机器可读）、`graph.md`（人可读，含 Mermaid 关系图）、`graph.svg` / `graph_preview.png`（真实渲染的预览图）、
`graph.dot`、`nodes.csv`、`edges.csv`、`queries.json`、`alignment_report.json`、`validation_report.json`。全部由 `check_and_build.py` 生成，不要手写。

`examples/` 里的草稿和输出来自两篇公开的演示论文，只用来说明格式与流程；评测案例的内容不同，其中的节点 id、引文、查询一律不能照搬。

## 流程（约 10–14 次工具调用，全程不超过 20 次；预算 64 次请求 / 900 秒 / 单次响应 16384 token）

**省着用预算**：每次工具调用的输出都算进上下文，`--show` 一次不超过 6 段；每次写文件不超过约 6KB（约 2000 token）；
不通读 `references/`，只在报错时按错误码查 `schema.md` 的对照表。

1. **启动**：`python3 <skill>/scripts/start.py`
   一次拿到：`case_id`、输出契约字段、task.md 的相关句子、每篇论文的来源与段落数、索引异常、跨篇同名候选、段落清单。
   它已经建好 `work/paragraphs.jsonl` 与 `corpus_<S?>.md`，并先落了一份诚实的 partial `result.json`。
   退出码 3 = 输入里抽不到正文 → 见「异常处理」。
   **脚本本身报错跑不起来时**（解释器缺失、ImportError 等）：把报错原文记下来，按 `references/schema.md` 的 `result.json` 结构
   **手写一份最小的** `/app/output/result.json`（`case_id`、`status: "cannot_determine"`、`status_reason` 写明脚本报错，
   其余契约字段给空值），再靠直接阅读材料尽量补 `graph` 的内容。任何时候 `/app/output/result.json` 都必须存在且是合法 JSON。
2. **定范围**：读简报里的 `task_md.focus_sentences` 与 `output_contract`。task.md 若点名了实体类型、关系类型或要回答的问题，
   草稿和 `queries.json` 必须覆盖它们；没点名的按下文默认词表。把点名项抄进边界文件的 `task_requirements`
   （`node_types` / `relations` / `min_queries` / `cross_source_query`），第 6 步输出的 `coverage` 会逐项报告是否覆盖。
3. **读原文**（每篇 1–2 次）：`grep_corpus.py --show p01 p02 p03 p04 --source S1`（摘要四段），再用 `--pattern "regex"` 定位方法、数据集、结果、结论所在段落并 `--show` 全文。
   证据只能从这些输出里**逐字复制**。公式被线性化时用 `--raw S2:p12` 看原始 `<p>` 再引用。
4. **逐篇写草稿**：每篇一个 `work/graph_part_S1.json`、`work/graph_part_S2.json`（节点 + 边，格式见下）。
   单次输出有长度上限，所以按篇分开写；每篇超过约 15 个节点时拆成 `graph_part_S1a.json` / `graph_part_S1b.json`（每个文件不超过约 6KB），
   脚本会按文件名顺序合并。每篇 12–30 个节点，题面点名的每类实体在提到它的论文里至少 1 个；每个节点 1 条短引文（不超过 25 词），
   把篇幅留给覆盖面而不是长描述。
   先写完一篇就跑一次第 6 步，早落盘、早纠错。
5. **写边界与查询**：`work/graph_part_S0_boundaries.json`（`not_merged` / `not_reported` / `conflicts` / `uncertainties` / `task_requirements`）和
   `work/queries.json`（至少 3 个查询，其中至少 1 个跨篇）。
6. **校验并构建**：`python3 <skill>/scripts/check_and_build.py`
   退出码 0 = 无 error；2 = 有 error，按 stdout 的 `issues` 或 `validation_report.json` 逐条改草稿后重跑。
   **最多改 2 轮**：第 2 轮后仍有 error，就直接删掉报错的节点或边再构建（被删的写进 `not_reported`），不要反复重试；
   此时 `status` 如实为 `partial` 也是合格的结果。
7. **收尾自查**：`result.json` 顶层是否有全部契约字段且不为 `null`、`case_id` 是否正确、`status` 是否诚实
   （`success` 无 error；`partial` 有未通过项或覆盖不全；`cannot_determine` 做不了）；`coverage` 里是否还有 `missing`
   （有就补节点/边，或写进 `not_reported` 说明论文里没有）；`graph_preview.png` 与 `graph.svg` 是否已生成。若简报的 `need_contract_extra` 非空，
   写 `work/contract_extra.json`（字段名 → 内容，可写 `{"$file": "相对 work 的路径"}`）后再跑一次第 6 步。

## 草稿格式（最小模板）

```json
{"source_id": "S1",
 "nodes": [
  {"id": "S1_bertspan", "type": "method", "scope": "instance", "name": "BERT-Span",
   "aliases": ["BERT-Span model"], "description": "S1 提出的模型：BERT 编码 + Span 解码",
   "attribution": "author",
   "evidence": [{"paragraph_id": "p02", "quote": "we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recognition task"}]},
  {"id": "S1_bert", "type": "method", "scope": "concept", "name": "BERT", "attribution": "author",
   "evidence": [{"paragraph_id": "p13", "quote": "BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)"}]}
 ],
 "edges": [
  {"id": "S1_e1", "from": "S1_bertspan", "to": "S1_bert", "relation": "uses", "attribution": "author",
   "evidence": [{"paragraph_id": "p07", "quote": "we combine the features of BERT and span to construct the BERT-Span model"}]}
 ]}
```

- **节点**：`type` ∈ researcher / material / method / task / metric / dataset / result / conclusion；`name` 用原文写法（结果、结论可取原文短语）；
  `scope`：`instance`（本文特有的样品、模型实例、数据集、结果、结论、研究者）或 `concept`（通用方法、任务、指标、材料类别）。
  跨篇同名概念在**后写的那篇**里用 `"merge_into": "<保留方节点id>"` 加 `"merge_basis": {"basis_type": "same_definition", "reason": "凭什么"}`。
- **边**：`relation` ∈ addresses / uses / evaluated_on / measured_by / compared_with / outperforms / supports / contradicts /
  composed_of / instance_of / authored_by / reported_in；`outperforms` 必须写 `conditions`（数据集、指标、设置）；
  原文只是推测时写 `"modality": "hedged"`；转述被引工作时 `attribution: "cited"`。
- 论文节点 `P_S1` 与作者节点 `R_S1_1…` 由脚本按语料清单自动生成，不要手写。

字段全表、关系方向约束、查询写法、错误码对照见 `references/schema.md`；脚本参数与输出说明见 `references/usage.md`；
可直接改用的查询模板见 `references/query_templates.md`；一份完整示例（两篇 CC BY 公开论文的草稿与输出）见 `examples/`；自测见 `tests/`。

## 硬规则（校验脚本会拦，人工评审也会看）

- **引文逐字**：`quote` 必须在所指 `paragraph_id` 的正文里逐字出现（忽略空白、大小写与连字符），不改写、不拼接两句、不翻译。
- **名称有据**：节点的 `name` 或某个 `alias` 必须出现在它在该篇的某条证据引文里；各篇写法不同就加别名。
- **边不跨篇**：边的证据必须出自两端节点都出现的那篇论文。两篇各自的模型实例、数据集、结果之间**不能直接连边**，
  只能各自 `instance_of` 到共享概念，或写进 `not_merged` 说明为什么不能比。
- **只合并概念**：跨篇只允许 concept 并入 concept，且必须写依据；研究者跨篇合并还需 `same_identifier` / `same_affiliation`。
  相同通用术语（dataset、BERT、F1）不代表同一样品、模型实例或数据集。
- **同篇多格式不算证据**：同一篇的 JSON 与 XML 是同一篇，不能当作“两篇都提到”。
- **同名必处置**：同名的两个节点要么 `merge_into`，要么写进 `not_merged` 并给理由；不强迫每个别名都合并。
- **不造数**：图像、表格、补充材料里的数值正文没有就不写；未报告的进 `not_reported`；材料内互相矛盾的说法进 `conflicts`。
- **位置如实**：`paragraph_id` 是材料自带的段落标识，不是 PDF 页码；不要把自建编号说成原文页码。
- **区分自述与转述**：本文作者的实验写 `attribution: author`，转述他人工作写 `cited`，数值不可混为一谈。

## 查询（`work/queries.json`）

```json
{"queries": [
 {"id": "Q1", "question": "两篇共享了哪些概念？", "type": "shared_across_sources", "params": {"types": ["method", "metric"]},
  "answer": "一句话结论", "cited": ["S1_bert", "S1_f1"]},
 {"id": "Q2", "question": "两篇的模型谁更好？", "type": "compare", "params": {"a": "BERT-Span", "b": "BERT-based tourism named entity recognition model"},
  "status": "cannot_determine", "reason": "两篇没有在同一数据集上的对比，图谱里没有直接关系边"}
]}
```

类型：`neighbors` / `subgraph` / `path` / `by_type` / `shared_across_sources` / `compare` / `evidence_of` / `search`。
`answer` 里的数值必须来自结果子图的证据；`cited` 只能列结果子图里的节点或边 id。查不到就如实写 `no_result` / `cannot_determine` 并给 `reason`，不要硬答。

## 增量更新（题目要求“加入新论文”时）

`python3 <skill>/scripts/check_and_build.py --base-graph <旧输出目录>/graph.json`
既有节点与编号原样保留；旧草稿若已并入会自动跳过；新论文的实体默认是新增节点，确属同一概念时用 `merge_into` 并入既有节点并写依据；
与既有结果方向相反或矛盾的关系不合并数值，记入 `update_report.json` 的 `conflicts_with_base`。

## 异常处理

| 情况 | 处置 |
|-|-|
| 输入缺文件、case.json 损坏、材料为空 | 简报与 `anomalies` 会列出；能做多少做多少，`status` 用 `partial`，缺什么写进 `not_reported` 与 `status_reason` |
| PDF 抽不出文本（扫描件） | 索引给出 `pdf_extract_unavailable` / `pdf_low_text_pages`；不要凭常识补内容，相关部分记 `cannot_determine` |
| 只识别出一篇论文 | 无跨篇对齐可言：图谱只含该篇，`not_reported` 写明“材料中只有一篇可读”，不要伪造第二篇 |
| 来源归属是推断的（`mapping_confidence: low`） | 先核对 `corpus_<S?>.md` 题头与正文是否对应；不对就用 `build_index.py --input /input --source-map '{"文件名": "source_id"}'` 重跑（也可给一个 JSON 文件路径） |
| 论文文件被当成题面/说明跳过（简报 `input_files` 里 `role` 不对） | `build_index.py --input /input --include <文件名>` 强制按材料处理 |
| 引文对不上（`E_QUOTE_*`） | 重新 `--show` 该段，逐字复制；跨段的两句拆成两条证据 |
| 同名冲突（`E_DUP_NODE` / `W_UNRESOLVED_COLLISION`） | 是同一概念就 `merge_into` + 依据；不是就写 `not_merged` + 理由 |
| 查询为空（`E_QUERY_EMPTY`） | 如实改 `no_result` 并写 `reason`，这本身就是有效结果 |
| 时间或请求不够 | 保证已有一份 `result.json`（`start.py` 已落 partial）；优先完成 S1 草稿 + 3 个查询 + 边界文件，其余在 `status_reason` 写明未覆盖范围 |

## 适用范围与限制

适合 1–5 篇全文可读的论文（JSON 段落、JATS XML、纯文本、可抽文本的 PDF）。
机器能核验的是“引文是否逐字、两端是否同源、合并是否有依据”；实体类型是否恰当、概括是否忠实仍靠阅读判断，脚本只提示不替代。
不处理图像、表格像素与补充附件里的数值。
