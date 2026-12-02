#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自测：用 tests/jats 里两篇 CC BY 4.0 公开论文生成多种输入形态，跑一遍正常示例、定位工具、异常路径、增量更新。

用法: python tests/run_tests.py [临时目录]        （默认在系统临时目录下新建 kg_selftest_<时间戳>/，不删除任何已有文件）
不联网。全部用例通过时退出码 0，否则 1。
"""
import io
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
S = os.path.join(ROOT, "scripts")
EX = os.path.join(ROOT, "examples")
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")


def run(script, *args, cwd=None):
    p = subprocess.run([PY, os.path.join(S, script)] + list(args), capture_output=True, text=True, encoding="utf-8", env=ENV,
                       cwd=cwd)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError:
        return p.returncode, {"raw": p.stdout[-800:], "err": p.stderr[-800:]}


def wjson(path, obj):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    io.open(path, "w", encoding="utf-8", newline="\n").write(json.dumps(obj, ensure_ascii=False, indent=1))


def rjson(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


fails = []


def expect(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "  -> " + str(detail)[:300]))
    if not cond:
        fails.append(name)


def main():
    T = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getenv("TEMP") or os.getenv("TMPDIR") or "/tmp",
                                                           "kg_selftest_%d" % int(time.time()))
    if not os.path.isdir(T):
        os.makedirs(T)
    cases = os.path.join(T, "cases")
    print("临时目录:", T)

    # ---------------------------------------------------------------- 0. 生成测试语料
    p = subprocess.run([PY, os.path.join(HERE, "make_test_corpus.py"), "--jats", os.path.join(HERE, "jats"), "--out", cases],
                       capture_output=True, text=True, encoding="utf-8", env=ENV)
    expect("test corpus generated", p.returncode == 0 and os.path.isdir(os.path.join(cases, "A_manifest_split")), p.stderr[-300:])
    try:                                     # 形态 F 的扫描版 PDF 需要 PyMuPDF 才能生成；没装时该用例跳过而不是误报失败
        SCAN_PDF = (json.loads(p.stdout[p.stdout.index("{"):]).get("scanned_pdf") or {}).get("status")
    except ValueError:
        SCAN_PDF = "unknown"
    A = os.path.join(cases, "A_manifest_split")

    # ---------------------------------------------------------------- 1. 正常示例：examples/drafts → success
    w, out = os.path.join(T, "w_pos"), os.path.join(T, "out_pos")
    rc, brief = run("start.py", "--input", A, "--work", w, "--out", out)
    expect("start.py on manifest case: exit 0", rc == 0, brief)
    expect("start.py brief reports two sources", len(brief.get("sources") or []) == 2, brief.get("sources"))
    expect("start.py brief reports case_id", (brief.get("case") or {}).get("case_id") == "local-example-A", brief.get("case"))
    expect("start.py brief lists need_contract_extra", isinstance(brief.get("output_contract", {}).get("need_contract_extra"), list))
    expect("start.py wrote partial result.json with case_id",
           os.path.exists(os.path.join(out, "result.json")) and rjson(os.path.join(out, "result.json")).get("case_id") == "local-example-A")
    for fn in os.listdir(os.path.join(EX, "drafts")):
        shutil.copy(os.path.join(EX, "drafts", fn), w)
    rc, d = run("check_and_build.py", "--work", w, "--out", out)          # 不传 --case：应沿用建索引时记录的 case.json
    expect("positive example: exit 0", rc == 0, d)
    expect("positive example: status success", d.get("status") == "success", d.get("status"))
    expect("positive example: no errors", d.get("errors") == 0, d.get("issues"))
    expect("positive example: graph size", d.get("nodes", 0) >= 30 and d.get("edges", 0) >= 50, (d.get("nodes"), d.get("edges")))
    res = rjson(os.path.join(out, "result.json"))
    names = res.get("contract_field_names") or []
    expect("positive example: result.json carries case_id and all contract fields",
           res.get("case_id") == "local-example-A" and names and not res.get("unmapped_contract_fields")
           and all(res.get(n) is not None for n in names) and "contract_fields" not in res,
           (res.get("case_id"), names, res.get("unmapped_contract_fields")))
    expect("positive example: result.json has no duplicated graph and stays small",
           "nodes" not in res and res["graph"]["nodes"] and all(isinstance(x, str) for q in res["queries"] for x in q["nodes"])
           and os.path.getsize(os.path.join(out, "result.json")) < 200 * 1024,
           (os.path.getsize(os.path.join(out, "result.json")), "nodes" in res))
    cov = res.get("coverage") or {}
    cov_items = cov.get("required_node_types", []) + cov.get("required_relations", [])
    expect("positive example: coverage of task requirements reported, nothing missing",
           cov_items and all(x["status"] != "missing" for x in cov_items)
           and any(x["item"] == "material" and x["status"] == "not_in_material" for x in cov_items)
           and cov.get("min_queries_status") == "covered" and cov.get("cross_source_query_status") == "covered"
           and not [i for i in d.get("issues") or [] if i["code"] == "W_COVERAGE"], cov)
    for fn in ("result.json", "graph.json", "graph.md", "graph.dot", "nodes.csv", "edges.csv", "queries.json",
               "alignment_report.json", "validation_report.json"):
        expect("output file written: " + fn, os.path.exists(os.path.join(out, fn)))
    qs = rjson(os.path.join(out, "queries.json"))["queries"]
    expect("positive example: >= 3 queries, one no_result", len(qs) >= 3 and any(q["status"] == "no_result" for q in qs))
    expect("positive example: answered queries have nodes", all(q["nodes"] for q in qs if q["status"] == "answered"))
    g = rjson(os.path.join(out, "graph.json"))
    expect("positive example: paper nodes auto-created", {n["id"] for n in g["nodes"]} >= {"P_S1", "P_S2"})
    expect("positive example: mermaid + dot present", "```mermaid" in io.open(os.path.join(out, "graph.md"), encoding="utf-8").read()
           and io.open(os.path.join(out, "graph.dot"), encoding="utf-8").read().startswith("digraph"))
    png = os.path.join(out, "graph_preview.png")
    expect("positive example: rendered PNG + SVG preview",
           os.path.exists(png) and open(png, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
           and os.path.getsize(png) > 2000 and b"</svg>" in open(os.path.join(out, "graph.svg"), "rb").read()[-40:])

    # ---------------------------------------------------------------- 2. 定位工具
    rc, _ = run("grep_corpus.py", "--work", w, "--outline", "--source", "S1")
    expect("grep --outline exit 0", rc == 0)
    rc, _ = run("grep_corpus.py", "--work", w, "--pattern", "cross[- ]validation", "--source", "S1")
    expect("grep --pattern hit exit 0", rc == 0)
    rc, _ = run("grep_corpus.py", "--work", w, "--pattern", "zzqqxx_no_such_term")
    expect("grep --pattern miss exit 1", rc == 1)
    p = subprocess.run([PY, os.path.join(S, "grep_corpus.py"), "--work", w, "--show", "p42", "--source", "S1"],
                       capture_output=True, text=True, encoding="utf-8", env=ENV)
    expect("grep --show prints the paragraph", p.returncode == 0 and len(p.stdout) > 200, p.stdout[:200])
    rc, _ = run("grep_corpus.py", "--work", w, "--raw", "S1:p42")
    expect("grep --raw exit 0", rc == 0)

    # ---------------------------------------------------------------- 3. 异常草稿必须被拦下
    w, out = os.path.join(T, "w_neg"), os.path.join(T, "out_neg")
    rc, _ = run("build_index.py", "--input", A, "--work", w, "--out", out)
    expect("index builds", rc == 0, rc)
    wjson(os.path.join(w, "graph_part_S1.json"), {
        "source_id": "S1",
        "nodes": [
            {"id": "G_bert", "type": "method", "scope": "concept", "name": "BERT", "attribution": "author",
             "evidence": [{"paragraph_id": "p13", "quote": "BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)"}]},
            {"id": "G_span", "type": "method", "scope": "instance", "name": "BERT-Span", "attribution": "author",
             "evidence": [{"paragraph_id": "p02", "quote": "we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recognition task"}]},
            {"id": "G_soft", "type": "method", "scope": "instance", "name": "BERT-softmax", "attribution": "author",
             "evidence": [{"paragraph_id": "p44", "quote": "BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics"}]},
            {"id": "G_soft2", "type": "method", "scope": "instance", "name": "BERT-softmax", "attribution": "author",
             "evidence": [{"paragraph_id": "p37", "quote": "BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models"}]},
        ],
        "edges": [
            {"id": "G_e_typo", "from": "G_span", "to": "G_bert", "relation": "uses",
             "evidence": [{"paragraph_id": "p07", "quote": "we combine the features of BERT and spans to construct the BERT-Span model"}]},
            {"id": "G_e_wrongsrc", "from": "G_span", "to": "G_bert", "relation": "uses", "source_id": "S1",
             "evidence": [{"paragraph_id": "p18", "quote": "we used a model that had been pre-trained utilizing BERT to perform the NER task"}]},
            {"id": "G_e_dir", "from": "G_soft", "to": "G_bert", "relation": "addresses",
             "evidence": [{"paragraph_id": "p07", "quote": "we combine the features of BERT and span to construct the BERT-Span model for the named entity recognition task"}]},
            {"id": "G_e_nocond", "from": "G_span", "to": "G_soft", "relation": "outperforms",
             "evidence": [{"paragraph_id": "p52", "quote": "The experimental results demonstrate that the BERT-Span model is more suitable for named entity recognition studies in rehabilitation medicine compared with the BERT-Softmax and BERT-BiLSTM-CRF baseline models"}]},
            {"id": "G_e_noev", "from": "G_span", "to": "G_soft", "relation": "compared_with"},
        ]})
    wjson(os.path.join(w, "graph_part_S2.json"), {
        "source_id": "S2",
        "nodes": [
            {"id": "H_model", "type": "method", "scope": "instance", "name": "BERT-based tourism named entity recognition model", "attribution": "author",
             "evidence": [{"paragraph_id": "p36", "quote": "We created BERT-based tourism named entity recognition model that highlights tourist destinations in one query search results to address this challenge"}],
             "merge_into": "G_bert", "merge_basis": {"basis_type": "same_definition", "reason": "故意写错：把 S2 的模型实例并入通用概念"}},
            {"id": "H_bert", "type": "method", "scope": "concept", "name": "BERT", "attribution": "author",
             "evidence": [{"paragraph_id": "p18", "quote": "we used a model that had been pre-trained utilizing BERT to perform the NER task"}],
             "merge_into": "G_bert"},
            {"id": "H_data", "type": "dataset", "scope": "instance", "name": "various tourism-related community articles and posts", "attribution": "author",
             "evidence": [{"paragraph_id": "p02", "quote": "The dataset is taken from various tourism-related community articles and posts"}]},
        ],
        "edges": [
            {"id": "H_e_cross", "from": "G_span", "to": "H_data", "relation": "evaluated_on",
             "evidence": [{"source_id": "S1", "paragraph_id": "p42", "quote": "the BERT-Span compared to the BERT-softmax, BERT-BiLSTM-CRF models on a self-built rehabilitation corpus"}]},
        ]})
    wjson(os.path.join(w, "queries.json"), {"queries": [
        {"id": "NQ1", "question": "故意声明 answered 但结果为空", "type": "by_type", "params": {"types": ["material"]}, "status": "answered"},
        {"id": "NQ2", "question": "引用了结果子图之外的节点", "type": "neighbors", "params": {"start": "BERT-Span", "depth": 1},
         "answer": "x", "cited": ["H_data"]},
        {"id": "NQ3", "question": "no_result 却有结果且无理由", "type": "search", "params": {"term": "BERT"}, "status": "no_result"},
        {"id": "NQ4", "question": "未知类型", "type": "cypher", "params": {}},
        {"id": "NQ5", "question": "引用不存在的节点", "type": "path", "params": {"from": "BERT-Span", "to": "nonexistent node"}},
        {"id": "NQ6", "question": "no_result 有理由但图谱上查得到", "type": "search", "params": {"term": "BERT"}, "status": "no_result",
         "reason": "故意写错"},
    ]})
    rc, d = run("check_and_build.py", "--work", w, "--out", out, "--case", os.path.join(A, "case.json"))
    codes = {}
    for i in d.get("issues", []):
        codes.setdefault(i["code"], []).append(i["ref"])
    expect("exit code 2 when errors", rc == 2, rc)
    expect("status partial", d.get("status") == "partial", d.get("status"))
    expect("E_QUOTE_NOT_FOUND for typo quote", "E_QUOTE_NOT_FOUND" in codes and "G_e_typo" in codes["E_QUOTE_NOT_FOUND"], codes)
    expect("E_QUOTE_OTHER_SOURCE for mis-attributed quote", "E_QUOTE_OTHER_SOURCE" in codes, codes)
    expect("E_RELATION_TYPE for wrong direction", "E_RELATION_TYPE" in codes and "G_e_dir" in codes["E_RELATION_TYPE"], codes)
    expect("W_NO_CONDITION", "W_NO_CONDITION" in codes, codes)
    expect("E_EDGE_NO_EVIDENCE", "E_EDGE_NO_EVIDENCE" in codes, codes)
    expect("E_MERGE_INSTANCE for cross-paper instance merge", "E_MERGE_INSTANCE" in codes, codes)
    expect("E_MERGE_NO_BASIS", "E_MERGE_NO_BASIS" in codes, codes)
    expect("E_EDGE_SOURCE for cross-paper edge with one-sided evidence", "E_EDGE_SOURCE" in codes, codes)
    expect("E_DUP_NODE for same-name duplicates in one paper", "E_DUP_NODE" in codes, codes)
    expect("E_QUERY_EMPTY", "E_QUERY_EMPTY" in codes, codes)
    expect("E_CITED_OUTSIDE", "E_CITED_OUTSIDE" in codes, codes)
    expect("E_QUERY_TYPE", "E_QUERY_TYPE" in codes, codes)
    expect("E_QUERY_NODE_NOT_FOUND", "E_QUERY_NODE_NOT_FOUND" in codes, codes)
    expect("E_QUERY_NOT_EMPTY", "E_QUERY_NOT_EMPTY" in codes and "NQ6" in codes["E_QUERY_NOT_EMPTY"], codes)
    g = rjson(os.path.join(out, "graph.json"))
    kept = {e["id"] for e in g["edges"]}
    expect("invalid edges are dropped", not kept & {"G_e_typo", "G_e_wrongsrc", "G_e_dir", "G_e_noev", "H_e_cross"}, kept)
    expect("invalid instance merge not applied", not any(n["id"] == "H_model" and n.get("merged_into") == "G_bert" for n in g["nodes"]))
    rep = rjson(os.path.join(out, "validation_report.json"))
    expect("validation_report lists every error", len(rep["errors"]) == d["errors"], (len(rep["errors"]), d["errors"]))
    print("   errors=%d warnings=%d" % (d["errors"], d["warnings"]))

    # ---------------------------------------------------------------- 4. 增量更新：以正常示例的 graph.json 为基础追加新实体
    base = os.path.join(T, "out_pos", "graph.json")
    w2, out2 = os.path.join(T, "w_inc"), os.path.join(T, "out_inc")
    os.makedirs(w2)
    for fn in os.listdir(os.path.join(T, "w_pos")):                 # 只带索引文件，不带旧草稿；再放一份已并入过的旧草稿验证“自动跳过”
        if not fn.startswith("graph_part") and fn != "queries.json":
            shutil.copy(os.path.join(T, "w_pos", fn), w2)
    shutil.copy(os.path.join(EX, "drafts", "graph_part_S1.json"), w2)
    wjson(os.path.join(w2, "graph_part_S2.json"), {"source_id": "S2", "nodes": [
        {"id": "X_new", "type": "result", "scope": "instance", "name": "the F1-score is degraded to 0.61 and 0.29", "attribution": "author",
         "evidence": [{"paragraph_id": "p24", "quote": "By doing so, the F1-score is degraded to 0.61 and 0.29, respectively"}]},
        {"id": "X_lr", "type": "method", "scope": "concept", "name": "learning rate", "attribution": "author",
         "evidence": [{"paragraph_id": "p24", "quote": "We tried 0.0001 and 0.000001 as the other values in terms of learning rates"}]},
        {"id": "S1_bert", "type": "method", "scope": "concept", "name": "BERT", "attribution": "author",
         "evidence": [{"paragraph_id": "p18", "quote": "we used a model that had been pre-trained utilizing BERT to perform the NER task"}]},
    ], "edges": [
        {"id": "X_e1", "from": "X_new", "to": "S1_f1", "relation": "measured_by",
         "evidence": [{"paragraph_id": "p24", "quote": "By doing so, the F1-score is degraded to 0.61 and 0.29, respectively"}]},
        {"id": "X_e2", "from": "S2_model", "to": "S1_bertspan", "relation": "outperforms", "conditions": "F1",
         "evidence": [{"paragraph_id": "p03", "quote": "The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination recommendation system"}]},
    ]})
    wjson(os.path.join(w2, "queries.json"), {"queries": [
        {"id": "IQ1", "question": "增量后 F1 指标度量了哪些结果？", "type": "neighbors",
         "params": {"start": "S1_f1", "direction": "in", "relations": ["measured_by"]}, "answer": "至少包含新增的结果节点", "cited": ["X_new"]}]})
    rc, d2 = run("check_and_build.py", "--work", w2, "--out", out2, "--case", os.path.join(A, "case.json"), "--base-graph", base)
    c2 = {}
    for i in d2.get("issues", []):
        c2.setdefault(i["code"], []).append(i["ref"])
    expect("incremental: id collision with base graph is rejected", "E_ID_COLLISION_BASE" in c2, c2)
    expect("incremental: cross-paper outperforms evidence rejected (E_EDGE_SOURCE)", "E_EDGE_SOURCE" in c2, c2)
    ur = rjson(os.path.join(out2, "update_report.json"))
    g = rjson(os.path.join(out2, "graph.json"))
    ids = {n["id"] for n in g["nodes"]}
    expect("incremental: old draft already in base is skipped silently", ur.get("drafts_already_in_base_skipped") == ["graph_part_S1.json"],
           ur.get("drafts_already_in_base_skipped"))
    expect("incremental: base node ids preserved", ur["id_stability"] and "S1_bertspan" in ids and "S2_model" in ids, ur["lost_node_ids"])
    expect("incremental: new node added", "X_new" in ids and "X_new" in ur["added_nodes"], ur["added_nodes"])
    expect("incremental: update_report written", ur["mode"] == "incremental_update")
    q = {x["id"]: x for x in rjson(os.path.join(out2, "queries.json"))["queries"]}
    expect("incremental: query executed on merged graph", q["IQ1"]["status"] == "answered" and "X_new" in {n["id"] for n in q["IQ1"]["nodes"]},
           q["IQ1"]["status"])

    # ---------------------------------------------------------------- 5. 其他输入形态与无法开展的情况
    rc, d = run("build_index.py", "--input", os.path.join(cases, "B_nested_no_markers"), "--work", os.path.join(T, "w_B"), "--out", os.path.join(T, "out_B"))
    expect("variant B (no manifest, no paragraph markers): two sources", rc == 0 and len(d.get("sources") or []) == 2, d)
    rc, d = run("build_index.py", "--input", os.path.join(cases, "C_xml_and_list"), "--work", os.path.join(T, "w_C"), "--out", os.path.join(T, "out_C"))
    expect("variant C (publisher XML + unlabelled list): two sources", rc == 0 and len(d.get("sources") or []) == 2, d)
    rc, d = run("build_index.py", "--input", os.path.join(cases, "D_broken"), "--work", os.path.join(T, "w_D"), "--out", os.path.join(T, "out_D"))
    expect("variant D (second paper missing, manifest truncated): one source + anomalies",
           rc == 0 and len(d.get("sources") or []) == 1 and d.get("anomalies"), d)
    rc, d = run("build_index.py", "--input", os.path.join(cases, "E_doi_keyed_runs"), "--work", os.path.join(T, "w_E"), "--out", os.path.join(T, "out_E"))
    expect("variant E (DOI-keyed JSON, text in runs arrays): two sources with DOI and title",
           rc == 0 and len(d.get("sources") or []) == 2 and all(s.get("doi") and s.get("title") and s["paragraphs"] >= 40 for s in d["sources"]), d)
    if SCAN_PDF == "written":
        rc, d = run("build_index.py", "--input", os.path.join(cases, "F_text_and_scanned_pdf"), "--work", os.path.join(T, "w_F"), "--out", os.path.join(T, "out_F"))
        expect("variant F (plain text + scanned PDF): two text sources, PDF reported unparsed",
               rc == 0 and len(d.get("sources") or []) == 2 and any("secondary-scan.pdf" in x for x in d.get("anomalies") or []), d)
    else:
        print("SKIP  variant F (scanned PDF): PyMuPDF not installed here (%s)" % SCAN_PDF)
    rc, d = run("build_index.py", "--input", os.path.join(cases, "G_namespace_xml"), "--work", os.path.join(T, "w_G"), "--out", os.path.join(T, "out_G"))
    expect("variant G (namespaced publisher XML only): two sources, DOI/title/authors filled",
           rc == 0 and len(d.get("sources") or []) == 2 and all(s.get("doi") and s.get("title") for s in d["sources"]), d)
    gidx = rjson(os.path.join(T, "w_G", "corpus_index.json"))
    expect("variant G: authors parsed from namespaced XML", all(len(s.get("authors") or []) >= 4 for s in gidx["sources"]), gidx["sources"])
    empty = os.path.join(T, "input_empty")
    os.makedirs(empty)
    rc, d = run("build_index.py", "--input", empty, "--work", os.path.join(T, "w_E"), "--out", os.path.join(T, "out_E"))
    expect("empty input: exit 3 cannot_determine", rc == 3 and d.get("status") == "cannot_determine", (rc, d))
    rc, d = run("start.py", "--input", empty, "--work", os.path.join(T, "w_E"), "--out", os.path.join(T, "out_E"))
    expect("start.py on empty input: exit 3", rc == 3, (rc, d))
    rc, d = run("check_and_build.py", "--work", os.path.join(T, "w_nothing"), "--out", os.path.join(T, "out_nothing"))
    expect("no drafts at all: exit 3", rc == 3, (rc, d))
    p = subprocess.run([PY, os.path.join(S, "inspect_case.py"), "--root", empty], capture_output=True, text=True, encoding="utf-8", env=ENV)
    expect("inspect_case.py without case.json: exit 1 with hint", p.returncode == 1 and "hint" in p.stdout, p.stdout[-200:])

    print("\n%s: %d failed" % ("ALL PASS" if not fails else "FAILED", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
