# 草稿与输出格式（schema）

`check_and_build.py` 读取 `work/graph_part*.json`（按文件名顺序合并）、`work/queries.json`、可选的 `work/contract_extra.json`，
产出 `result.json` 与图谱文件。本文列出全部字段。所有“引文”都指**逐字复制**的原文片段。

## 1. 草稿文件 `work/graph_part_<标签>.json`

```json
{
  "source_id": "S1",                  // 本份草稿内证据的默认来源；可用 S1/S2 或清单里的 source_id / DOI
  "status": "success",                // 可选：success | partial | cannot_determine | refused（给出时须配 status_reason）
  "status_reason": "……",
  "relation_extensions": {            // 可选：题面要求而词表没有的关系
    "cites": {"from": ["result", "conclusion"], "to": ["result", "conclusion"], "description": "引用/沿用他人结果"}
  },
  "nodes": [ … ], "edges": [ … ], "merges": [ … ], "not_merged": [ … ],
  "not_reported": [ … ], "conflicts": [ … ], "uncertainties": [ … ], "notes": [ … ]
}
```

这些键可以分散在多份草稿里（例如 `graph_part_S0_boundaries.json` 只放 `not_merged` / `not_reported` / `conflicts` / `uncertainties`），
脚本会把同名列表拼接。节点 id 建议 `S1_…` / `S2_…` 前缀，避免跨草稿撞号。
另可放一个 `task_requirements` 对象（多份草稿都有时合并）：`{"node_types": [...题面点名的实体类型], "relations": [...题面点名的关系类型], "min_queries": 3, "cross_source_query": true}`。
脚本据此统计覆盖度写进 `result.json` 的 `coverage`：没覆盖的类型若已在 `not_reported` 里说明则记 `not_in_material`，否则给出 `W_COVERAGE` 警告。

### 1.1 节点

| 字段 | 必填 | 说明 |
|-|-|-|
| `id` | 建议 | 稳定标识；不写则自动编 `N001…`。查询、边、合并都用它引用 |
| `type` | 是 | `researcher` `material` `method` `task` `metric` `dataset` `result` `conclusion` |
| `name` | 是 | 原文中的写法。结果、结论这类没有专名的，取原文里能代表它的短语（如 `average F1-score of 0.80`） |
| `scope` | 否 | `concept`（通用对象，可跨篇）或 `instance`（本文特有）。默认：dataset / result / conclusion / researcher = instance，其余 = concept |
| `aliases` | 否 | 该对象在原文里的其他写法（缩写、全称、大小写变体）。必须真的出现在证据里 |
| `description` | 建议 | 用一句话说明它是什么、适用条件是什么；不要写证据里没有的数值 |
| `attribution` | 建议 | `author`（本文作者的工作）/ `cited`（转述被引工作）/ `mixed` |
| `evidence` | 是 | 证据列表，见 1.4。每个来源至少一条 |
| `merge_into` | 否 | 并入哪个节点（节点 id）。被并方的别名、证据会并到保留方 |
| `merge_basis` | 合并时必填 | `{"basis_type": "…", "reason": "凭什么认为是同一对象（引用两篇的原句位置）"}`；`basis_type` ∈ same_full_name / same_definition / same_identifier / same_affiliation / context_compatible / other |

### 1.2 边

| 字段 | 必填 | 说明 |
|-|-|-|
| `id` | 建议 | 边标识，供查询 `evidence_of` 与 `cited` 引用 |
| `from` / `to` | 是 | 节点 id，也可写节点名或 `{"name": "…", "source_id": "S1"}`（同名时必须用 id） |
| `relation` | 是 | 见 1.3 |
| `conditions` | `outperforms` 必填 | 适用条件：数据集、指标、设置。其中出现的数值必须能在证据引文里找到 |
| `attribution` | 建议 | `author` / `cited` / `mixed` |
| `modality` | 否 | `asserted`（原文明确断言，默认）或 `hedged`（原文只是推测、设想、未来工作） |
| `evidence` | 是 | 见 1.4。证据的来源必须是两端节点都出现的那篇论文 |

边还有脚本给出的 `strength`：`direct`（同一条引文里两端都出现）、`same_paragraph`（同段不同句）、`indirect`（两端不在同一段，会给出警告）。
`indirect` 的边要么补一句两端同现的原文，要么在边上写 `"indirect_reason": "原文这里用 the model 指代 S2_model，用 BERT-base-cased 指代 S2_cased"` 说明指代关系（写了就不再警告，结果里仍标 `indirect`）。

### 1.3 关系词表（方向与端点类型是硬约束）

| relation | from → to | 含义 |
|-|-|-|
| `addresses` | method → task | 方法用于解决某任务 |
| `uses` | method → method / material / dataset / metric | 方法使用某工具、材料、数据或指标 |
| `evaluated_on` | method 或 result → dataset | 在数据集上评测 |
| `measured_by` | result → metric | 结果由某指标度量 |
| `compared_with` | method / result / conclusion → 同三类 | 与……作比较 |
| `outperforms` | method 或 result → method 或 result | 优于（必须写条件） |
| `supports` | result → conclusion | 结果支持某结论 |
| `contradicts` | result / conclusion → result / conclusion | 与……相矛盾 |
| `composed_of` | material / method / dataset → 同三类 | 由……组成 |
| `instance_of` | instance → 同类型 concept | 本文特有实例隶属于通用概念 |
| `authored_by` | paper → researcher | 论文作者（脚本按清单自动生成） |
| `reported_in` | result / conclusion / dataset → paper | 出自某论文（脚本对 instance 自动生成） |

### 1.4 证据

四种写法等价，脚本会核验 `quote` 是否在 `source_id:paragraph_id` 的正文里逐字出现（忽略空白、大小写、连字符；归一化后 6–600 字符）：

```json
{"paragraph_id": "p42", "quote": "……"}                          // source_id 取草稿顶层默认值
{"source_id": "S2", "paragraph_id": "p24", "quote": "……"}
["S2", "p24", "……"]
"……"                                                             // source_id、paragraph_id 都取草稿顶层默认值
```

可选 `"attribution": "author|cited"` 标在单条证据上，说明这句是本文作者的陈述还是转述他人。
`paragraph_id` 是材料自带的段落标识（JATS 段落 ID 等），不是 PDF 页码；索引里 `synthetic_id=true` 的编号是脚本按“小节 id-p序号”自建的，结果里会标为 `synthetic_index`。

### 1.5 合并与不合并

- 节点内 `merge_into` + `merge_basis`，或在 `merges` 列表里写 `{"a": "被并方", "b": "保留方", "basis_type": "…", "reason": "…"}`。
- 允许：同类型节点；跨篇时双方都必须是 `concept`；跨篇研究者还需 `basis_type` 为 `same_identifier`（如 ORCID）或 `same_affiliation`（有证据）。
- 不允许：把一篇的样本、模型实例、数据集、结果、结论并入另一篇；类型不同的同名对象；没有 `reason` 的合并；并入成环。
- `not_merged`：`{"a": "S1_corpus", "b": "S2_data", "reason": "为什么不合并"}`。`a` / `b` 可以是节点 id、节点名，
  或 `{"name": "dataset", "source_id": "S1"}`（表示“某篇里的一个提法”，不要求已建成节点；该名称必须真的在那篇正文出现）。

### 1.6 边界记录

`not_reported`、`conflicts`、`uncertainties`、`notes` 都是字符串（或对象）列表，原样进入 `result.json` 的 `uncertainties` 与 `alignment`：

- `not_reported`：正文没有、图谱也没记的内容（例如“绝对 F1 只在图中，正文无数值”）。写清是哪一篇缺什么。
- `conflicts`：同一份材料内部互相矛盾的陈述。
- `uncertainties`：评测协议差异、合并依据的适用范围、无法由图谱判断的问题。

## 2. 查询 `work/queries.json`

```json
{"queries": [{"id": "Q1", "question": "……", "type": "neighbors", "params": {}, "status": "answered",
              "answer": "……", "cited": ["节点或边的id"], "unresolved": [{"description": "……", "reason": "……"}]}]}
```

| type | params | 返回 |
|-|-|-|
| `neighbors` / `subgraph` | `start`（节点，或列表）、`depth` 1–3、`relations`、`direction` out/in/both、`types` | 从起点出发的邻居与走过的边 |
| `path` | `from`、`to`、`max_depth` ≤ 4 | 两节点间的最短路径上的节点与边；不通则只有两端、没有边 |
| `by_type` | `types`、`sources`、`with_edges` | 某类型（某几篇）的节点 |
| `shared_across_sources` / `cross_paper` | `types` | 出现在两篇及以上的 concept 节点 |
| `compare` | `a`、`b` | 两节点间的直接边；没有直接边时带上各自一跳邻居，用来说明“只通过哪些概念相连” |
| `evidence_of` | `node` 或 `edge` | 该节点/边的全部证据 |
| `search` | `term` | 名称、别名、说明里包含该词的节点 |

`status`：`answered`（有结果）、`no_result`（图谱上确实没有）、`cannot_determine`（图谱无法回答）；后两者必须写 `reason`。
声明 `answered` 但结果为空会被判错。`answer` 中的数值必须能在结果子图的证据或条件里找到；`cited` 只能是结果子图里的 id。

## 3. 契约字段补齐 `work/contract_extra.json`

脚本会把 `result.json` 的内容按字段名自动映射到 output_contract 的字段（case_id / status / graph / nodes / edges / queries /
alignment / evidence / uncertainties / validation / files 等）。简报里 `need_contract_extra` 列出的是无法自动映射的字段，
按字段名给出内容即可覆盖或补齐：

```json
{"summary": "一段文字", "extra_table": {"$file": "my_table.json"}}
```

## 4. 输出文件

| 文件 | 内容 |
|-|-|
| `result.json` | 主结果：`case_id`、`status` / `status_reason`、契约字段按原名各放一份（如 `graph`、`queries`、`alignment`、`evidence`、`uncertainties`）、`graph_summary`、`validation`、`change_records`、`contract_field_names`、`unmapped_contract_fields`。其中 `queries[].nodes` / `edges` 是结果子图的 id 列表，完整对象在 `queries.json` |
| `graph.json` | 图谱本体：来源、实体与关系类型定义、节点、边、合并与不合并记录、同名冲突、统计 |
| `graph.md` | 人可读版：按论文分组的节点与原文短引、按关系分组的边与条件、查询结果、边界记录、校验计数、Mermaid 关系图 |
| `graph.dot` | Graphviz DOT，可直接渲染 |
| `graph.svg` / `graph_preview.png` | 真实渲染的预览图（脚本自带绘制器，不依赖 Graphviz）：按实体类型分列，跨篇共享的概念加黑框。SVG 带完整名称可编辑，PNG 是缩略图、标节点 id |
| `nodes.csv` / `edges.csv` | 表格版，含段落定位（`S1:p42`）与首条引文 |
| `queries.json` | 每个查询的参数、状态、结果子图、证据 |
| `alignment_report.json` | 合并、不合并、同名冲突、近似名、跨篇同名候选 |
| `validation_report.json` | 全部 error / warning，逐条带 `ref`（出问题的节点或边 id） |
| `update_report.json` | 仅增量模式：`id_stability` / `lost_node_ids`、`added_nodes` / `added_edges`、`merged_into_existing`、`conflicts_with_base`、`new_not_merged`、`drafts_already_in_base_skipped` |

## 5. 校验信息对照

error 会让退出码变 2、`status` 变 `partial`，对应的节点/边不会进入图谱；warning 不拦截，但应逐条看过。

| 代码 | 含义 | 改法 |
|-|-|-|
| `E_DRAFT_JSON` | 草稿不是合法 JSON | 修正语法（常见：多余逗号、引号未转义） |
| `E_QUOTE_NOT_FOUND` | 引文未在该段逐字命中 | 重新 `--show` 该段，逐字复制；不要合并两句 |
| `E_QUOTE_OTHER_SOURCE` | 引文在另一篇 / 另一段 | 改正 `source_id` 或 `paragraph_id` |
| `E_QUOTE_LEN` | 引文归一化后不在 6–600 字符 | 取更完整或更短的原文片段 |
| `E_SOURCE_UNKNOWN` / `E_EVIDENCE_*` | 缺来源、缺段落、缺引文或格式不对 | 按第 1.4 节的写法补齐 |
| `E_NODE_TYPE` / `E_NODE_SCOPE` / `E_NODE_NAME` / `E_NODE_NO_EVIDENCE` | 节点字段不合规 | 按第 1.1 节 |
| `E_NAME_NOT_IN_EVIDENCE` | 名称和别名在该篇证据里都没出现 | 把该篇的写法加入 `aliases`，或改 `name` |
| `E_INSTANCE_MULTI_SOURCE` | instance 节点在两篇都有正文证据 | 拆成两篇各自的 instance，或改为 concept |
| `E_DUP_ID` / `E_EDGE_DUP_ID` | id 重复 | 每份草稿用不同前缀 |
| `E_RELATION_UNKNOWN` | 关系不在词表 | 换用词表内的关系，或在 `relation_extensions` 里声明 |
| `E_RELATION_TYPE` / `E_SELF_LOOP` / `E_INSTANCE_OF` | 方向、端点类型、scope 不合规 | 按第 1.3 节调整方向或节点 scope |
| `E_EDGE_NO_EVIDENCE` / `E_EDGE_SOURCE` | 边没有证据，或证据不是两端共有的那篇 | 补同源证据；两篇各自的实例之间不要连边 |
| `E_MERGE_INSTANCE` / `E_MERGE_TYPE` / `E_MERGE_NO_BASIS` / `E_MERGE_RESEARCHER` / `E_MERGE_CYCLE` / `E_MERGE_CONFLICT` / `E_MERGE_REWRITES_BASE` | 合并不合规 | 按第 1.5 节 |
| `E_DUP_NODE` / `W_UNRESOLVED_COLLISION` / `W_SIMILAR_NAME` | 同名或近似名没有处置 | `merge_into` + 依据，或 `not_merged` + 理由 |
| `E_NOT_MERGED_NO_REASON` / `E_NOT_MERGED_FORM` / `E_NOT_MERGED_UNSUPPORTED` | `not_merged` 写法不对或名称不在该篇出现 | 按第 1.5 节 |
| `E_QUERY_EMPTY` / `E_QUERY_NOT_EMPTY` / `E_QUERY_REASON` / `E_QUERY_TYPE` / `E_QUERY_*_NOT_FOUND` | 查询声明与执行结果不符 | 如实改 `status`，改参数，改用存在的节点 id |
| `E_CITED_OUTSIDE` | `cited` 引用了结果子图之外的 id | 只列结果里的 id |
| `E_ID_COLLISION_BASE` | 仅增量模式：新草稿的节点 id 与既有图谱重复但内容不同 | 是新对象就换 id；确属同一对象就删掉新草稿里的重复节点 |
| `E_NO_NODES` | 没有任何通过校验的节点 | 先修节点的 error |
| `W_EDGE_INDIRECT` | 两端没有在同一条引文里出现 | 补一句两端同现的原文；原文确实只用代词/简称提到一端时写 `indirect_reason` |
| `W_NO_CONDITION` / `W_NUMBERS` / `W_ANSWER_NUMBERS` | 缺条件，或条件、答案里的数值在证据里找不到 | 补 `conditions`；把含该数值的原文加进证据 |
| `W_HEDGED` | 证据带推测措辞 | 原文只是推测就标 `modality: hedged` |
| `W_COVERAGE` | 题面点名的实体类型 / 关系类型 / 查询数量 / 跨篇查询没有覆盖 | 论文里确有就补节点/边或查询；确无就在 `not_reported` 里写明“论文未涉及 <类型>”，脚本会改记为 `not_in_material` |
| `W_ATTRIBUTION` / `W_MODALITY` / `W_MERGE_BASIS_TYPE` / `W_FEW_QUERIES` | 建议性提示 | 按提示补字段 |
