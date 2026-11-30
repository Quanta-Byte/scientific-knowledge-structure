#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在段落索引里定位：按关键词/正则找段落，或直接打印若干段落全文。只读。

用法:
  python3 grep_corpus.py --work /app/work --outline [--source S1]          # 段落清单：ID、章节、长度、开头
  python3 grep_corpus.py --work /app/work --pattern "regex" [--source S1] [--max 30] [--width 220]
  python3 grep_corpus.py --work /app/work --show S1:<段落ID> [S2:<段落ID> ...] [--chars 6000]
  python3 grep_corpus.py --work /app/work --range S1:起ID-止ID            # 连续读若干段
  python3 grep_corpus.py --work /app/work --raw S2:p12                   # 该段在原始 XML/JSON 里的写法（核对线性化公式）

用途: 抽实体/关系前先定位“这段话在哪一段”，再把该段逐字片段写进证据；避免整篇通读与手抄段落 ID。
退出码: 0 有输出 | 1 没有命中
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kg_lib import DEFAULTS, norm_key, norm_match, read_json, read_jsonl


def load(work):
    rows = read_jsonl(os.path.join(work, "paragraphs.jsonl"))
    labels = {}
    ip = os.path.join(work, "corpus_index.json")
    if os.path.exists(ip):
        for s in read_json(ip).get("sources", []):
            labels[str(s["label"])] = s["source_id"]
            labels[str(s["source_id"])] = s["source_id"]
    return rows, labels


def resolve_source(tok, labels, rows):
    if tok is None:
        return None
    tok = str(tok)
    if tok in labels:
        return labels[tok]
    nk = norm_key(tok)
    for k, v in labels.items():
        if norm_key(k) == nk or nk == norm_key(v):
            return v
    for r in rows:
        if tok == r["source_id"]:
            return tok
    return tok


def raw_of(index_dir, r, chars):
    """找到该段落在原材料文件里的原始写法（JATS 的 <p> 元素或 JSON 对象），用于核对被线性化的公式与上下标。
    汇总文件里两篇的段落 ID 可能重名，所以 JSON 候选还要与索引里的正文逐字一致才算命中。"""
    import xml.etree.ElementTree as ET
    pid = r["paragraph_id"]
    m = re.match(r"^(.*)-p(\d+)$", pid)
    files = [r.get("file")] + list(r.get("also_in") or [])
    files = [f for f in files if f and f.lower().endswith(".xml")] + [f for f in files if f and f.lower().endswith(".json")]
    for fn in files:
        p = os.path.join(index_dir, fn)
        if not os.path.exists(p):
            continue
        if fn.lower().endswith(".xml"):
            try:
                root = ET.parse(p).getroot()
            except Exception:
                continue
            for el in root.iter():
                if el.tag.split("}")[-1] == "p" and el.get("id") and el.get("id") == pid:
                    return fn, ET.tostring(el, encoding="unicode")
            if m:                                                  # 自建编号“小节id-p序号”：取该小节里第 n 个无 id 的 <p>
                for el in root.iter():
                    if el.get("id") and el.get("id") == m.group(1):
                        ps = [x for x in el.iter() if x.tag.split("}")[-1] == "p" and not x.get("id")
                              and len("".join(x.itertext()).split()) >= 4]
                        k = int(m.group(2)) - 1
                        if 0 <= k < len(ps):
                            return fn, ET.tostring(ps[k], encoding="unicode")
        else:
            found = []

            def walk(v):
                if isinstance(v, dict):
                    if v.get("paragraph_id") == pid and norm_match(v.get("text") or "") == norm_match(r["text"]):
                        found.append(v)
                        return
                    for x in v.values():
                        walk(x)
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
            try:
                walk(read_json(p))
            except Exception:
                continue
            if found:
                s = json.dumps(found[0], ensure_ascii=False, indent=1)
                return fn, s if not chars or len(s) <= chars else s[:chars] + " …(截断，共 %d 字)" % len(s)
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=DEFAULTS["work"], help="默认 /app/work")
    ap.add_argument("--outline", action="store_true")
    ap.add_argument("--pattern", default=None)
    ap.add_argument("--show", nargs="*", default=None)
    ap.add_argument("--range", default=None, help="S1:起段落ID-止段落ID")
    ap.add_argument("--raw", nargs="*", default=None, help="S?:段落ID：打印该段在原材料文件里的原始 <p>/JSON（核对公式用）")
    ap.add_argument("--source", default=None)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--width", type=int, default=220)
    ap.add_argument("--chars", type=int, default=6000, help="--show 每段最多打印的字符数（0=不截断）")
    a = ap.parse_args()
    rows, labels = load(a.work)
    if not rows:
        sys.stderr.write("缺少段落索引：请先运行 build_index.py\n")
        return 1
    src = resolve_source(a.source, labels, rows) if a.source else None
    sel = [r for r in rows if src is None or r["source_id"] == src]
    lab = {v: k for k, v in labels.items() if k.startswith("S") and k[1:].isdigit()}
    out, n = [], 0

    def head(r):
        return "[%s|%s]%s" % (lab.get(r["source_id"], r["source_id"]), r["paragraph_id"],
                              (" § " + r["section"]) if r.get("section") else "")

    if a.outline:
        for r in sel:
            out.append("%s  (%d 字)  %s" % (head(r), len(r["text"]), r["text"][:90].replace("\n", " ")))
            n += 1
    elif a.pattern:
        try:
            rx = re.compile(a.pattern, re.I)
        except re.error as e:
            sys.stderr.write("正则无效: %s\n" % e)
            return 1
        for r in sel:
            m = rx.search(r["text"])
            if not m:
                continue
            if n >= a.max:
                out.append("…（已截断，共超过 %d 条；可加 --source 或写更具体的 --pattern）" % a.max)
                break
            s = max(0, m.start() - a.width // 2)
            e = min(len(r["text"]), m.end() + a.width // 2)
            snip = r["text"][s:e].replace("\n", " ")
            out.append("%s\n   %s%s%s" % (head(r), "…" if s > 0 else "", snip, "…" if e < len(r["text"]) else ""))
            n += 1
    elif a.show:
        want = {}
        for tok in a.show:
            if ":" in tok:
                s, pid = tok.split(":", 1)
                want[(resolve_source(s, labels, rows), pid)] = True
            else:
                for r in rows:
                    if r["paragraph_id"] == tok and (src is None or r["source_id"] == src):
                        want[(r["source_id"], tok)] = True
        for r in sel:
            if (r["source_id"], r["paragraph_id"]) in want:
                t = r["text"] if not a.chars or len(r["text"]) <= a.chars else r["text"][:a.chars] + " …(截断，共 %d 字)" % len(r["text"])
                out.append("%s\n%s\n" % (head(r), t))
                n += 1
    elif a.range:
        rng = a.range
        if ":" in rng and not rng.split(":", 1)[1].startswith("/"):     # S1:p05-p10（也接受 p05-p10 配合 --source）
            s, rng = rng.split(":", 1)
        else:
            s = a.source
        if not src or "-" not in rng:
            sys.stderr.write("--range 须写成 S1:起段落ID-止段落ID（或配 --source 写 起ID-止ID）\n")
            return 1
        lo, hi = [x.strip() for x in rng.split("-", 1)]
        sid = src
        on = False
        for r in sel:
            if r["source_id"] != sid:
                continue
            if on or r["paragraph_id"] == lo or r["paragraph_id"].lstrip("p") == lo.lstrip("p"):
                on = True
                out.append("%s\n%s\n" % (head(r), r["text"] if not a.chars or len(r["text"]) <= a.chars
                                         else r["text"][:a.chars] + " …(截断，共 %d 字)" % len(r["text"])))
                n += 1
                if r["paragraph_id"] == hi or r["paragraph_id"].lstrip("p") == hi.lstrip("p"):
                    break
        if not n:
            out.append("（在 %s 里没找到起始段落 `%s`；可用 --outline 查看段落 ID）" % (sid, lo))
    elif a.raw:
        idx = read_json(os.path.join(a.work, "corpus_index.json")) if os.path.exists(os.path.join(a.work, "corpus_index.json")) else {}
        for tok in a.raw:
            if ":" in tok:
                s, pid = tok.split(":", 1)
                sid = resolve_source(s, labels, rows)
            else:
                sid, pid = src, tok
            hitr = [r for r in rows if r["source_id"] == sid and r["paragraph_id"] == pid]
            if not hitr:
                out.append("（在 %s 里找不到段落 `%s`；可用 --outline 查看段落 ID）" % (sid, pid))
                continue
            fn, raw = raw_of(idx.get("input_dir") or ".", hitr[0], a.chars)
            out.append("%s\n原材料文件：%s\n%s\n" % (head(hitr[0]), fn or "（未找到含该段落的 XML/JSON）", raw or ""))
            n += 1
    else:
        ap.print_help()
        return 1
    print("\n".join(out))
    print("— %d 条" % n)
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
