#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地测试用：把两篇 CC BY 公开论文的 JATS XML（Europe PMC）改写成多种输入形态的测试案例。

来源: PMC10773720 与 PMC10495977（PeerJ Computer Science, CC BY 4.0），经 Europe PMC REST 取 fullTextXML。
这些只是公开论文示例，用来测试脚本在各种输入格式下能否正常工作，不是任何评测案例的答案。

用法: python make_test_corpus.py --jats jats --out cases
"""
import argparse
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET


def local(tag):
    return tag.rsplit("}", 1)[-1]


def text_of(el):
    return " ".join("".join(el.itertext()).split())


def parse(path):
    root = ET.parse(path).getroot()
    meta = {"doi": None, "title": None, "authors": [], "license": None, "year": None}
    for e in root.iter():
        t = local(e.tag)
        if t == "article-id" and (e.get("pub-id-type") == "doi") and not meta["doi"]:
            meta["doi"] = text_of(e)
        if t == "article-title" and not meta["title"]:
            meta["title"] = text_of(e)
        if t == "license":
            href = e.get("{http://www.w3.org/1999/xlink}href") or ""
            m = re.search(r"creativecommons\.org/licenses/([a-z\-]+)/([0-9.]+)", href)
            if m and not meta["license"]:
                meta["license"] = "CC %s %s" % (m.group(1).upper(), m.group(2))
        if t == "year" and not meta["year"]:
            meta["year"] = text_of(e)
    for cb in root.iter():
        if local(cb.tag) == "contrib" and cb.get("contrib-type") == "author":
            n = next((x for x in cb if local(x.tag) == "name"), None)
            if n is not None:
                g = next((text_of(x) for x in n if local(x.tag) == "given-names"), "")
                s = next((text_of(x) for x in n if local(x.tag) == "surname"), "")
                meta["authors"].append((g + " " + s).strip())
    paras, n = [], [0]
    abstract = next((e for e in root.iter() if local(e.tag) == "abstract"), None)
    body = next((e for e in root.iter() if local(e.tag) == "body"), None)

    def walk(el, section):
        sec = section
        for ch in el:
            if local(ch.tag) == "title" and text_of(ch):
                sec = text_of(ch)
        if local(el.tag) == "p":
            txt = text_of(el)
            if len(txt) >= 40:
                n[0] += 1
                paras.append({"paragraph_id": el.get("id") or "p%02d" % n[0], "section": sec, "text": txt})
            return
        for ch in el:
            walk(ch, sec)

    if abstract is not None:
        walk(abstract, "Abstract")
    if body is not None:
        walk(body, "")
    for i, p in enumerate(paras, 1):
        p["order"] = i
    return meta, paras


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jats", default="jats")
    ap.add_argument("--out", default="cases")
    a = ap.parse_args()
    # 样例全文以 .xml.txt 存放：赛事平台只接受少数文本后缀作为 Skill 资源，.xml 不在其中可确认的范围
    files = sorted(os.path.join(a.jats, x) for x in os.listdir(a.jats) if x.endswith(".xml") or x.endswith(".xml.txt"))
    papers = []
    for f in files:
        meta, paras = parse(f)
        meta["pmcid"] = os.path.splitext(os.path.basename(f))[0]
        meta["xml_sha256"] = hashlib.sha256(open(f, "rb").read()).hexdigest()
        meta["xml"] = f
        papers.append((meta, paras))
    roles = ["primary", "secondary"]

    # 形态 A：题面描述的样子（清单 + 汇总索引 + 各篇单独文件 + 出版商 XML）
    base = os.path.join(a.out, "A_manifest_split")
    manifest = {"corpus_id": "kg-reading-example", "papers": []}
    for role, (meta, paras) in zip(roles, papers):
        manifest["papers"].append({
            "source_id": meta["pmcid"], "role": role, "doi": meta["doi"], "title": meta["title"], "authors": meta["authors"],
            "year": meta["year"], "license": meta["license"], "source_sha256": meta["xml_sha256"],
            "files": ["%s-material.json" % role, "%s-publisher.xml" % role]})
        dump(os.path.join(base, "%s-material.json" % role), {
            "source_id": meta["pmcid"], "doi": meta["doi"], "title": meta["title"],
            "body": [{"paragraph_id": p["paragraph_id"], "section": p["section"], "text": p["text"]} for p in paras]})
        os.makedirs(base, exist_ok=True)
        with open(meta["xml"], "rb") as src, open(os.path.join(base, "%s-publisher.xml" % role), "wb") as dst:
            dst.write(src.read())
    material = []
    for role, (meta, paras) in zip(roles, papers):
        for p in paras:
            material.append({"source_id": meta["pmcid"], "paragraph_id": p["paragraph_id"], "section": p["section"],
                             "text": p["text"]})
    dump(os.path.join(base, "material.json"), {"description": "aggregated paragraph index of both papers", "paragraphs": material})
    dump(os.path.join(base, "corpus-manifest.json"), manifest)
    first = papers[0][0]
    dump(os.path.join(base, "case.json"), {
        "case_id": "local-example-A", "doi": first["doi"], "title": first["title"], "authors": first["authors"],
        "materials": ["corpus-manifest.json", "material.json", "primary-material.json", "secondary-material.json"],
        "task": "Build one evidence-bound graph over both papers; give 3 executed queries; record merge / no-merge decisions.",
        "output_contract": {"fields": ["case_id", "status", "graph", "queries", "alignment", "evidence", "uncertainties"]}})
    with open(os.path.join(base, "task.md"), "w", encoding="utf-8") as f:
        f.write("# 示例任务（本地测试，不是评测案例）\n\n对两篇论文建立同一个带证据的图谱：实体、关系、跨篇合并与不合并，至少 3 个查询。\n")

    # 形态 B：没有段级标记，靠上层节点与文件名（primary/secondary）判断归属；无清单
    base = os.path.join(a.out, "B_nested_no_markers")
    for role, (meta, paras) in zip(roles, papers):
        dump(os.path.join(base, "%s-material.json" % role), {"doi": meta["doi"], "title": meta["title"], "authors": meta["authors"],
                                                              "paragraphs": {p["paragraph_id"]: p["text"] for p in paras}})
    dump(os.path.join(base, "case.json"), {"id": "local-example-B", "output_contract": ["entities", "relations", "query_results"]})

    # 形态 C：只有出版商 XML（带命名空间也可）+ 汇总 material.json（无任何来源标记，按数组位置分）
    base = os.path.join(a.out, "C_xml_and_list")
    os.makedirs(base, exist_ok=True)
    for role, (meta, paras) in zip(roles, papers):
        with open(meta["xml"], "rb") as src, open(os.path.join(base, "%s-publisher.xml" % role), "wb") as dst:
            dst.write(src.read())
    dump(os.path.join(base, "material.json"), [[{"id": p["paragraph_id"], "text": p["text"]} for p in paras] for meta, paras in papers])

    # 形态 D：异常——第二篇文件缺失、清单损坏、只剩第一篇的汇总
    base = os.path.join(a.out, "D_broken")
    os.makedirs(base, exist_ok=True)
    dump(os.path.join(base, "primary-material.json"), {"doi": papers[0][0]["doi"], "title": papers[0][0]["title"],
                                                       "paragraphs": papers[0][1]})
    with open(os.path.join(base, "corpus-manifest.json"), "w", encoding="utf-8") as f:
        f.write('{"papers": [{"source_id": "primary"')      # 截断的 JSON
    with open(os.path.join(base, "secondary-material.json"), "w", encoding="utf-8") as f:
        f.write('{"paragraphs": []}')
    dump(os.path.join(base, "case.json"), {"case_id": "local-example-D"})

    # 形态 E：没有清单与单独文件；汇总 JSON 以 DOI 为键，段落正文放在 runs 数组里（含行内标记对象）
    base = os.path.join(a.out, "E_doi_keyed_runs")
    keyed = {}
    for meta, paras in papers:
        keyed[meta["doi"]] = {"doi": meta["doi"], "title": meta["title"], "paragraphs": [
            {"pid": p["paragraph_id"], "section": p["section"],
             "runs": [p["text"][:cut], p["text"][cut:]]} for p in paras
            for cut in [(p["text"].find(" ", 60) + 1) or len(p["text"])]]}
    dump(os.path.join(base, "material.json"), keyed)
    dump(os.path.join(base, "case.json"), {"case_id": "local-example-E"})

    # 形态 F：纯文本文件（空行分段）+ 一份没有文字层的扫描版 PDF
    base = os.path.join(a.out, "F_text_and_scanned_pdf")
    os.makedirs(base, exist_ok=True)
    for role, (meta, paras) in zip(roles, papers):
        with open(os.path.join(base, "%s-paper.txt" % role), "w", encoding="utf-8") as f:
            f.write(meta["title"] + "\n\n" + "\n\n".join("%s %s" % (p["paragraph_id"], p["text"]) for p in paras))
    scan = {"status": "skipped"}
    try:
        import fitz
        doc = fitz.open()
        doc.new_page()
        doc[0].draw_rect(fitz.Rect(50, 50, 550, 790), color=(0, 0, 0), fill=(0.9, 0.9, 0.9))
        doc.save(os.path.join(base, "secondary-scan.pdf"))
        scan = {"status": "written"}
    except Exception as e:
        scan = {"status": "unavailable: %s" % str(e)[:80]}
    dump(os.path.join(base, "case.json"), {"case_id": "local-example-F"})

    # 形态 G：出版商 XML 带默认命名空间，没有任何别的材料
    base = os.path.join(a.out, "G_namespace_xml")
    os.makedirs(base, exist_ok=True)
    for role, (meta, paras) in zip(roles, papers):
        with open(meta["xml"], encoding="utf-8") as src, open(os.path.join(base, "%s.xml" % role), "w", encoding="utf-8") as dst:
            dst.write(src.read().replace("<article ", '<article xmlns="https://jats.nlm.nih.gov/ns/1.0/" ', 1))
    dump(os.path.join(base, "case.json"), {"case_id": "local-example-G"})
    print(json.dumps({"ok": True, "papers": [{"pmcid": m["pmcid"], "paragraphs": len(p), "chars": sum(len(x["text"]) for x in p)} for m, p in papers],
                      "variants": sorted(os.listdir(a.out)), "scanned_pdf": scan}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
