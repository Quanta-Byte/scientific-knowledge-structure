#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查看一个文献知识图谱案例的输入：case.json 的结构、材料文件、输出契约、任务说明。只读。

用法:
  python3 inspect_case.py [--case /input/case.json] [--task /input/task.md] [--root /input]

打印做了截断：task.md 只给开头，必须再完整读一遍；材料内容一律以实际文件为准，不按字段名或领域标签猜。
"""
import argparse
import json
import os
import re
import sys

TRUNC = 220
MATERIAL_EXT = (".json", ".xml", ".nxml", ".pdf", ".txt", ".md", ".html", ".htm", ".csv")
TASK_KEY = re.compile(r"task|question|instruction|prompt|require|ask|quer|问题|任务|要求|说明", re.I)
ID_KEY = re.compile(r"^(case_?id|input_?id|id|instance_?id|sample_?id)$", re.I)
CONTRACT_KEY = re.compile(r"contract|schema|output|response|deliver|answer_format", re.I)
MATERIAL_KEY = re.compile(r"pdf|paper|file|material|document|source|path|attachment|input|url|corpus|manifest", re.I)
ROOT_META = ("doi", "title", "authors", "author", "year", "journal", "venue", "armi", "armi_id")


def short(v, n=TRUNC):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    s = s.replace("\n", "⏎")
    return s if len(s) <= n else s[:n] + " …(+%d)" % (len(s) - n)


def walk(obj, path="", depth=0, out=None, hits=None):
    if out is None:
        out, hits = [], {"id": [], "contract": [], "task": [], "material": []}
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = "%s.%s" % (path, k) if path else k
            if ID_KEY.match(k):
                hits["id"].append((p, v))
            if CONTRACT_KEY.search(k):
                hits["contract"].append((p, v))
            if TASK_KEY.search(k) and isinstance(v, (str, list, dict)):
                hits["task"].append((p, v))
            if MATERIAL_KEY.search(k) and isinstance(v, (str, list)):
                hits["material"].append((p, v))
            if isinstance(v, (dict, list)):
                out.append("%s%s: %s" % ("  " * depth, k, type(v).__name__))
                if depth < 4:
                    walk(v, p, depth + 1, out, hits)
            else:
                out.append("%s%s: %s" % ("  " * depth, k, short(v, 120)))
    elif isinstance(obj, list):
        out.append("%s[list len=%d]" % ("  " * depth, len(obj)))
        for i, v in enumerate(obj[:3]):
            if isinstance(v, (dict, list)):
                out.append("%s- [%d]" % ("  " * depth, i))
                walk(v, "%s[%d]" % (path, i), depth + 1, out, hits)
            else:
                out.append("%s- %s" % ("  " * depth, short(v, 120)))
        if len(obj) > 3:
            out.append("%s  …(+%d 项)" % ("  " * depth, len(obj) - 3))
    return out, hits


def list_files(root, limit=80):
    rows = []
    if not os.path.isdir(root):
        return rows
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in (".git", "node_modules", "__pycache__")]
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            try:
                size = os.path.getsize(p)
            except OSError:
                size = -1
            rows.append({"file": os.path.relpath(p, root).replace(os.sep, "/"), "bytes": size})
            if len(rows) >= limit:
                rows.append({"file": "…", "bytes": -1})
                return rows
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=None, help="默认 <root>/case.json，没有则 /input/case.json")
    ap.add_argument("--task", default=None)
    ap.add_argument("--root", default="/input")
    a = ap.parse_args()
    if not a.case:
        a.case = os.path.join(a.root, "case.json")
        if not os.path.exists(a.case) and os.path.exists("/input/case.json"):
            a.case = "/input/case.json"
    root = a.root or os.path.dirname(a.case) or "."
    report = {"case_path": a.case, "exists": os.path.exists(a.case), "files": list_files(root)}
    if not report["exists"]:
        report["hint"] = "case.json 不存在：以上是输入目录里的实际文件；按 task.md 的要求处理材料，并在结果里说明缺了什么。"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    for name in ("stdout", "stderr"):          # locale 不是 UTF-8 时也能打印中文
        try:
            getattr(sys, name).reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    with open(a.case, encoding="utf-8-sig", errors="replace") as f:
        raw = f.read()
    try:
        case = json.loads(raw)
    except Exception as e:
        report["error"] = "case.json 不是合法 JSON: %s" % e
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    tree, hits = walk(case)
    report["case_bytes"] = len(raw)
    report["structure"] = tree
    report["case_id_candidates"] = [{"path": p, "value": v} for p, v in hits["id"]]
    report["output_contract"] = [{"path": p, "value": short(v, 1500)} for p, v in hits["contract"]]
    report["task_fields"] = [{"path": p, "value": short(v, 1200)} for p, v in hits["task"]]
    report["material_refs"] = [{"path": p, "value": short(v, 600)} for p, v in hits["material"]]
    report["root_metadata_belong_to_first_paper_only"] = [k for k in case if k.lower() in ROOT_META]
    task_path = a.task or os.path.join(root, "task.md")
    report["task_md"] = {"path": task_path, "exists": os.path.exists(task_path)}
    if os.path.exists(task_path):
        with open(task_path, encoding="utf-8", errors="replace") as f:
            t = f.read()
        report["task_md"].update({"chars": len(t), "head": t[:500]})
    for extra in ("environment/resources.yaml", "resources.yaml", "output-contract.md", "interface-example.md"):
        p = os.path.join(os.path.dirname(root.rstrip("/\\")) if extra.startswith("environment") else root, extra)
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                report[extra] = f.read()[:1500]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\n下一步：完整读一遍 task.md（看清要抽哪些实体/关系类型、要回答哪些查询、output_contract 要哪些字段）；"
          "case.json 根上的 DOI/题名/作者只属于第一篇，第二篇的信息以 corpus-manifest.json 与它自己的材料为准。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
