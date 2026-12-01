# tests：自测

用两篇 CC BY 4.0 公开论文（见 `examples/README.md` 的出处与许可证）改写成 7 种输入形态，检查脚本在正常与异常情况下是否按说明工作。
**不联网，不需要评测案例**；全部用例通过时退出码 0。

```bash
python tests/run_tests.py            # 在系统临时目录下新建 kg_selftest_<时间戳>/
python tests/run_tests.py /tmp/kg    # 指定目录（已存在则在其下继续写，不删除任何文件）
```

最后一次运行的记录见 `last_run.txt`。

## 覆盖范围

| 部分 | 检查什么 |
|-|-|
| 正常示例 | `examples/drafts` 经 `start.py` → `check_and_build.py` 得到 success、0 error；`result.json` 带 `case_id` 与全部契约字段；输出文件齐全，含渲染出的 SVG / PNG |
| 定位工具 | `grep_corpus.py` 的 outline / pattern（命中与未命中）/ show / raw |
| 异常草稿（19 项） | 引文写错、引文归错论文、关系方向错、缺证据、缺条件、把实例并入概念、合并无依据、跨篇连边、同篇同名未处置、查询声明与结果不符、引用结果子图之外的 id、不支持的查询类型等，逐项断言错误码，并确认不合格的边与合并没有进入图谱 |
| 增量更新（7 项） | 以既有 `graph.json` 为基础：节点编号保留、已并入的旧草稿自动跳过、新节点加入、id 冲突与跨篇证据被拦下、更新报告、合并图上的查询 |
| 输入形态 | A 清单 + 汇总索引 + 各篇 JSON + 出版商 XML；B 无清单、无段级标记；C 仅 XML + 无标记列表；D 第二篇缺失 + 清单损坏；E 以 DOI 为键、正文在 runs 数组；F 纯文本 + 无文字层 PDF；G 带命名空间的出版商 XML |
| 无法开展 | 空输入目录、没有任何草稿、`case.json` 缺失或损坏 |

## 文件

| 文件 | 说明 |
|-|-|
| `run_tests.py` | 测试驱动 |
| `make_test_corpus.py` | 由 JATS XML 生成 7 种输入形态 |
| `jats/PMC10495977.xml.txt`、`jats/PMC10773720.xml.txt` | 两篇公开论文的全文 XML（Europe PMC，CC BY 4.0）。后缀加 `.txt` 是因为平台限制 Skill 资源的文件后缀，脚本两种后缀都识别 |

形态 F 里的无文字层 PDF 在运行时临时生成（需要本机装有 PyMuPDF；没有就跳过这一步，其余照常）。
