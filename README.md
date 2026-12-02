# literature-knowledge-graph

把一篇或多篇论文的正文变成**能回到原文核对**的知识图谱，并真正在图谱上执行查询。

- 每个节点、每条边都带 `source_id + paragraph_id + 逐字引文`，脚本逐条核验引文是否在原文命中；
- 跨篇只合并确实是同一对象的**概念**（必须写依据），样本、模型实例、数据集、结果各归其文，不合并的写明理由；
- 查询由脚本在图谱上执行，给出结果子图与证据；查不到就如实写 `no_result` / `cannot_determine`；
- 新论文加入时可增量更新：既有节点与编号保留，新增、并入、冲突分别记录。

仅依赖 Python 3.8+ 标准库。版本 1.1.0（schema `literature-knowledge-graph/v1`）。

## 更新记录

| 版本 | 改动 |
|-|-|
| 1.1.0 | 新增 `task_requirements` 与 `coverage`：对照题面点名的实体类型、关系类型、查询数量与跨篇查询逐项报告覆盖情况；节点数量目标提高到每篇 12–30 个；`result.json` 去掉重复的图谱副本（体积约为原来的四分之一） |
| 1.0.0 | 首个版本：索引、草稿核验、图谱构建、8 类查询、跨篇对齐与增量更新 |

> `examples/` 里的草稿和输出来自两篇公开的演示论文，只是示例，不是评测案例的答案。

## 目录

```
SKILL.md                     Skill 入口：用途、流程、草稿格式、硬规则、异常处理（Agent 读这一份即可上手）
scripts/
  start.py                   一步启动：建索引 + 输出简报
  build_index.py             从 JSON / JATS XML / 文本 / PDF 认段落、判归属、去重
  grep_corpus.py             定位与阅读原文（outline / pattern / show / range / raw）
  check_and_build.py         校验草稿、执行查询、生成全部输出
  inspect_case.py            查看 case.json 结构与契约字段
  kg_lib.py  kg_render.py    共享库；预览图绘制（自带点阵字体与 PNG 编码）
references/
  schema.md                  草稿与输出格式、关系方向约束、证据写法、查询参数、错误码对照
  usage.md                   各脚本参数、输出说明、环境、增量更新、限制、失败处理、自查与对照方法
  query_templates.md         可直接改用的查询模板
examples/                    最小调用示例：简报、草稿、输出（均为示例）
tests/                       自测：7 种输入形态、19 项异常草稿、7 项增量更新
GITHUB_URL.txt               本作品的 GitHub 链接
```

## 快速开始

```bash
python scripts/start.py                 # 默认读 /input，写 /app/work 与 /app/output
# 按 SKILL.md 写 work/graph_part_S1.json、graph_part_S2.json、graph_part_S0_boundaries.json、queries.json
python scripts/check_and_build.py       # 退出码 0 = 无 error；2 = 按 validation_report.json 修改后重跑
```

输出：`result.json`（含 `case_id` 与 output_contract 全部字段）、`graph.json`、`graph.md`、`graph.svg`、`graph_preview.png`、
`graph.dot`、`nodes.csv`、`edges.csv`、`queries.json`、`alignment_report.json`、`validation_report.json`。

本地试用（不联网）：见 `examples/README.md`；自测：`python tests/run_tests.py`。

## 方法

1. **索引**：`build_index.py` 递归读取任意嵌套的 JSON、JATS XML、纯文本和 PDF（需 PyMuPDF），认出段落并判断每段属于哪篇论文
   （语料清单 → 段级/上层标记 → 文件名 → 位置），同一篇的多种文件格式按正文重合度并回一个来源，并在索引里记下所有异常。
2. **抽取**：由调用方（Agent 或人）阅读带段落编号的全文，按 `references/schema.md` 写草稿。脚本不做自动实体识别，
   负责的是定位、核验、查询执行和成图。
3. **核验**：`check_and_build.py` 检查引文是否逐字命中、名称是否出现在证据里、关系方向与端点类型、边的证据是否出自两端共有的那篇、
   实例是否只属于一篇、合并是否有依据、同名冲突是否处置、查询声明与执行结果是否一致。
4. **查询**：`neighbors / subgraph / path / by_type / shared_across_sources / compare / evidence_of / search` 在图上真实执行。
5. **增量**：`--base-graph` 保留既有节点与编号，旧草稿已并入的自动跳过，id 冲突与矛盾关系记入 `update_report.json`。

## 已验证的内容

以下均为本地自测的实测记录（`tests/last_run.txt`），不是平台评测分数：

| 项目 | 结果 |
|-|-|
| 自测用例 | 全部通过（正常示例 1 组、定位工具 5 项、异常草稿 19 项、增量更新 7 项、输入形态 7 种、无法开展 4 项） |
| 示例图谱（两篇 NER 论文） | success，0 error / 0 warning，38 节点、61 边、4 个跨篇合并、8 条不合并、8 个查询（1 个 `no_result`） |
| 证据核验 | 151 条证据中 127 条逐字命中正文段落，其余 24 条是清单元数据（论文与作者节点） |
| 脚本耗时 | 两篇约 120 段：建索引 + 简报 < 1 s，校验与构建 < 1 s（Windows，Python 3.13） |

未验证的部分：评测固定案例的实际表现；PDF 路径只在无文字层的扫描件上测过“如实报告无法解析”，带文字层 PDF 的分段质量未系统评估。

## 与不加载 Skill 的基础 Agent 相比

本仓库没有运行过基础 Agent 的对照实验，下表只说明本 Skill **强制**了哪些基础 Agent 通常不会自发做到的事，以及评审如何从输出里核验，不是实测的增益数字。

| 基础 Agent 常见做法 | 本 Skill 的约束 | 在哪里核验 |
|-|-|-|
| 凭记忆或常识概括论文内容，引文是改写的 | 引文必须在指定段落里逐字出现，否则节点/边不进图谱 | `validation_report.json` 的 `quote_verbatim_in_paragraph`；`result.json` 的 `evidence.evidence_verified_verbatim` |
| 把两篇都提到的术语当成同一对象，直接合并 | 只有 concept 可跨篇合并且必须写依据；同名不合并的必须写理由 | `alignment_report.json` 的 `merges`（带 `merge_basis`）与 `not_merged` |
| 在两篇的结果之间直接下结论“谁更好” | 边的证据必须出自两端节点共有的那篇论文；跨篇比较只能走共享概念 | `graph.json` 中每条边的 `evidence[].source_id`；`compare` 类查询的 `status` |
| 查询用自然语言现写答案 | 查询由脚本在图谱上执行，答案里的数值只能来自结果子图的证据 | `queries.json` 中每条查询的 `nodes` / `edges` / `evidence` |
| 题面点名的类型漏抽而不自知 | 对照 `task_requirements` 输出 `coverage`，缺口要么补上，要么写进 `not_reported` | `result.json` 的 `coverage`；校验警告 `W_COVERAGE` |
| 新论文加入后重新建图，旧编号丢失 | `--base-graph` 保留既有节点与编号，新增、并入、冲突分别记录 | `update_report.json` |

复现方法：`python tests/run_tests.py` 会在临时目录用 `tests/jats/` 的两篇公开论文完整走一遍，输出与上表各文件对应。

## 适用范围与限制

- 适合 1–5 篇全文可读的论文；材料缺失、PDF 无法解析、只剩一篇等情况会如实降级并在结果里说明。
- 引文核验只认逐字出现（忽略空白、大小写、连字符），不做语义匹配；JATS 行内公式线性化后会丢失上下标，需用 `--raw` 核对原始 XML。
- 机器能核验的是“引文是否逐字、两端是否同源、合并是否有依据”；实体类型是否恰当、概括是否忠实仍靠阅读判断。

## 资源与许可

- 脚本为本仓库自研，无第三方代码；运行无需安装任何依赖。
- `tests/jats/` 的两篇论文全文为 CC BY 4.0，出处见 `examples/README.md`。

维护：问题与改进请在本仓库提 issue；改动脚本后运行 `python tests/run_tests.py` 并更新 `tests/last_run.txt`。
