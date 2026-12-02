# examples：最小调用示例

**本目录里的所有内容都是示例**：输入是两篇公开的演示论文，草稿与输出只用于说明接口、格式和完整流程，
**不是评测案例的输入、答案或正式结果**。评测案例的内容不同，其中的节点 id、引文、查询都不能照搬。

## 示例论文（CC BY 4.0，可再分发）

| 来源 | 题名 | DOI |
|-|-|-|
| Europe PMC `PMC10495977`（PeerJ Computer Science） | A BERT-Span model for Chinese named entity recognition in rehabilitation medicine | 10.7717/peerj-cs.1535 |
| Europe PMC `PMC10773720`（PeerJ Computer Science） | BERT-based tourism named entity recognition: making use of social media for travel recommendations | 10.7717/peerj-cs.1731 |

全文 XML 取自 `https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`，保存在 `../tests/jats/`，许可证 CC BY 4.0。

## 目录

| 文件 | 说明 |
|-|-|
| `start_brief.json` | `start.py` 的输出（示例）：案例结构、契约字段、两篇来源的元数据、索引异常、跨篇同名候选、段落大纲 |
| `drafts/graph_part_S1.json` | 第一篇的节点与边草稿（示例输入） |
| `drafts/graph_part_S2.json` | 第二篇的节点与边草稿，含 4 处 `merge_into` 跨篇合并（示例输入） |
| `drafts/graph_part_S0_boundaries.json` | 8 条不合并、5 条未报告、3 条不确定性、`task_requirements`（题面点名项，示例输入） |
| `drafts/queries.json` | 8 个查询：7 个有结果、1 个 `no_result`（示例输入） |
| `output/build_summary.json` | `check_and_build.py` 的 stdout 摘要（示例输出）：success、0 error、0 warning、38 节点 / 61 边 |
| `output/graph.md` | 人可读图谱（示例输出），末尾有 Mermaid 关系图 |
| `output/validation_report.json`、`output/alignment_report.json` | 校验与对齐记录（示例输出） |
| `output/nodes.csv`、`output/edges.csv` | 表格版（示例输出） |

`result.json`、`graph.json`、`queries.json`、`graph.svg`、`graph_preview.png`、`graph.dot` 体积较大或后缀受限，没有放进本目录；按下述步骤可在几秒内重新生成。

## 复现（不联网）

```bash
# 1) 生成示例输入（从 ../tests/jats 的两篇 XML 生成 cases/A_manifest_split）
python tests/make_test_corpus.py --jats tests/jats --out /tmp/kg/cases
# 2) 一键启动：建索引 + 输出简报
python scripts/start.py --input /tmp/kg/cases/A_manifest_split --work /tmp/kg/work --out /tmp/kg/output
# 3) 放入示例草稿
cp examples/drafts/*.json /tmp/kg/work/
# 4) 校验并构建
python scripts/check_and_build.py --work /tmp/kg/work --out /tmp/kg/output
# 5) 打开 /tmp/kg/output/graph.md、graph.svg、graph_preview.png、validation_report.json
```

全部脚本加起来约 1 秒。第 4 步的 stdout 与 `output/build_summary.json` 一致（时间戳除外）。

## 示例里值得看的地方

- 4 个跨篇合并（named entity recognition、BERT、BiLSTM-CRF、F1）都写了 `basis_type` 与 `reason`，只合并**概念**；
- 8 条 `not_merged`：两篇各自的语料/数据集、任务设定、模型实例、结果，以及“同名但一个是本文基线、一个是转述被引工作”的 BiLSTM-CRF；
- 4 条 `not_reported`：绝对 F1 等数值只在图表里、正文没有，图谱没有推断；
- 边不跨篇：两篇的模型实例之间没有直接边，只能通过共享概念相连（见 Q3、Q5）；
- Q7 如实写 `no_result`：两篇都没有材料类实体。
