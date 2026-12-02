#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一步启动：看清输入 → 建段落索引 → 输出紧凑的“上手简报”。只读输入材料，只写 work/ 与 out/。

用法:
  python3 start.py                      # 用默认路径 /input、/app/work、/app/output
  python3 start.py --input /input --work /app/work --out /app/output [--max-outline N]

简报内容（一次调用拿全，省得再逐个探查）:
  case_id、输出契约字段、task.md 里与本题相关的句子、每篇论文的来源/元数据/段落数、索引异常、
  跨篇同名候选与缩写定义（来自 alignment_hints.json）、每篇的段落清单（ID、章节、长度、开头）。
退出码: 0 正常 | 3 输入里抽不到正文
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kg_lib import DEFAULTS, case_identifier, contract_field_names, map_contract, read_json  # noqa: E402

FOCUS_RE = re.compile(r"知识图谱|图谱|实体|关系|证据|查询|合并|别名|对齐|增量|未报告|冲突|graph|entit|relation|evidence|"
                      r"quer|merge|alias|align|incremental|not reported|conflict|output_contract|result\.json", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULTS["input"])
    ap.add_argument("--work", default=DEFAULTS["work"])
    ap.add_argument("--out", default=DEFAULTS["out"])
    ap.add_argument("--max-outline", type=int, default=50, help="每篇最多列出多少段（0=不列；默认 50，控制简报体积）")
    ap.add_argument("--case", default=None, help="case.json 路径（默认 <input>/case.json）")
    a = ap.parse_args()

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    cmd = [sys.executable, os.path.join(HERE, "build_index.py"), "--input", a.input, "--work", a.work,
           "--out", a.out, "--max-hints", "12"]
    if a.case:
        cmd += ["--case", a.case]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    try:
        built = json.loads(p.stdout)
    except ValueError:
        sys.stderr.write(p.stderr[-1500:] + "\n" + p.stdout[-1500:])
        return 3
    if p.returncode == 3 or built.get("status") == "cannot_determine" and not built.get("sources"):
        print(json.dumps({"stage": "index", "result": built, "stderr": p.stderr[-600:]}, ensure_ascii=False, indent=1))
        print("\n下一步：输入目录里没有抽到论文正文。列出 /input 下的实际文件，确认材料文件名与格式；"
              "若是扫描版 PDF 或不支持的格式，如实把 status 记为 cannot_determine 并写明缺什么。")
        return 3

    work = a.work
    index = read_json(os.path.join(work, "corpus_index.json")) or {}
    rows = []
    with open(os.path.join(work, "paragraphs.jsonl"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    brief = {"stage": "ready", "work_dir": work, "out_dir": a.out}
    # ---- case / task
    case_path = a.case or os.path.join(a.input, "case.json")
    case = read_json(case_path) if os.path.exists(case_path) else {}
    mapped, unmapped = map_contract(case)
    brief["case"] = {"case_json_found": bool(case), "case_id": case_identifier(case), "case_path": case_path,
                     "root_keys": sorted(case.keys()) if isinstance(case, dict) else None,
                     "note": "case.json 根上的 DOI/title/authors 只属于第一篇；其余论文以 corpus-manifest.json 与各自材料为准"}
    brief["output_contract"] = {"fields": contract_field_names(case), "auto_mapped": mapped, "need_contract_extra": unmapped,
                                "hint": "need_contract_extra 非空时：在 work/contract_extra.json 里按字段名给出内容，"
                                        "可写 {\"$file\": \"相对 work 的文件路径\"} 引用整份文件"}
    task_path = os.path.join(a.input, "task.md")
    if os.path.exists(task_path):
        with open(task_path, encoding="utf-8", errors="replace") as f:
            t = f.read()
        sents = [s.strip() for s in re.split(r"(?<=[。！？.!?])\s+|\n+", t) if s.strip()]
        brief["task_md"] = {"chars": len(t), "focus_sentences": [s[:400] for s in sents if FOCUS_RE.search(s)][:14]}
    else:
        brief["task_md"] = {"found": False}
    # ---- sources
    srcs = []
    for s in index.get("sources", []):
        st = s.get("stats") or {}
        srcs.append({"label": s.get("label"), "source_id": s["source_id"], "title": s.get("title"), "doi": s.get("doi"),
                     "authors": s.get("authors"), "year": s.get("year"), "license": s.get("license"),
                     "paragraphs": st.get("paragraphs"), "chars": st.get("chars"),
                     "location": st.get("location_kinds"), "synthetic_id_ratio": st.get("synthetic_id_ratio"),
                     "mapping": st.get("mapping"), "mapping_confidence": st.get("mapping_confidence"),
                     "files": s.get("files"), "corpus_md": "corpus_%s.md" % s.get("label")})
    brief["sources"] = srcs
    brief["anomalies"] = index.get("anomalies", [])
    brief["notes"] = index.get("notes", [])
    brief["input_files"] = [{"file": f.get("rel") or f.get("name"), "kind": f.get("kind"), "bytes": f.get("bytes"),
                             "role": "paper_material" if f.get("material") else "task_or_meta"}
                            for f in index.get("files_seen", [])]
    brief["location_semantics"] = index.get("location_semantics")
    # ---- alignment hints
    hints = read_json(os.path.join(work, "alignment_hints.json")) or {}
    brief["alignment_hints"] = {
        "shared_terms": [{"term": h.get("term"), "per_source": h.get("per_source"), "example": h.get("example")}
                         for h in (hints.get("shared_terms") or [])[:12]],
        "abbreviations_defined": (hints.get("abbreviations_defined") or [])[:12],
        "ambiguous_abbreviations": (hints.get("ambiguous_abbreviations") or [])[:12],
        "note": "这些只是“跨篇可能同一对象”的候选，不是结论；合并前必须分别读两篇的原句并写依据"}
    # ---- outline
    if a.max_outline:
        outline, counts = [], {}
        for r in rows:
            lab = next((s["label"] for s in srcs if s["source_id"] == r["source_id"]), r["source_id"])
            if counts.get(lab, 0) >= a.max_outline:
                continue
            counts[lab] = counts.get(lab, 0) + 1
            outline.append("[%s|%s]%s (%d字) %s" % (lab, r["paragraph_id"], (" § " + r["section"]) if r.get("section") else "",
                                                   len(r["text"]), r["text"][:60].replace("\n", " ")))
        brief["outline"] = outline
        brief["outline_total"] = len(rows)
    brief["files_in_work"] = sorted(os.listdir(work))
    brief["next"] = ("1) 读 task_md.focus_sentences，确定要抽的实体/关系类型与要回答的查询；"
                     "2) 用 grep_corpus.py --pattern/--show/--range 读关键段落（每篇先读摘要、方法、结果、结论）；"
                     "3) 逐篇写 work/graph_part_<S?>.json；4) 写 work/graph_part_S0_boundaries.json 与 work/queries.json；"
                     "5) 运行 check_and_build.py，按 validation_report.json 修到 error=0")
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
