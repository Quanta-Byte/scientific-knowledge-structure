# 查询模板（可直接改用）

查询写在 `work/queries.json`，由 `check_and_build.py` 在构建好的图谱上**真实执行**；下面的例子取自 `examples/`（两篇 NER 论文），
节点 id、名称换成你的即可。`start` / `a` / `b` / `from` / `to` 可以写节点 id，也可以写节点名（同名时必须用 id）。

## 通用写法

```json
{"queries": [
  {"id": "Q1", "question": "……", "type": "neighbors", "params": {},
   "status": "answered", "answer": "一句话结论，数值必须来自结果子图的证据", "cited": ["结果子图里的节点或边id"],
   "unresolved": [{"description": "这个问题里图谱答不了的部分", "reason": "为什么"}]}
]}
```

- `status` 可省略：有结果记 `answered`，没结果记 `no_result`；`no_result` / `cannot_determine` 必须写 `reason`。
- `cited` 只能列该查询结果子图里的 id，列了外面的会报 `E_CITED_OUTSIDE`。
- `answer` 里出现的数值若不在结果子图的证据或边的条件里，会报 `W_ANSWER_NUMBERS`。
- 至少 3 个查询、其中至少 1 个跨篇是题面底线；建议再放 1 个 `evidence_of`（展示可核验）和 1 个如实的 `no_result` / `cannot_determine`（展示边界）。

## 模板

### 1. neighbors：某节点的出边邻居（一篇论文的方法用了什么、解决什么、在哪评测、优于谁）

```json
{"id": "Q1", "question": "S1 的 BERT-Span 直接使用了哪些方法、解决什么任务、在哪个数据集上评测、优于哪些基线？",
 "type": "neighbors", "params": {"start": "S1_bertspan", "depth": 1, "direction": "out",
                                 "relations": ["uses", "addresses", "evaluated_on", "outperforms"]},
 "answer": "……", "cited": ["…"]}
```

`depth` 1–3；`direction` = out / in / both；`types` 可限定邻居类型。查“谁用了某概念”用 `"direction": "in"`：

```json
{"id": "Q2", "question": "哪些结果是由 F1 度量的？",
 "type": "neighbors", "params": {"start": "S1_f1", "depth": 1, "direction": "in", "relations": ["measured_by"]}}
```

### 2. subgraph：从一个或多个起点出发的小子图

```json
{"id": "Q3", "question": "围绕两篇各自的数据集，各自有哪些评测关系？",
 "type": "subgraph", "params": {"start": ["S1_corpus", "S2_data"], "depth": 2, "relations": ["evaluated_on", "measured_by"]}}
```

### 3. path：两个节点之间怎么连着（跨篇时往往只经过共享概念）

```json
{"id": "Q4", "question": "S1 的训练集扩充结果与 S2 的平均 F1 结果在图谱中通过什么路径相连？",
 "type": "path", "params": {"from": "S1_res2", "to": "S2_res", "max_depth": 4},
 "answer": "路径只经过共享的指标概念 F1；这只是共用指标，不构成两个结果可比的证据。"}
```

不通时结果里只有两端节点、没有边——答案里要写“不连通”。`max_depth` 最大 4。

### 4. by_type：某类型（可限某几篇）的节点

```json
{"id": "Q5", "question": "S2 登记了哪些数据集与结果？",
 "type": "by_type", "params": {"types": ["dataset", "result"], "sources": ["S2"], "with_edges": true}}
```

没有就如实写：`"status": "no_result", "reason": "两篇都是文本 NER 研究，正文没有报告物理材料、样品或试剂"`。

### 5. shared_across_sources（= cross_paper）：跨篇共享的概念

```json
{"id": "Q6", "question": "两篇论文之间共享了哪些方法、任务和指标概念？",
 "type": "shared_across_sources", "params": {"types": ["method", "task", "metric"]},
 "answer": "共享四个概念……共享的只有概念，没有任何数据集、模型实例或结果跨篇共享。"}
```

只返回 `scope: concept` 且在两篇及以上都有证据的节点。

### 6. compare：两个对象之间有没有直接关系

```json
{"id": "Q7", "question": "两篇各自的模型在图谱中有没有直接比较关系？",
 "type": "compare", "params": {"a": "S1_bertspan", "b": "S2_model"},
 "answer": "没有直接关系边：两个模型只通过共同使用的方法概念 BERT 相连……"}
```

有直接边时结果是两端 + 这些边；没有直接边时带上各自一跳邻居，用来说明“只通过哪些概念相连”。
题目问“谁更好”而两篇没有同数据集对比时，用 `cannot_determine` 并写 `reason`。

### 7. evidence_of：某节点或某条边的原文证据

```json
{"id": "Q8", "question": "“BERT-Span 优于 BERT-softmax”这条关系的原文证据是什么？",
 "type": "evidence_of", "params": {"edge": "S1_e_out_soft"}}
```

`params` 用 `node` 或 `edge` 二选一。

### 8. search：按关键词找节点

```json
{"id": "Q9", "question": "图谱中与 CRF 相关的节点有哪些？",
 "type": "search", "params": {"term": "CRF"}}
```

匹配名称、别名、说明；结果里要区分概念、本文实例与转述的被引结果（看节点的 `scope` 与 `attribution`）。

### 9. 论文与作者（脚本自动生成的节点）

```json
{"id": "Q10", "question": "S1 这篇论文在图谱中登记了哪些作者？",
 "type": "neighbors", "params": {"start": "P_S1", "depth": 1, "direction": "out", "relations": ["authored_by"]},
 "answer": "四位作者……（来自语料清单，非正文段落）"}
```

论文节点 id 是 `P_S1`、`P_S2`，作者节点是 `R_S1_1…`；这类节点的证据位置标为 `manifest`，不是正文段落。

## 结果怎么看

`queries.json` 里每个查询都有：`status`、`answer`、`reason`、`cited`、`nodes` / `edges`（结果子图的精简版）、`evidence`（逐条带 `S1:p42` 位置与引文）、
`unresolved`、`evidence_truncated`（证据太多时只保留前若干条，完整证据在 `graph.json`）。
