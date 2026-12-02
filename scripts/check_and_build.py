#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验图谱草稿（实体、关系、合并/不合并、查询）并把它们组装成可查询、可回链原文的图谱与 result.json。

用法:
  python3 check_and_build.py --work /app/work --out /app/output [--case /input/case.json]
                             [--drafts work/graph_part_S1.json ...] [--queries work/queries.json]
                             [--base-graph 旧图谱/graph.json]        # 增量更新：保留既有节点与编号
                             [--no-md]

每次运行都会: 校验 → 写 validation_report.json → 重建 graph.json / graph.md / nodes.csv / edges.csv /
alignment_report.json / queries.json / result.json（在早期 partial 结果上完善，不回退）。
退出码: 0 无 error | 2 存在 error（按报告逐条修复后重跑）| 3 输入缺失

机器可判定的（本脚本）:
  引文是否在所指段落逐字命中、节点名称/别名是否真的出现在该篇证据里、关系两端类型与方向是否合规、
  关系证据是否出自两端都出现的那篇论文（不同论文的实例不得相连）、跨篇合并是否有依据且限于概念、
  同名冲突是否逐对给出“合并 / 不合并”的处置、查询是否真的在图谱上执行并有结果、答案引用是否落在结果子图内。
必须人工/模型确认的: 实体类型是否恰当、概括是否忠实、适用条件是否写全、未报告项是否确实未报告。
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kg_lib import (DEFAULTS, SCHEMA, Corpus, case_identifier, contract_field_names, has_term, map_contract, norm_key, norm_match,
                    now_iso, numbers_missing, read_json, read_jsonl, write_json, write_text)

TYPES = ("researcher", "material", "method", "task", "metric", "dataset", "result", "conclusion")
DEFAULT_SCOPE = {"researcher": "instance", "material": "concept", "method": "concept", "task": "concept",
                 "metric": "concept", "dataset": "instance", "result": "instance", "conclusion": "instance"}
RELATIONS = {
    "addresses": ({"method"}, {"task"}, "方法用于解决某任务"),
    "uses": ({"method"}, {"method", "material", "dataset", "metric"}, "方法使用某工具/材料/数据/指标"),
    "evaluated_on": ({"method", "result"}, {"dataset"}, "在数据集上评测"),
    "measured_by": ({"result"}, {"metric"}, "结果由某指标度量"),
    "compared_with": ({"method", "result", "conclusion"}, {"method", "result", "conclusion"}, "与……作比较"),
    "outperforms": ({"method", "result"}, {"method", "result"}, "优于（必须写明条件）"),
    "supports": ({"result"}, {"conclusion"}, "结果支持某结论"),
    "contradicts": ({"result", "conclusion"}, {"result", "conclusion"}, "与……相矛盾"),
    "composed_of": ({"material", "method", "dataset"}, {"material", "method", "dataset"}, "由……组成"),
    "instance_of": (set(TYPES), set(TYPES), "本文特有实例隶属于某通用概念（类型须相同）"),
    "authored_by": ({"paper"}, {"researcher"}, "论文作者"),
    "reported_in": ({"result", "conclusion", "dataset"}, {"paper"}, "结果/结论/数据出自某论文"),
}
ATTRIBUTIONS = ("author", "cited", "mixed")      # author=本文作者的工作；cited=转述被引工作；mixed=两者都有
MERGE_TYPES = ("same_full_name", "same_definition", "same_identifier", "same_affiliation", "context_compatible", "other")
HEDGE_RE = re.compile(r"\b(may|might|could|would|possibly|potentially|likely|unlikely|suggests?|suggested|speculat\w*|"
                      r"presumabl\w*|appear\w* to|seems? to|hypothesi[sz]e\w*|it is (?:possible|likely) that)\b", re.I)
QUERY_TYPES = ("neighbors", "subgraph", "path", "by_type", "shared_across_sources", "cross_paper", "compare",
               "evidence_of", "search")
LIST_KEYS = ("nodes", "edges", "merges", "not_merged", "conflicts", "not_reported", "uncertainties", "notes")


# ------------------------------------------------------------------ 小工具
def add_issue(issues, level, code, msg, ref=None):
    issues.append({"level": level, "code": code, "message": msg, "ref": ref})


def log_step(work, step, action, **kw):
    rec = {"step": step, "action": action, "at": now_iso()}
    rec.update(kw)
    try:
        with open(os.path.join(work, "changes.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def short(s, n=70):
    s = (s or "").replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ 读取草稿
def load_drafts(paths, issues):
    """合并多份草稿：列表字段拼接；source_id / paragraph_id 作为该份草稿内证据的默认值随节点带走。"""
    merged = {k: [] for k in LIST_KEYS}
    merged["relation_extensions"] = {}
    merged["task_requirements"] = {}
    for p in paths:
        try:
            d = read_json(p)
        except Exception as e:
            add_issue(issues, "error", "E_DRAFT_JSON", "草稿不是合法 JSON: %s (%s)" % (p, str(e)[:80]))
            continue
        if not isinstance(d, dict):
            add_issue(issues, "error", "E_DRAFT_JSON", "草稿顶层必须是对象: %s" % p)
            continue
        for k in LIST_KEYS:
            v = d.get(k)
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        item["_dsrc"] = d.get("source_id") or d.get("s")
                        item["_dpara"] = d.get("paragraph_id") or d.get("p")
                        item["_draft"] = os.path.basename(p)
                merged[k].extend([x for x in v if x is not None])
        for k in ("status", "status_reason"):
            if d.get(k) is not None:
                merged[k] = d[k]
        ext = d.get("relation_extensions")
        if isinstance(ext, dict):
            merged["relation_extensions"].update(ext)
        tr = d.get("task_requirements")                       # 题面点名的实体类型 / 关系类型 / 查询要求，用于覆盖度自查
        if isinstance(tr, dict):
            merged["task_requirements"].update(tr)
    return merged


# ------------------------------------------------------------------ 证据
EV_SRC = ("source_id", "s", "source")
EV_PAR = ("paragraph_id", "p", "para_id", "pid")
EV_QUOTE = ("quote", "q", "text")


def first_key(d, keys):
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return None


def parse_evidence(item, dsrc, dpara, corpus, resolve_source, issues, where, base_from=False):
    """把一条证据（对象 / [源,段,引] / [段,引] / 纯引文）解析并核验。返回证据 dict 或 None。"""
    kind, attribution = None, None
    if isinstance(item, dict):
        s, p, q = first_key(item, EV_SRC) or dsrc, first_key(item, EV_PAR) or dpara, first_key(item, EV_QUOTE)
        kind, attribution = item.get("kind"), item.get("attribution")
    elif isinstance(item, list) and 2 <= len(item) <= 3:
        if len(item) == 3:
            s, p, q = item
        else:
            s, (p, q) = dsrc, item
    elif isinstance(item, str):
        s, p, q = dsrc, dpara, item
    else:
        add_issue(issues, "error", "E_EVIDENCE_FORM", "证据格式无法识别（应为对象、[源,段,引] 或引文字符串）", where)
        return None
    if kind == "manifest":                                   # 清单元数据（如作者、DOI），不对应正文段落
        sid = resolve_source(s) if s else None
        return {"source_id": sid, "paragraph_id": None, "quote": q or "", "kind": "manifest",
                "location": {"kind": "manifest"}, "verified": "metadata"}
    if not q or not isinstance(q, str):
        add_issue(issues, "error", "E_EVIDENCE_QUOTE", "证据缺少引文 quote", where)
        return None
    nq = norm_match(q)
    if len(nq) < 6 or len(nq) > 600:
        add_issue(issues, "error", "E_QUOTE_LEN", "引文归一化后须为 6–600 字符（现为 %d）: %s" % (len(nq), short(q)), where)
        return None
    if not s:
        add_issue(issues, "error", "E_EVIDENCE_SOURCE", "证据缺少 source_id（可在草稿顶层写 source_id 作为默认值）", where)
        return None
    sid = resolve_source(s)
    if sid is None:
        add_issue(issues, "error", "E_SOURCE_UNKNOWN", "source_id `%s` 不在语料里（可用 S1/S2 或清单里的 source_id）" % s, where)
        return None
    if base_from and sid not in corpus.by_source:            # 增量模式：旧论文不在当前索引里，沿用上次核验结果
        return {"source_id": sid, "paragraph_id": p, "quote": q, "location": {"kind": "inherited"},
                "verified": "inherited_from_base"}
    if not p:
        add_issue(issues, "error", "E_EVIDENCE_PARAGRAPH", "证据缺少 paragraph_id", where)
        return None
    hit, hint = corpus.find_quote(q, sid, p)
    if not hit:
        if hint and hint[0][0] != sid:
            add_issue(issues, "error", "E_QUOTE_OTHER_SOURCE",
                      "引文不在 %s 而在 %s:%s —— 证据的论文归属写错了" % (sid, hint[0][0], hint[0][1]), where)
        elif hint:
            add_issue(issues, "error", "E_QUOTE_NOT_FOUND",
                      "引文未在 %s:%s 逐字命中（开头 16 字出现在 %s）；请逐字复制，不要改写" % (
                          sid, p, ", ".join("%s:%s" % h for h in hint)), where)
        else:
            add_issue(issues, "error", "E_QUOTE_NOT_FOUND", "引文未在 %s:%s 逐字命中；请逐字复制，不要改写: %s" % (sid, p, short(q)), where)
        return None
    row = corpus.by_key[hit]
    if row["file"].lower().endswith(".pdf"):
        loc = {"kind": "pdf_page", "page": (row.get("meta") or {}).get("page")}
    elif row.get("synthetic_id"):
        loc = {"kind": "synthetic_index"}
    else:
        loc = {"kind": "paragraph_id"}
    ev = {"source_id": sid, "paragraph_id": p, "quote": q, "location": loc, "verified": "verbatim"}
    if attribution:
        ev["attribution"] = attribution
    return ev


def make_resolver(sources_meta):
    m = {}
    for s in sources_meta:
        m[str(s["source_id"])] = s["source_id"]
        if s.get("label"):
            m[str(s["label"])] = s["source_id"]
        if s.get("doi"):
            m[str(s["doi"])] = s["source_id"]

    def resolve(tok):
        if tok is None:
            return None
        tok = str(tok).strip()
        if tok in m:
            return m[tok]
        nk = norm_key(tok)
        for k, v in m.items():
            if norm_key(k) == nk:
                return v
        return None

    return resolve


# ------------------------------------------------------------------ 节点
def paper_id(sources_meta, sid):
    for s in sources_meta:
        if s["source_id"] == sid:
            return "P_%s" % (s.get("label") or s["source_id"])
    return None


def auto_nodes(sources_meta):
    """由清单元数据自动建论文节点与作者节点（证据为清单，不冒充正文段落）。"""
    nodes = {}
    for s in sources_meta:
        sid, lab = s["source_id"], (s.get("label") or s["source_id"])
        pid = "P_%s" % lab
        nodes[pid] = {"id": pid, "type": "paper", "name": s.get("title") or sid, "scope": "instance",
                      "aliases": [x for x in (s.get("doi"), sid) if x], "description": "", "attribution": "author",
                      "evidence": [{"source_id": sid, "paragraph_id": None, "quote": (s.get("title") or sid)[:300],
                                    "kind": "manifest", "location": {"kind": "manifest"}, "verified": "metadata"}],
                      "source_ids": [sid], "auto": True,
                      "keys": {norm_key(x) for x in (s.get("title") or sid, sid, s.get("doi")) if x}}
        for i, name in enumerate(s.get("authors") or [], 1):
            if not isinstance(name, str) or not name.strip():
                continue
            rid = "R_%s_%d" % (lab, i)
            nodes[rid] = {"id": rid, "type": "researcher", "name": name.strip(), "scope": "instance", "aliases": [],
                          "description": "", "attribution": "author",
                          "evidence": [{"source_id": sid, "paragraph_id": None, "quote": name.strip(), "kind": "manifest",
                                        "location": {"kind": "manifest"}, "verified": "metadata"}],
                          "source_ids": [sid], "auto": True, "keys": {norm_key(name)}}
    return nodes


def build_nodes(raw_nodes, nodes, corpus, resolve_source, issues):
    counter = [0]

    def next_id():
        counter[0] += 1
        return "N%03d" % counter[0]

    for raw in raw_nodes:
        if not isinstance(raw, dict):
            add_issue(issues, "error", "E_NODE_FORM", "节点必须是对象")
            continue
        nid = raw.get("id") or next_id()
        if nid in nodes and not nodes[nid].get("auto"):
            add_issue(issues, "error", "E_DUP_ID", "节点 id 重复: %s（每份草稿用不同前缀，如 S1_ / S2_）" % nid, nid)
            continue
        where = nid
        ntype = (raw.get("type") or "").strip().lower()
        if ntype not in TYPES:
            add_issue(issues, "error", "E_NODE_TYPE", "type `%s` 不在取值内 %s" % (raw.get("type"), list(TYPES)), where)
            continue
        name = (raw.get("name") or raw.get("label") or "").strip()
        if not name:
            add_issue(issues, "error", "E_NODE_NAME", "节点缺少 name（原文中的写法）", where)
            continue
        scope = (raw.get("scope") or DEFAULT_SCOPE[ntype]).strip().lower()
        if scope not in ("concept", "instance"):
            add_issue(issues, "error", "E_NODE_SCOPE", "scope 须为 concept 或 instance", where)
            continue
        aliases = [str(x).strip() for x in (raw.get("aliases") or []) if str(x).strip() and str(x).strip() != name]
        ev_raw = raw.get("evidence") or []
        if not isinstance(ev_raw, list):
            ev_raw = [ev_raw]
        is_auto = False
        if nid in nodes and nodes[nid].get("auto"):        # 草稿补充自动节点（论文/作者）：追加别名/证据/合并设定
            base = nodes[nid]
            is_auto = True
            ev_raw = list(ev_raw) + [dict(e) for e in base["evidence"]]
            aliases = sorted(set(aliases) | set(base["aliases"]))
            scope = raw.get("scope") or base["scope"]
        if not ev_raw:
            add_issue(issues, "error", "E_NODE_NO_EVIDENCE", "节点没有任何证据（source_id + paragraph_id + 原文短引）", where)
            continue
        evidence = []
        for item in ev_raw:
            ev = parse_evidence(item, raw.get("_dsrc"), raw.get("_dpara"), corpus, resolve_source, issues, where)
            if ev:
                evidence.append(ev)
        if not evidence:
            continue
        keys = {norm_key(name)} | {norm_key(x) for x in aliases}
        keys.discard("")
        node = {"id": nid, "type": ntype, "name": name, "scope": scope, "aliases": sorted(set(aliases)),
                "description": (raw.get("description") or "").strip(),
                "attribution": raw.get("attribution") or "unspecified", "evidence": evidence,
                "source_ids": sorted({e["source_id"] for e in evidence if e.get("source_id")}),
                "keys": keys, "draft": raw.get("_draft"), "auto": is_auto}
        if raw.get("merge_into"):
            node["merge_into"] = raw["merge_into"]
            node["merge_basis"] = raw.get("merge_basis") or {}
        # 名称/别名必须真的出现在每一篇证据的引文里
        for sid in node["source_ids"]:
            quotes = [e["quote"] for e in evidence if e["source_id"] == sid]
            if not any(k and any(has_term(q, k) for q in quotes) for k in keys):
                add_issue(issues, "error", "E_NAME_NOT_IN_EVIDENCE",
                          "name/aliases 在 %s 的证据引文里都没有出现：把该篇的写法加入 aliases，或删掉这条证据" % sid, where)
        para_srcs = {e["source_id"] for e in evidence if e.get("paragraph_id")}
        if node["attribution"] not in ATTRIBUTIONS:
            add_issue(issues, "warning", "W_ATTRIBUTION", "%s 的 attribution=%r；请写明 author（本文作者的工作）/ cited（转述被引工作）/ mixed" % (
                nid, node["attribution"]), nid)
        if scope == "instance" and len(para_srcs) > 1:
            add_issue(issues, "error", "E_INSTANCE_MULTI_SOURCE",
                      "instance 节点只能属于一篇论文，现在 %s 都有正文证据；若是跨篇通用对象请改为 concept" % sorted(para_srcs), where)
        nodes[nid] = node
    return nodes


def resolve_ref(ref, nodes, issues, where, code="E_REF_NOT_FOUND"):
    """把 id / 名称 / 别名 / {name, source_id} 解析成节点 id。"""
    if ref is None:
        return None
    if isinstance(ref, dict):
        nk = norm_key(ref.get("name") or "")
        cands = [nid for nid, n in nodes.items() if nk in n["keys"]
                 and (not ref.get("source_id") or ref["source_id"] in n["source_ids"] or ref["source_id"] == nid)]
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1:
            exact = [c for c in cands if norm_key(nodes[c]["name"]) == nk]
            if len(exact) == 1:
                return exact[0]
            add_issue(issues, "error", "E_REF_AMBIGUOUS", "`%s` 对应多个节点 %s，请改用节点 id" % (ref.get("name"), cands), where)
            return None
        add_issue(issues, "error", code, "找不到名为 `%s` 的节点" % ref.get("name"), where)
        return None
    ref = str(ref)
    if ref in nodes:
        return ref
    nk = norm_key(ref)
    cands = [nid for nid, n in nodes.items() if nk and nk in n["keys"]]
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1:
        exact = [c for c in cands if norm_key(nodes[c]["name"]) == nk]
        if len(exact) == 1:
            return exact[0]
        add_issue(issues, "error", "E_REF_AMBIGUOUS", "`%s` 对应多个节点 %s，请改用节点 id" % (ref, cands), where)
        return None
    add_issue(issues, "error", code, "引用了不存在的节点 `%s`" % ref, where)
    return None


def resolve_ref_quiet(ref, nodes):
    """resolve_ref 的静默版：找不到时返回 None 且不报错（用于“名称 + 论文”这类可不建节点的候选）。"""
    return resolve_ref(ref, nodes, [], "not_merged") if isinstance(ref, dict) else None


# ------------------------------------------------------------------ 合并
def apply_merges(nodes, raw_edges, merges_list, issues):
    merges_done = []
    # 1) 草稿里的 merges 列表 → 写回节点的 merge_into（既有图谱的节点永远当保留方）
    for m in merges_list or []:
        if not isinstance(m, dict):
            continue
        a, b = resolve_ref(m.get("a"), nodes, issues, "merges"), resolve_ref(m.get("b"), nodes, issues, "merges")
        if not a or not b or a == b:
            continue
        if nodes[a].get("from_base") and not nodes[b].get("from_base"):
            a, b = b, a                                      # a = 被并方，b = 保留方
        nodes[a]["merge_into"] = b
        nodes[a]["merge_basis"] = {"basis_type": m.get("basis_type"), "reason": m.get("reason") or m.get("basis")}
    # 2) 校验每条合并
    for nid in list(nodes):
        n = nodes[nid]
        if not n.get("merge_into"):
            continue
        tgt = resolve_ref(n["merge_into"], nodes, issues, nid)
        if not tgt or tgt == nid:
            n.pop("merge_into", None)
            continue
        n["merge_into"] = tgt
        t = nodes[tgt]
        basis = n.get("merge_basis") or {}
        cross = not (set(n["source_ids"]) & set(t["source_ids"]))
        bad = None
        if cross and (n["scope"] != "concept" or t["scope"] != "concept"):
            bad = ("E_MERGE_INSTANCE", "%s → %s：跨篇不得合并 instance 节点（样本、模型实例、数据集实例、结果各属其文，只能用 instance_of 挂到概念）" % (nid, tgt))
        elif n.get("from_base") and not t.get("from_base"):
            bad = ("E_MERGE_REWRITES_BASE", "%s 是既有图谱的节点，不能并入新节点；应让新节点 merge_into 既有节点" % nid)
        elif n["type"] != t["type"]:
            bad = ("E_MERGE_TYPE", "%s → %s：类型不同（%s vs %s），同名不同类不得合并" % (nid, tgt, n["type"], t["type"]))
        elif not (basis.get("reason") or "").strip():
            bad = ("E_MERGE_NO_BASIS", "%s → %s：合并缺少 merge_basis.reason（凭什么认为是同一对象）" % (nid, tgt))
        elif n["type"] == "researcher" and cross and basis.get("basis_type") not in ("same_identifier", "same_affiliation"):
            bad = ("E_MERGE_RESEARCHER", "%s → %s：跨篇同名研究者只有在给出同一机构/同一标识（如 ORCID）证据时才可合并" % (nid, tgt))
        if bad:
            add_issue(issues, "error", bad[0], bad[1], nid)
            n.pop("merge_into", None)
            continue
        if basis.get("basis_type") not in MERGE_TYPES:
            add_issue(issues, "warning", "W_MERGE_BASIS_TYPE", "%s → %s：basis_type 建议取 %s 之一" % (nid, tgt, list(MERGE_TYPES)), nid)
    # 3) 一个节点只能并入一个目标
    holders = {}
    for nid, n in nodes.items():
        if n.get("merge_into"):
            holders.setdefault(nid, set()).add(n["merge_into"])
    for nid, tgts in holders.items():
        if len(tgts) > 1:
            add_issue(issues, "error", "E_MERGE_CONFLICT", "%s 被合并到多个不同节点 %s" % (nid, sorted(tgts)), nid)
            nodes[nid].pop("merge_into", None)
    # 4) 链路压平（a→b→c 变 a→c），并检查环
    for nid in list(nodes):
        n = nodes[nid]
        if not n.get("merge_into"):
            continue
        seen, cur = [nid], n["merge_into"]
        while nodes.get(cur, {}).get("merge_into") and cur not in seen:
            seen.append(cur)
            cur = nodes[cur]["merge_into"]
        if cur in seen:
            add_issue(issues, "error", "E_MERGE_CYCLE", "合并关系成环: %s" % seen, nid)
            for x in seen:
                nodes[x].pop("merge_into", None)
        else:
            n["merge_into"] = cur
    # 5) 执行：被并方的别名/证据并入保留方，边自动改接
    absorbed = {}
    for nid in list(nodes):
        n = nodes[nid]
        tgt = n.get("merge_into")
        if not tgt or tgt not in nodes or tgt == nid:
            continue
        t = nodes[tgt]
        t["aliases"] = sorted((set(t["aliases"]) | set(n["aliases"]) | {n["name"]}) - {t["name"]})
        t["keys"] |= n["keys"]
        t["evidence"] = t["evidence"] + n["evidence"]
        t["source_ids"] = sorted(set(t["source_ids"]) | set(n["source_ids"]))
        if n["description"] and n["description"] not in t["description"]:
            t["description"] = (t["description"] + "；" + n["description"]).strip("；")
        rec = {"absorbed": nid, "absorbed_name": n["name"], "kept": tgt, "type": t["type"],
               "basis_type": (n.get("merge_basis") or {}).get("basis_type"),
               "reason": (n.get("merge_basis") or {}).get("reason"),
               "sources_joined": sorted(set(t["source_ids"]))}
        t.setdefault("merged_from", []).extend([nid] + n.get("merged_from", []))
        t.setdefault("merge_records", []).append(rec)
        merges_done.append(rec)
        absorbed[nid] = tgt
        del nodes[nid]
    for raw in raw_edges:
        if isinstance(raw, dict):
            for k in ("from", "src", "to", "dst"):
                if raw.get(k) in absorbed:
                    raw[k] = absorbed[raw[k]]
    # 6) 合并后：保留节点在每一篇里都要有名称/别名的原文出现
    for nid, n in nodes.items():
        if not n.get("merged_from"):
            continue
        for sid in n["source_ids"]:
            quotes = [e["quote"] for e in n["evidence"] if e["source_id"] == sid and e.get("paragraph_id")]
            if quotes and not any(has_term(q, k) for k in n["keys"] for q in quotes):
                add_issue(issues, "error", "E_NAME_NOT_IN_EVIDENCE", "合并后节点在 %s 的证据里没有出现其任何名称/别名" % sid, nid)
    return merges_done


# ------------------------------------------------------------------ 边
def build_edges(raw_edges, nodes, corpus, resolve_source, relations, issues):
    edges, counter = [], [0]
    for raw in raw_edges:
        if not isinstance(raw, dict):
            add_issue(issues, "error", "E_EDGE_FORM", "边必须是对象")
            continue
        counter[0] += 1
        eid = raw.get("id") or ("e%03d" % counter[0])
        where = eid
        f = resolve_ref(raw.get("from", raw.get("src")), nodes, issues, where)
        t = resolve_ref(raw.get("to", raw.get("dst")), nodes, issues, where)
        rel = (raw.get("relation") or raw.get("rel") or "").strip()
        if rel not in relations:
            add_issue(issues, "error", "E_RELATION_UNKNOWN", "关系 `%s` 不在词表内；可用: %s（确需新类型请在草稿 relation_extensions 里声明）" % (
                rel, sorted(relations)), where)
            continue
        if not f or not t:
            continue
        if f == t:
            add_issue(issues, "error", "E_SELF_LOOP", "关系的两端是同一个节点", where)
            continue
        fs, ts, _ = relations[rel]
        if nodes[f]["type"] not in fs or nodes[t]["type"] not in ts:
            add_issue(issues, "error", "E_RELATION_TYPE", "`%s` 要求 %s → %s，现在是 %s(%s) → %s(%s)；方向或类型不对" % (
                rel, sorted(fs), sorted(ts), nodes[f]["name"], nodes[f]["type"], nodes[t]["name"], nodes[t]["type"]), where)
            continue
        if rel == "instance_of" and (nodes[f]["scope"] != "instance" or nodes[t]["scope"] != "concept"
                                     or nodes[f]["type"] != nodes[t]["type"]):
            add_issue(issues, "error", "E_INSTANCE_OF", "instance_of 须从 instance 指向同类型 concept 节点", where)
            continue
        ev_raw = raw.get("evidence") or []
        if not isinstance(ev_raw, list):
            ev_raw = [ev_raw]
        if not ev_raw:
            add_issue(issues, "error", "E_EDGE_NO_EVIDENCE", "关系没有证据；只凭共现或常识不能连边", where)
            continue
        evidence = []
        for item in ev_raw:
            ev = parse_evidence(item, raw.get("_dsrc"), raw.get("_dpara"), corpus, resolve_source, issues, where,
                                base_from=raw.get("_from_base"))
            if ev:
                evidence.append(ev)
        if not evidence:
            continue
        for ev in evidence[:]:                            # 关系必须出自两端都出现的那篇论文；不满足的证据剔除，剔光则整条边不要
            s = ev["source_id"]
            if s and (s not in nodes[f]["source_ids"] or s not in nodes[t]["source_ids"]):
                add_issue(issues, "error", "E_EDGE_SOURCE",
                          "证据出自 %s，但 %s / %s 至少一端没有在该篇出现；不同论文的对象不能靠一篇的证据直接相连（这条边已剔除）" % (
                              s, nodes[f]["name"], nodes[t]["name"]), where)
                evidence.remove(ev)
        if not evidence:
            continue
        para_hit, seen = False, set()
        for src in {ev_["source_id"] for ev_ in evidence if ev_.get("paragraph_id")}:
            by_para = {}
            for ev_ in evidence:
                if ev_["source_id"] == src and ev_.get("paragraph_id"):
                    by_para.setdefault(ev_["paragraph_id"], []).append(ev_["quote"])
            for qs in by_para.values():
                joint = " ".join(qs)
                fin = [k for k in nodes[f]["keys"] if k and has_term(joint, k)]
                tin = [k for k in nodes[t]["keys"] if k and has_term(joint, k)]
                if fin:
                    seen.add(f)
                if tin:
                    seen.add(t)
                if any(has_term(q, kf) and has_term(q, kt) for q in qs for kf in fin for kt in tin):
                    para_hit = True
        strength = "direct" if para_hit else ("same_paragraph" if len(seen) == 2 else "indirect")
        indirect_reason = (raw.get("indirect_reason") or "").strip()
        if strength == "indirect" and not indirect_reason:
            add_issue(issues, "warning", "W_EDGE_INDIRECT",
                      "证据引文里没有同时出现两端（%s / %s）；请在同一段再补一句含另一端的原文；"
                      "原文确实只用代词或简称提到其中一端时，写 indirect_reason 说明指代关系" % (
                          nodes[f]["name"], nodes[t]["name"]), where)
        cond = (raw.get("conditions") or raw.get("condition") or "").strip()
        if rel == "outperforms" and not cond:
            add_issue(issues, "warning", "W_NO_CONDITION", "outperforms 必须写明适用条件（数据集、指标、设置）", where)
        if cond:
            miss = numbers_missing(cond, " ".join(e["quote"] for e in evidence))
            if miss:
                add_issue(issues, "warning", "W_NUMBERS", "conditions 里的数值 %s 未在证据引文出现，请核对" % miss[:6], where)
        modality = raw.get("modality") or "asserted"
        if modality not in ("asserted", "hedged"):
            add_issue(issues, "warning", "W_MODALITY", "modality=%r；应为 asserted（原文明确断言）或 hedged（原文只是推测）" % modality, where)
        if raw.get("attribution") not in ATTRIBUTIONS:
            add_issue(issues, "warning", "W_ATTRIBUTION", "边的 attribution=%r；请写明 author / cited / mixed" % raw.get("attribution"), where)
        if HEDGE_RE.search(" ".join(e["quote"] for e in evidence)) and modality == "asserted" and not raw.get("_from_base"):
            add_issue(issues, "warning", "W_HEDGED", "证据里带有推测措辞（may/might/suggest…）；若原文只是推测请标 modality=hedged", where)
        edges.append({"id": eid, "from": f, "to": t, "relation": rel, "conditions": cond,
                      "attribution": raw.get("attribution") or "unspecified", "modality": modality,
                      "strength": strength, "evidence": evidence,
                      "indirect_reason": indirect_reason if strength == "indirect" and indirect_reason else None,
                      "source_ids": sorted({e["source_id"] for e in evidence if e.get("source_id")}),
                      "draft": raw.get("_draft"), "from_base": bool(raw.get("_from_base"))})
    ids = set()
    for e in edges:
        if e["id"] in ids:
            add_issue(issues, "error", "E_EDGE_DUP_ID", "边 id 重复: %s" % e["id"], e["id"])
            e["id"] = e["id"] + "_dup"
        ids.add(e["id"])
    return edges


# ------------------------------------------------------------------ 同名冲突
def check_collisions(nodes, edges, not_merged, corpus, resolve_source, issues):
    nm_pairs, nm_records = set(), []
    for nm in not_merged or []:
        if not isinstance(nm, dict):
            continue
        a, b = nm.get("a"), nm.get("b")
        # 以 {name, source_id} 给出的候选是“某篇里的一个提法”，不要求已经建成节点
        aid = resolve_ref(a, nodes, issues, "not_merged") if not isinstance(a, dict) else resolve_ref_quiet(a, nodes)
        bid = resolve_ref(b, nodes, issues, "not_merged") if not isinstance(b, dict) else resolve_ref_quiet(b, nodes)
        reason = (nm.get("reason") or "").strip()
        if not reason:
            add_issue(issues, "error", "E_NOT_MERGED_NO_REASON", "not_merged 条目缺少 reason（为什么不合并）", "not_merged")
        for side in (a, b):
            if isinstance(side, dict):                      # 以“名称 + 论文”给出的候选：名称必须真的在该篇出现
                sid = resolve_source(side.get("source_id") or side.get("s"))
                surf = side.get("name") or ""
                if not sid or not surf:
                    add_issue(issues, "error", "E_NOT_MERGED_FORM", "not_merged 的候选须写成节点 id/名称，或 {name, source_id}", "not_merged")
                elif not any(has_term(v, surf) for k, v in corpus.norm.items() if k[0] == sid):
                    add_issue(issues, "error", "E_NOT_MERGED_UNSUPPORTED",
                              "`%s` 并没有在 %s 的正文里出现，不能作为“同名不合并”的候选" % (side.get("name"), sid), "not_merged")
        if aid and bid and aid != bid:
            nm_pairs.add(frozenset((aid, bid)))
        nm_records.append({"a": a, "b": b, "node_ids": [x for x in (aid, bid) if x], "reason": reason,
                           "kind": "node_pair" if (aid and bid and aid != bid) else "surface_pair"})
    inst_of = {frozenset((e["from"], e["to"])) for e in edges if e["relation"] == "instance_of"}
    ids = sorted(nodes)
    collisions = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            na, nb = nodes[a], nodes[b]
            shared = (na["keys"] & nb["keys"]) - {""}
            if not shared:
                continue
            same_src = set(na["source_ids"]) & set(nb["source_ids"])
            rec = {"a": a, "b": b, "shared": sorted(shared)[:5], "a_sources": na["source_ids"], "b_sources": nb["source_ids"]}
            if frozenset((a, b)) in inst_of:
                rec["disposition"] = "instance_of"
            elif frozenset((a, b)) in nm_pairs:
                rec["disposition"] = "kept_distinct"
            elif same_src and na["type"] == nb["type"]:
                rec["disposition"] = "unresolved_duplicate"
                add_issue(issues, "error", "E_DUP_NODE", "%s 与 %s 在同一篇里同名同类（%s）却分成两个节点：请合并，或在 not_merged 里声明它们是不同对象" % (
                    a, b, rec["shared"][:1]), [a, b])
            else:
                rec["disposition"] = "unresolved_collision"
                add_issue(issues, "warning", "W_UNRESOLVED_COLLISION", "%s 与 %s 名称/别名相同（%s）但分成两个节点：请给出处置 —— 确为同一概念则 merge_into 并写依据；不是同一对象则写入 not_merged 并写理由" % (
                    a, b, rec["shared"][:1]), [a, b])
            collisions.append(rec)
    linked = {frozenset((e["from"], e["to"])) for e in edges}
    similar = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if any(c["a"] == a and c["b"] == b for c in collisions):
                continue
            if nodes[a].get("auto") or nodes[b].get("auto"):       # 论文题目与作者姓名不参与近似名比较
                continue
            if frozenset((a, b)) in linked or frozenset((a, b)) in nm_pairs:
                continue                                           # 已有明确的关系边或已声明不合并，不算“漏了合并”
            ka, kb = norm_key(nodes[a]["name"]), norm_key(nodes[b]["name"])
            if ka and kb and ka != kb and min(len(ka), len(kb)) >= 6 and nodes[a]["type"] == nodes[b]["type"] \
                    and (ka in kb or kb in ka) \
                    and set(nodes[a]["source_ids"]) != set(nodes[b]["source_ids"]):
                similar.append({"a": a, "b": b, "names": [nodes[a]["name"], nodes[b]["name"]]})
    if similar:
        add_issue(issues, "warning", "W_SIMILAR_NAME", "%d 对名称互相包含且分属不同论文的节点（如 %s），请确认是不同对象还是漏了合并" % (
            len(similar), " / ".join(similar[0]["names"])), similar[0]["b"])
    return collisions, nm_records, similar


# ------------------------------------------------------------------ 查询
def adjacency(nodes, edges):
    adj = {nid: [] for nid in nodes}
    for e in edges:
        adj.setdefault(e["from"], []).append((e["to"], e, "out"))
        adj.setdefault(e["to"], []).append((e["from"], e, "in"))
    return adj


def compact_node(n, lab):
    d = {"id": n["id"], "type": n["type"], "name": n["name"], "scope": n["scope"],
         "sources": [lab.get(s, s) for s in n["source_ids"]]}
    if n.get("merged_from"):
        d["merged_from"] = n["merged_from"]
    return d


def compact_edge(e, nodes, lab):
    return {"id": e["id"], "from": e["from"], "to": e["to"], "relation": e["relation"],
            "from_name": nodes[e["from"]]["name"], "to_name": nodes[e["to"]]["name"],
            "conditions": e["conditions"], "modality": e["modality"], "strength": e["strength"],
            "attribution": e["attribution"], "sources": [lab.get(s, s) for s in e["source_ids"]]}


def collect_evidence(node_ids, edge_ids, nodes, edges_by_id, cap=60):
    ev = []
    for nid in node_ids:
        for e in nodes[nid]["evidence"]:
            if e.get("paragraph_id"):
                ev.append({"of": "node", "id": nid, "source_id": e["source_id"], "paragraph_id": e["paragraph_id"],
                           "quote": e["quote"], "location": e.get("location", {})})
    for eid in edge_ids:
        for e in edges_by_id[eid]["evidence"]:
            if e.get("paragraph_id"):
                ev.append({"of": "edge", "id": eid, "source_id": e["source_id"], "paragraph_id": e["paragraph_id"],
                           "quote": e["quote"], "location": e.get("location", {})})
    return ev[:cap], len(ev) > cap


def run_query(q, nodes, edges, edges_by_id, adj, lab, issues):
    qid = q.get("id") or (q.get("question") or "")[:30]
    qtype = (q.get("type") or "neighbors").strip()
    params = q.get("params") or {}
    nids, eids = [], []
    rev = {v: k for k, v in lab.items()}

    def N(tok):
        return resolve_ref(tok, nodes, issues, qid, "E_QUERY_NODE_NOT_FOUND")

    def S(tok):
        tok = str(tok)
        if tok in lab:
            return lab[tok]
        if tok in rev:
            return rev[tok]
        for s in {s for n in nodes.values() for s in n["source_ids"]}:
            if norm_key(tok) == norm_key(s):
                return s
        add_issue(issues, "error", "E_QUERY_SOURCE_NOT_FOUND", "查询里的 source `%s` 不在语料里" % tok, qid)
        return None

    if qtype in ("neighbors", "subgraph"):
        starts = params.get("start") or params.get("node") or params.get("nodes")
        starts = starts if isinstance(starts, list) else [starts]
        sids = [x for x in (N(s) for s in starts) if x]
        depth = max(1, min(int(params.get("depth") or 1), 3))
        rels = params.get("relations") or None
        direction = params.get("direction") or "both"
        types = set(params.get("types") or []) or None
        visited, frontier, used = set(sids), set(sids), set()
        for _ in range(depth):
            nxt = set()
            for cur in frontier:
                for other, e, dr in adj.get(cur, []):
                    if rels and e["relation"] not in rels:
                        continue
                    if (direction == "out" and dr != "out") or (direction == "in" and dr != "in"):
                        continue
                    if types and nodes[other]["type"] not in types:
                        continue
                    used.add(e["id"])
                    if other not in visited:
                        nxt.add(other)
            frontier = nxt
            visited |= nxt
        nids, eids = sorted(visited), sorted(used)
    elif qtype == "path":
        A, B = N(params.get("from")), N(params.get("to"))
        maxd = max(1, min(int(params.get("max_depth") or 4), 4))
        if A and B:
            def bfs(s):
                dist, qq = {s: 0}, [s]
                while qq:
                    x = qq.pop(0)
                    if dist[x] >= maxd:
                        continue
                    for o, e, _ in adj.get(x, []):
                        if o not in dist:
                            dist[o] = dist[x] + 1
                            qq.append(o)
                return dist
            da, db = bfs(A), bfs(B)
            L = db.get(A)
            if L is None:
                nids, eids = [A, B], []
            else:
                on = [x for x in nodes if x in da and x in db and da[x] + db[x] == L]
                nids = sorted(on)
                eids = sorted(e["id"] for e in edges if e["from"] in on and e["to"] in on and abs(da[e["from"]] - da[e["to"]]) == 1)
    elif qtype == "by_type":
        types = params.get("types") or ([params.get("type")] if params.get("type") else [])
        srcs = params.get("sources") or []
        srcs = [x for x in (S(s) for s in (srcs if isinstance(srcs, list) else [srcs])) if x]
        nids = sorted(n for n, v in nodes.items() if (not types or v["type"] in types)
                      and (not srcs or any(s in v["source_ids"] for s in srcs)))
        eids = [e["id"] for e in edges if e["from"] in nids and e["to"] in nids] if params.get("with_edges") else []
    elif qtype in ("shared_across_sources", "cross_paper"):
        types = set(params.get("types") or []) or None
        nids = sorted(n for n, v in nodes.items() if v["type"] != "paper" and v["scope"] == "concept" and len(v["source_ids"]) >= 2
                      and (not types or v["type"] in types))
    elif qtype == "compare":
        A, B = N(params.get("a")), N(params.get("b"))
        if A and B:
            direct = [e for e in edges if {e["from"], e["to"]} == {A, B}]
            nids, eids = [A, B], [e["id"] for e in direct]
            if not direct:                                  # 没有直接边时带上一跳邻居（不含论文节点）
                for e in edges:
                    for x, y in ((e["from"], e["to"]), (e["to"], e["from"])):
                        if x in (A, B) and y not in nids and nodes[y]["type"] != "paper":
                            nids.append(y)
                            eids.append(e["id"])
                eids = sorted(set(eids))
    elif qtype == "evidence_of":
        if params.get("edge"):
            tok = params["edge"]
            if tok in edges_by_id:
                eids, nids = [tok], [edges_by_id[tok]["from"], edges_by_id[tok]["to"]]
            else:
                add_issue(issues, "error", "E_QUERY_EDGE_NOT_FOUND", "边 `%s` 不存在" % tok, qid)
        else:
            r = N(params.get("node"))
            nids = [r] if r else []
    elif qtype == "search":
        term = str(params.get("term") or "")
        nids = sorted(n for n, v in nodes.items() if norm_key(term) and (has_term(v["name"], term)
                                                              or any(has_term(x, term) for x in v["aliases"])
                                                              or has_term(v.get("description") or "", term)))
    else:
        add_issue(issues, "error", "E_QUERY_TYPE", "查询类型 `%s` 不支持；可用 %s" % (qtype, list(QUERY_TYPES)), qid)
        return {"id": qid, "question": q.get("question"), "type": qtype, "status": "cannot_determine",
                "reason": "不支持的查询类型", "nodes": [], "edges": [], "evidence": [], "cited": [], "unresolved": []}
    nids, eids = sorted(set(nids)), sorted(set(eids))
    evidence, trunc = collect_evidence(nids, eids, nodes, edges_by_id)
    unresolved = []
    for u in q.get("unresolved") or []:
        if isinstance(u, dict) and (u.get("description") or u.get("item")):
            unresolved.append({"description": u.get("description") or u.get("item"), "reason": u.get("reason") or "未说明"})
        elif isinstance(u, str) and u.strip():
            unresolved.append({"description": u, "reason": "未说明"})
    declared = (q.get("status") or "").strip()
    if declared not in ("answered", "no_result", "cannot_determine"):
        declared = "answered" if nids else "no_result"
    if declared == "answered" and not nids:
        add_issue(issues, "error", "E_QUERY_EMPTY", "查询声明为 answered，但在图谱上执行结果为空；如实改为 no_result 或 cannot_determine", qid)
        declared = "no_result"
    if declared == "no_result" and nids:
        if not (q.get("reason") or "").strip():
            declared = "answered"
        else:                                               # 写了理由但图谱上其实查到了：声明与执行不符
            add_issue(issues, "error", "E_QUERY_NOT_EMPTY",
                      "查询声明为 no_result，但在图谱上执行得到 %d 个节点；有结果就如实写 answered 并给出 answer，或修改查询条件" % len(nids), qid)
    if declared != "answered" and not (q.get("reason") or "").strip():
        add_issue(issues, "error", "E_QUERY_REASON", "no_result / cannot_determine 必须写 reason", qid)
    answer = (q.get("answer") or "").strip()
    cited = [str(c) for c in q.get("cited") or []]
    for c in cited:
        if c not in nids and c not in eids:
            add_issue(issues, "error", "E_CITED_OUTSIDE", "答案引用的 `%s` 不在该查询的结果子图里" % c, qid)
    if answer:
        ctx = " ".join(e["quote"] for e in evidence) + " " + " ".join(e["conditions"] for e in edges if e["id"] in eids) \
            + " " + " ".join(nodes[n]["name"] for n in nids)
        miss = numbers_missing(answer, ctx)
        if miss:
            add_issue(issues, "warning", "W_ANSWER_NUMBERS", "答案里的数值 %s 未在结果子图的证据/条件里出现，请核对" % miss[:6], qid)
    return {"id": qid, "question": q.get("question"), "type": qtype, "params": params, "status": declared,
            "reason": q.get("reason") if declared != "answered" else None, "answer": answer or None, "cited": cited,
            "nodes": [compact_node(nodes[n], lab) for n in nids],
            "edges": [compact_edge(edges_by_id[e], nodes, lab) for e in eids],
            "evidence": evidence, "evidence_truncated": trunc, "unresolved": unresolved}


# ------------------------------------------------------------------ 输出
def loc_ref(e, lab):
    s = lab.get(e["source_id"], e["source_id"])
    return "%s:%s" % (s, e["paragraph_id"]) if e.get("paragraph_id") else "%s:manifest" % s


def q_dot(s):
    return (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("{", "(").replace("}", ")")


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def write_graph_md(path, result, graph, lab):
    nodes = {n["id"]: n for n in graph["nodes"]}
    L = ["# 文献知识图谱：%s" % (result.get("case_id") or ""), "",
         "> 状态：**%s** — %s" % (result["status"], result["status_reason"]), "",
         "> 由 check_and_build.py 从 graph.json 自动生成；每条节点/边后的 [S?:段落ID] 可回到 corpus 原文逐字核对。段落 ID 是材料自带标识，不是 PDF 页码。", ""]
    L += ["## 来源", ""]
    for s in graph["sources"]:
        L.append("- **%s** `%s`：%s（DOI %s；作者 %s；许可证 %s；%s 段）" % (
            s.get("label"), s["source_id"], s.get("title"), s.get("doi") or "—", "; ".join(s.get("authors") or [])[:120] or "—",
            s.get("license") or "—", (s.get("stats") or {}).get("paragraphs")))
    st = graph["statistics"]
    L += ["", "## 概览", "",
          "- 节点 %d（按类型：%s）" % (len(graph["nodes"]), "、".join("%s %d" % kv for kv in sorted(st["nodes_by_type"].items()))),
          "- 边 %d（按关系：%s）" % (len(graph["edges"]), "、".join("%s %d" % kv for kv in sorted(st["edges_by_relation"].items()))),
          "- 跨篇共享概念 %d；合并 %d；声明不合并 %d" % (st["cross_source_nodes"], len(graph["merges"]), len(graph["not_merged"])),
          "- 证据 %d 条，其中逐字命中 %d 条" % (st["evidence_total"], st["evidence_verified"]), ""]
    L += ["## 节点（按论文分组；名称 → [S?:段落ID]「原文短引」）", ""]
    for s in graph["sources"]:
        sid = s["source_id"]
        L += ["### %s %s" % (s.get("label"), (s.get("title") or "")[:80]), ""]
        for n in graph["nodes"]:
            if sid not in n["source_ids"]:
                continue
            evs = [e for e in n["evidence"] if e["source_id"] == sid]
            tag = "%s/%s **%s**" % (n["type"], n["scope"], n["name"])
            if n["aliases"]:
                tag += "（又称 %s）" % "、".join(n["aliases"][:4])
            if n.get("merged_from"):
                tag += " ← 已合并 %s" % "、".join(n["merged_from"])
            L.append("- %s `%s`" % (tag, n["id"]))
            for e in evs[:2]:
                L.append("  - [%s]「%s」" % (loc_ref(e, lab), short(e["quote"], 110)))
            if n.get("description"):
                L.append("  - 说明：%s" % n["description"])
        L.append("")
    L += ["## 关系（from →relation→ to；条件；证据）", ""]
    for rel in sorted(st["edges_by_relation"]):
        L += ["### %s" % rel, ""]
        for e in graph["edges"]:
            if e["relation"] != rel or e.get("auto"):
                continue
            cond = ("；条件：" + e["conditions"]) if e["conditions"] else ""
            flags = [f for f, ok in ((e["modality"], e["modality"] != "asserted"), ("转述", e["attribution"] == "cited"),
                                     (e["strength"], e["strength"] != "direct")) if ok]
            L.append("- `%s` **%s** →%s→ **%s** `%s`%s%s" % (
                e["id"], nodes[e["from"]]["name"], rel, nodes[e["to"]]["name"], e["to"], cond, ("（%s）" % "，".join(flags)) if flags else ""))
            for ev in e["evidence"][:2]:
                L.append("  - [%s]「%s」" % (loc_ref(ev, lab), short(ev["quote"], 110)))
        if st["edges_by_relation"][rel] == sum(1 for e in graph["edges"] if e["relation"] == rel and e.get("auto")):
            L.append("- （全部由脚本按清单元数据自动生成：论文—作者、实例—论文）")
        L.append("")
    L += ["## 对齐处置", ""]
    if graph["merges"]:
        for m in graph["merges"]:
            L.append("- **合并** `%s` 并入 `%s`（%s；依据：%s；来源 %s）" % (
                m["absorbed"], m["kept"], m.get("basis_type") or "—", m.get("reason"), m.get("sources_joined")))
    else:
        L.append("- 本次没有执行合并")
    for m in graph["not_merged"]:
        L.append("- **不合并** %s ↔ %s：%s" % (json.dumps(m.get("a"), ensure_ascii=False), json.dumps(m.get("b"), ensure_ascii=False), m.get("reason")))
    L.append("")
    if result["queries"]:
        L += ["## 查询（在图谱上实际执行）", ""]
        for q in result["queries"]:
            L += ["### %s %s" % (q["id"], q["question"] or ""), "",
                  "- 类型 `%s`，状态 **%s**%s；命中节点 %d、边 %d" % (
                      q["type"], q["status"], ("（%s）" % q["reason"]) if q.get("reason") else "", len(q["nodes"]), len(q["edges"]))]
            if q.get("answer"):
                L.append("- 答案：%s" % q["answer"])
            for e in q["edges"]:
                L.append("- 边 `%s` %s →%s→ %s%s" % (e["id"], e["from_name"], e["relation"], e["to_name"],
                                                   ("（" + e["conditions"] + "）") if e["conditions"] else ""))
            for n in q["nodes"]:
                L.append("- 节点 `%s` %s（%s/%s，来源 %s）" % (n["id"], n["name"], n["type"], n["scope"], "、".join(n["sources"])))
            for ev in q["evidence"][:12]:
                L.append("- 证据 [%s:%s]「%s」" % (ev["source_id"], ev["paragraph_id"], short(ev["quote"], 100)))
            if q.get("evidence_truncated"):
                L.append("- ……证据已截断，完整列表见 queries.json")
            for u in q.get("unresolved") or []:
                L.append("- 无法由图谱确定：%s（%s）" % (u["description"], u["reason"]))
            L.append("")
    for key, title in (("not_reported", "原文未报告 / 图谱未覆盖"), ("conflicts", "材料内冲突"), ("uncertainties", "不确定性")):
        if result.get(key) and isinstance(result[key], (list, dict)):
            vals = result[key]["uncertainties"] if key == "uncertainties" else result[key]
            if isinstance(vals, dict):
                vals = [("%s：%s" % (k, v)) for k, v in vals.items()]
            if vals:
                L += ["## %s" % title, ""]
                for x in vals:
                    L.append("- %s" % (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)))
                L.append("")
    L += ["## 校验", "", "- error %d，warning %d；机器核验项：%s" % (
        result["validation"]["errors"], result["validation"]["warnings"], "、".join(result["validation"]["machine_checked"])), ""]
    shown = [e for e in graph["edges"] if not e.get("auto")][:60]
    if shown:
        L += ["## 关系图（Mermaid；虚线 = 证据里两端未同句出现；完整图见 graph.svg / graph_preview.png / graph.dot）", "", "```mermaid", "graph LR"]
        used = []
        for e in shown:
            for nid in (e["from"], e["to"]):
                if nid not in used:
                    used.append(nid)
                    n = nodes[nid]
                    L.append('  %s["%s<br/><i>%s/%s</i>"]' % (mmd_id(nid), q_mmd(n["name"]), n["type"], n["scope"][:4]))
        for e in shown:
            L.append('  %s %s|%s| %s' % (mmd_id(e["from"]), "-.->" if e["strength"] == "indirect" else "-->",
                                        e["relation"], mmd_id(e["to"])))
        L += ["```", ""]
    write_text(path, "\n".join(L))


def mmd_id(nid):
    return "n_" + re.sub(r"\W", "_", nid)


def q_mmd(s):
    return (s or "").replace('"', "'").replace("[", "(").replace("]", ")").replace("<", "(").replace(">", ")")[:60]


# ------------------------------------------------------------------ 主流程
def check_coverage(req, nodes, edges, queries, not_reported, issues):
    """对照 task_requirements（题面点名的实体类型、关系类型、查询数量/跨篇查询）统计覆盖情况。
    缺口若已在 not_reported 里说明（论文里确实没有），记为 not_in_material；否则给出 W_COVERAGE 警告。"""
    if not isinstance(req, dict) or not req:
        return None
    have_t = {n["type"] for n in nodes.values()}                # 含脚本按语料清单生成的论文、作者节点
    have_r = {e["relation"] for e in edges if not e.get("auto")}
    explained = " ".join(json.dumps(x, ensure_ascii=False) for x in not_reported or [])
    cov = {"required_node_types": [], "required_relations": [], "min_queries": req.get("min_queries"),
           "cross_source_query_required": bool(req.get("cross_source_query"))}

    def _one(kind, name):
        if name in explained:
            return {"item": name, "status": "not_in_material"}
        add_issue(issues, "warning", "W_COVERAGE", "题面要求的%s「%s」在图谱里没有覆盖：论文里确有就补节点/边，确无就写进 not_reported 并说明" % (kind, name), "coverage")
        return {"item": name, "status": "missing"}
    for t in req.get("node_types") or []:
        cov["required_node_types"].append({"item": t, "status": "covered"} if t in have_t else _one("实体类型", t))
    for r in req.get("relations") or []:
        cov["required_relations"].append({"item": r, "status": "covered"} if r in have_r else _one("关系类型", r))
    if req.get("min_queries"):
        ok = len(queries) >= int(req["min_queries"])
        cov["min_queries_status"] = "covered" if ok else "missing"
        if not ok:
            add_issue(issues, "warning", "W_COVERAGE", "题面要求至少 %s 个查询，实际 %d 个" % (req["min_queries"], len(queries)), "coverage")
    if req.get("cross_source_query"):
        ok = any(q.get("type") in ("shared_across_sources", "compare") for q in queries)
        cov["cross_source_query_status"] = "covered" if ok else "missing"
        if not ok:
            add_issue(issues, "warning", "W_COVERAGE", "题面要求跨篇查询：至少写一个 shared_across_sources 或 compare 类型的查询", "coverage")
    return cov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=DEFAULTS["work"], help="默认 /app/work")
    ap.add_argument("--out", default=DEFAULTS["out"], help="默认 /app/output")
    ap.add_argument("--case", default=DEFAULTS["case"], help="默认 /input/case.json")
    ap.add_argument("--drafts", nargs="*", default=None, help="草稿文件；默认 work/graph_part*.json")
    ap.add_argument("--queries", default=None, help="默认 work/queries.json")
    ap.add_argument("--base-graph", default=None, help="既有图谱 graph.json：增量更新时保留其节点与编号")
    ap.add_argument("--no-md", action="store_true")
    a = ap.parse_args()

    corpus = Corpus(read_jsonl(os.path.join(a.work, "paragraphs.jsonl")))
    ip = os.path.join(a.work, "corpus_index.json")
    if not corpus.rows or not os.path.exists(ip):
        sys.stderr.write("缺少段落索引：请先运行 build_index.py\n")
        return 3
    index = read_json(ip)
    sources_meta = index["sources"]
    lab = {s["source_id"]: (s.get("label") or s["source_id"]) for s in sources_meta}
    resolve_source = make_resolver(sources_meta)
    issues = []
    if not (a.case and os.path.exists(a.case)):                # 没给 --case：沿用建索引时记录的 case.json 路径
        for cand in (os.path.join(a.work, "corpus_index.json"), os.path.join(a.out, "corpus_index.json")):
            cf = (read_json(cand) or {}).get("case_file") if os.path.exists(cand) else None
            if cf and os.path.exists(cf):
                a.case = cf
                break
    case = read_json(a.case) if a.case and os.path.exists(a.case) else {}
    case_id = case_identifier(case)

    paths = [p for p in (a.drafts or sorted(glob.glob(os.path.join(a.work, "graph_part*.json")))) if os.path.exists(p)]
    drafts = load_drafts(paths, issues)
    relations = dict(RELATIONS)
    for k, v in (drafts["relation_extensions"] or {}).items():
        if isinstance(v, dict) and v.get("from") and v.get("to"):
            relations[k] = (set(v["from"]), set(v["to"]), v.get("description") or "草稿扩展的关系类型")

    # 增量：载入既有图谱（节点与编号原样保留；旧论文若也在当前索引里则重新逐字核验）
    base_nodes, base_edges, base_info = {}, [], None
    if a.base_graph and os.path.exists(a.base_graph):
        bg = read_json(a.base_graph)
        base_info = {"path": a.base_graph, "sha256": sha256_file(a.base_graph), "generated_at": bg.get("generated_at")}
        for n in bg.get("nodes", []):
            n = dict(n)
            n["keys"] = {norm_key(n["name"])} | {norm_key(x) for x in n.get("aliases", [])} | set(n.get("keys") or [])
            n["keys"].discard("")
            for e in n.get("evidence", []):
                if e.get("paragraph_id") and e["source_id"] in corpus.by_source:
                    hit, _ = corpus.find_quote(e["quote"], e["source_id"], e["paragraph_id"])
                    e["verified"] = "verbatim" if hit else "not_found_in_current_index"
            n["from_base"] = True
            base_nodes[n["id"]] = n
        for e in bg.get("edges", []):
            e = dict(e)
            e["_from_base"] = True
            base_edges.append(e)
    nodes = dict(base_nodes)
    skipped_drafts = []
    if base_nodes:                                           # 已经并入既有图谱的旧草稿：节点 id 全在旧图谱里 → 整份跳过，不重复报错
        by_file = {}
        for r in drafts["nodes"]:
            if isinstance(r, dict):
                by_file.setdefault(r.get("_draft"), []).append(r)
        skip = {f for f, rs in by_file.items() if f and rs and all(r.get("id") in base_nodes for r in rs)}
        if skip:
            skipped_drafts = sorted(skip)
            drafts["nodes"] = [r for r in drafts["nodes"] if r.get("_draft") not in skip]
            drafts["edges"] = [r for r in drafts["edges"] if r.get("_draft") not in skip]
    for k, v in auto_nodes(sources_meta).items():
        nodes.setdefault(k, v)
    for r in drafts["nodes"]:
        if isinstance(r, dict) and r.get("id") in base_nodes:
            add_issue(issues, "error", "E_ID_COLLISION_BASE",
                      "新草稿的节点 id `%s` 与既有图谱冲突；既有编号不可改写，请换 id（要并入既有节点请用 merge_into）" % r["id"], r["id"])

    nodes = build_nodes(drafts["nodes"], nodes, corpus, resolve_source, issues)
    merges_done = apply_merges(nodes, base_edges + drafts["edges"], drafts["merges"], issues)
    edges = build_edges(base_edges + drafts["edges"], nodes, corpus, resolve_source, relations, issues)
    for n in nodes.values():                                # 自动边：论文—作者、本文实例—论文
        if not n["source_ids"]:
            continue
        p = paper_id(sources_meta, n["source_ids"][0])
        if not p or p not in nodes:
            continue
        if n["type"] == "researcher" and n.get("auto"):
            edges.append({"id": "auto_author_%s" % n["id"], "from": p, "to": n["id"], "relation": "authored_by",
                          "conditions": "", "attribution": "author", "modality": "asserted", "strength": "manifest",
                          "evidence": n["evidence"], "source_ids": list(n["source_ids"]), "auto": True})
        elif n["type"] != "paper" and n["scope"] == "instance" and n["type"] != "researcher" and not n.get("from_base"):
            evs = [e for e in n["evidence"] if e.get("paragraph_id")]
            edges.append({"id": "auto_reported_%s" % n["id"], "from": n["id"], "to": p, "relation": "reported_in",
                          "conditions": "", "attribution": n.get("attribution") or "unspecified", "modality": "asserted",
                          "strength": "manifest", "evidence": evs[:2] or n["evidence"], "source_ids": [n["source_ids"][0]], "auto": True})
    edges_by_id = {e["id"]: e for e in edges}
    collisions, nm_records, similar = check_collisions(nodes, edges, drafts["not_merged"], corpus, resolve_source, issues)

    qpath = a.queries or os.path.join(a.work, "queries.json")
    queries = []
    if os.path.exists(qpath):
        qraw = read_json(qpath)
        qlist = qraw.get("queries") if isinstance(qraw, dict) else qraw
        adj = adjacency(nodes, edges)
        for q in qlist or []:
            if isinstance(q, dict):
                queries.append(run_query(q, nodes, edges, edges_by_id, adj, lab, issues))
    n_nodes = len([n for n in nodes.values() if not n.get("auto")])
    if paths and n_nodes == 0:
        add_issue(issues, "error", "E_NO_NODES", "草稿里没有任何通过校验的实体节点")
    if len(queries) < 3 and n_nodes:
        add_issue(issues, "warning", "W_FEW_QUERIES", "只有 %d 个查询；题目要求至少 3 个实际执行的查询" % len(queries))
    coverage = check_coverage(drafts.get("task_requirements"), nodes, edges, queries, drafts["not_reported"], issues)

    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    asked, reason = drafts.get("status"), (drafts.get("status_reason") or "").strip()
    if n_nodes == 0 and not base_nodes:
        status = "cannot_determine" if paths else "partial"
        reason = ("没有图谱草稿（graph_part*.json）或草稿未通过校验：实体与关系尚未抽取" if paths else
                  "段落索引已建好，但还没有图谱草稿（work/graph_part*.json）；实体、关系、对齐与查询尚未抽取（进行中）")
    elif asked in ("cannot_determine", "refused") and reason:
        status = asked
    else:
        status = "success" if not errors else "partial"
        if not reason:
            reason = ("全部节点/边的证据逐字命中，关系两端类型与来源合规，同名冲突均已处置" if status == "success"
                      else "存在 %d 个未通过校验的 error（见 validation_report.json），结果只覆盖已通过校验的部分" % len(errors))
        elif asked == "success" and errors:
            reason = reason + "；另有 %d 个未通过校验的 error" % len(errors)

    os.makedirs(a.out, exist_ok=True)
    stats = {"nodes_total": len(nodes), "nodes_model_authored": n_nodes, "nodes_by_type": {}, "nodes_by_scope": {},
             "edges_by_relation": {}, "edges_by_strength": {}, "per_source": {},
             "cross_source_nodes": sum(1 for n in nodes.values() if len(n["source_ids"]) >= 2),
             "evidence_total": 0, "evidence_verified": 0, "evidence_inherited": 0}
    for n in nodes.values():
        stats["nodes_by_type"][n["type"]] = stats["nodes_by_type"].get(n["type"], 0) + 1
        stats["nodes_by_scope"][n["scope"]] = stats["nodes_by_scope"].get(n["scope"], 0) + 1
        for e in n["evidence"]:
            stats["evidence_total"] += 1
            stats["evidence_verified"] += 1 if e.get("verified") == "verbatim" else 0
            stats["evidence_inherited"] += 1 if e.get("verified") == "inherited_from_base" else 0
    for e in edges:
        stats["edges_by_relation"][e["relation"]] = stats["edges_by_relation"].get(e["relation"], 0) + 1
        stats["edges_by_strength"][e["strength"]] = stats["edges_by_strength"].get(e["strength"], 0) + 1
        for ev in e["evidence"]:
            stats["evidence_total"] += 1
            stats["evidence_verified"] += 1 if ev.get("verified") == "verbatim" else 0
            stats["evidence_inherited"] += 1 if ev.get("verified") == "inherited_from_base" else 0
    for s in sources_meta:
        stats["per_source"][s["source_id"]] = {
            "nodes": sum(1 for n in nodes.values() if s["source_id"] in n["source_ids"]),
            "instance_nodes": sum(1 for n in nodes.values() if n["scope"] == "instance" and n["source_ids"] == [s["source_id"]]),
            "edges_asserted": sum(1 for e in edges if s["source_id"] in e["source_ids"])}
    for n in nodes.values():
        n["keys"] = sorted(n["keys"])
    update_report = None
    if base_nodes:
        preserved = [nid for nid in base_nodes if nid in nodes]
        conflicts = []
        for e in edges:
            if e.get("from_base"):
                continue
            for b in base_edges:
                if b["relation"] == "outperforms" and e["relation"] == "outperforms" \
                        and {b["from"], b["to"]} == {e["from"], e["to"]} and b["from"] != e["from"]:
                    conflicts.append({"edge": e["id"], "base_edge": b["id"], "kind": "reversed_outperforms", "between": [e["from"], e["to"]]})
            if e["relation"] == "contradicts" and (e["from"] in base_nodes or e["to"] in base_nodes):
                conflicts.append({"edge": e["id"], "kind": "contradicts", "between": [e["from"], e["to"]]})
        update_report = {"mode": "incremental_update", "base_graph": base_info,
                         "id_stability": len(preserved) == len(base_nodes), "base_nodes": len(base_nodes),
                         "base_nodes_preserved": len(preserved), "lost_node_ids": sorted(set(base_nodes) - set(preserved)),
                         "added_nodes": [n["id"] for n in nodes.values() if not n.get("from_base") and not n.get("auto")],
                         "added_edges": [e["id"] for e in edges if not e.get("from_base") and not e.get("auto")],
                         "merged_into_existing": [m for m in merges_done if m["kept"] in base_nodes or m["absorbed"] in base_nodes],
                         "conflicts_with_base": conflicts, "new_not_merged": nm_records,
                         "drafts_already_in_base_skipped": skipped_drafts,
                         "handling": "既有节点与编号原样保留；新论文的实体默认是新增节点；与既有概念同一对象时经 merge_into 并入并记录依据；"
                                     "与既有结果方向相反或矛盾的关系不合并数值，记为冲突并各留证据"}
    graph = {"schema": SCHEMA, "kind": "literature_knowledge_graph", "case_id": case_id, "generated_at": now_iso(),
             "sources": sources_meta, "statistics": stats,
             "relation_types": {k: {"from": sorted(v[0]), "to": sorted(v[1]), "description": v[2]} for k, v in relations.items()},
             "entity_types": {t: {"default_scope": DEFAULT_SCOPE[t]} for t in TYPES}, "nodes": list(nodes.values()),
             "edges": edges, "merges": merges_done, "not_merged": nm_records,
             "collisions": collisions, "similar_names": similar}
    out_files = ["graph.json", "graph.md", "nodes.csv", "edges.csv", "alignment_report.json"] + (["queries.json"] if queries else []) \
        + (["update_report.json"] if update_report else [])
    write_json(os.path.join(a.out, "graph.json"), graph)
    write_json(os.path.join(a.out, "alignment_report.json"),
               {"merges": merges_done, "not_merged": nm_records, "collisions": collisions, "similar_names": similar,
                "shared_term_hints": ((read_json(os.path.join(a.work, "alignment_hints.json")) or {}).get("shared_terms") or [])[:200]})
    if queries:
        write_json(os.path.join(a.out, "queries.json"), {"case_id": case_id, "queries": queries})
    if update_report:
        write_json(os.path.join(a.out, "update_report.json"), update_report)
    write_csv(os.path.join(a.out, "nodes.csv"),
              ["id", "type", "scope", "name", "aliases", "source_ids", "paragraph_refs", "attribution", "merged_from", "description"],
              [[n["id"], n["type"], n["scope"], n["name"], " | ".join(n["aliases"]), " | ".join(n["source_ids"]),
                " | ".join(sorted({loc_ref(e, lab) for e in n["evidence"]})), n["attribution"], " | ".join(n.get("merged_from", [])),
                n["description"]] for n in nodes.values()])
    write_csv(os.path.join(a.out, "edges.csv"),
              ["id", "from_id", "from_name", "relation", "to_id", "to_name", "conditions", "modality", "attribution", "strength",
               "source_ids", "paragraph_refs", "quote"],
              [[e["id"], e["from"], nodes[e["from"]]["name"], e["relation"], e["to"], nodes[e["to"]]["name"], e["conditions"],
                e["modality"], e["attribution"], e["strength"], " | ".join(e["source_ids"]),
                " | ".join(sorted({loc_ref(ev, lab) for ev in e["evidence"]})), short(e["evidence"][0]["quote"], 200) if e["evidence"] else ""]
               for e in edges])

    changes = read_jsonl(os.path.join(a.work, "changes.jsonl"))
    # 可读的关系图：Graphviz DOT（全文）与 Mermaid（写进 graph.md，最多 60 条非自动边）
    L = ["digraph literature_kg {", '  graph [rankdir=LR, fontname="sans-serif"];', '  node [shape=box, style="rounded,filled", fontname="sans-serif", fontsize=10];']
    for n in nodes.values():
        color = {"paper": "#ffd9b3", "researcher": "#ffe8cc", "method": "#cce5ff", "task": "#d9f2d9", "dataset": "#fff2b2",
                 "result": "#f2d9f2", "conclusion": "#e2d4f0", "metric": "#d9f0f0", "material": "#e6e6e6"}.get(n["type"], "#eeeeee")
        L.append('  "%s" [label="%s\\n%s/%s %s", fillcolor="%s"];' % (
            n["id"], q_dot(n["name"]), n["type"], "C" if n["scope"] == "concept" else "I",
            "".join(lab.get(s, "?") for s in n["source_ids"]), color))
    for e in edges:
        style = ",style=dashed" if e["strength"] == "indirect" else ""
        L.append('  "%s" -> "%s" [label="%s%s"%s%s];' % (
            e["from"], e["to"], e["relation"], ("\\n" + q_dot(short(e["conditions"], 40))) if e["conditions"] else "",
            ",color=#999999" if e.get("auto") else "", style))
    L.append("}")
    write_text(os.path.join(a.out, "graph.dot"), "\n".join(L))
    out_files.append("graph.dot")
    if graph.get("nodes"):                                       # 真实渲染的预览：SVG（矢量、带完整名称）+ PNG（栅格缩略图）
        try:
            from kg_render import render
            preview = render(graph, os.path.join(a.out, "graph_preview.png"), os.path.join(a.out, "graph.svg"),
                             title="%s | literature knowledge graph | %s" % (case_id, status))
            out_files += [preview["png"], preview["svg"]]
            stats["preview"] = {k: preview[k] for k in ("png", "svg", "width", "height")}
        except Exception as e:                                   # 预览失败不影响结果文件
            stats["preview_error"] = str(e)[:200]
    evidence_summary = {"location_semantics": index.get("location_semantics"),
                        "evidence_total": stats["evidence_total"], "evidence_verified_verbatim": stats["evidence_verified"],
                        "evidence_inherited_from_base": stats["evidence_inherited"],
                        "evidence_metadata_only": stats["evidence_total"] - stats["evidence_verified"] - stats["evidence_inherited"]
                        - sum(1 for n in nodes.values() for e in n["evidence"] if e.get("verified") not in ("verbatim", "metadata", "inherited_from_base"))
                        - sum(1 for e in edges for ev in e["evidence"] if ev.get("verified") not in ("verbatim", "metadata", "inherited_from_base")),
                        "edges_direct": stats["edges_by_strength"].get("direct", 0),
                        "edges_indirect": stats["edges_by_strength"].get("indirect", 0),
                        "sources": [{"source_id": s["source_id"], "label": s.get("label"), "doi": s.get("doi"), "title": s.get("title"),
                                     "authors": s.get("authors"), "license": s.get("license"),
                                     "sha256": s.get("sha256") or s.get("hash"), "files": s.get("files"),
                                     "paragraphs": (s.get("stats") or {}).get("paragraphs")} for s in sources_meta]}
    validation = {"errors": len(errors), "warnings": len(warnings), "report_file": "validation_report.json",
                  "machine_checked": ["quote_verbatim_in_paragraph", "node_name_or_alias_in_evidence_per_source",
                                      "paragraph_and_source_exist", "relation_type_direction_endpoints",
                                      "edge_evidence_from_common_source", "instance_single_source", "merge_basis_and_scope",
                                      "same_name_collision_disposition", "queries_executed_on_graph", "cited_ids_in_subgraph"],
                  "human_or_model_checked": ["entity type appropriateness", "fidelity of descriptions and conditions",
                                             "merge basis truthfulness", "unresolved relations"]}
    boundaries = {"not_reported": drafts["not_reported"], "conflicts": drafts["conflicts"],
                  "uncertainties": drafts["uncertainties"], "index_anomalies": index.get("anomalies", [])}
    alignment = {"merges": merges_done, "not_merged": nm_records, "collisions": collisions, "similar_names": similar,
                 "rule": "只有 concept 可跨篇合并且必须写依据；instance（样本、模型实例、数据集实例、结果、结论、作者）各属其文，只用 instance_of 挂到概念；"
                         "同篇多格式不算跨篇证据；相同通用术语不代表同一物理样品、模型实例或实验条件"}
    write_json(os.path.join(a.out, "validation_report.json"), {"generated_at": now_iso(), "errors": errors, "warnings": warnings,
                                                                "collisions": collisions, "similar_names": similar})
    result = {"schema": SCHEMA, "case_id": case_id, "input_id": case_id, "status": status, "status_reason": reason,
              "stage": "graph", "graph_summary": {"statistics": stats, "files": out_files},
              "nodes": list(nodes.values()), "edges": edges, "queries": queries, "alignment": alignment,
              "evidence": evidence_summary, "uncertainties": boundaries, "validation": validation,
              "sources": [{"source_id": s["source_id"], "label": s.get("label"), "title": s.get("title"), "doi": s.get("doi")}
                          for s in sources_meta],
              "change_records": changes, "draft_files": [os.path.basename(p) for p in paths]}
    if coverage:
        result["coverage"] = coverage
    if update_report:
        result["update_report"] = update_report
    mapped, unmapped = map_contract(case)
    values = {"case_id": case_id, "status": status, "status_reason": reason, "nodes": result["nodes"], "edges": edges,
              "queries": queries, "alignment": alignment, "evidence": evidence_summary,
              "uncertainties": {"not_reported": drafts["not_reported"], "conflicts": drafts["conflicts"],
                                "uncertainties": drafts["uncertainties"]},
              "validation": validation, "changes": changes, "files": out_files,
              "graph": {"nodes": result["nodes"], "edges": edges, "statistics": stats}}   # queries / alignment 是独立的契约字段，不再塞进 graph 重复一遍
    contract_fields = {k: values[v] for k, v in mapped.items() if v in values}
    extra_p = os.path.join(a.work, "contract_extra.json")   # 契约要求特定形态时，由作者按字段名给出值，优先于自动映射
    if os.path.exists(extra_p):
        try:
            for k, v in read_json(extra_p).items():
                if isinstance(v, dict) and v.get("$file"):      # {"$file": "work/x.json"} 引用文件内容
                    fp = v["$file"] if os.path.isabs(v["$file"]) else os.path.join(a.work, v["$file"])
                    v = read_json(fp) if os.path.exists(fp) else v
                contract_fields[k] = v
                if k in unmapped:
                    unmapped.remove(k)
        except Exception as e:
            add_issue(issues, "warning", "W_CONTRACT_EXTRA", "contract_extra.json 读取失败: %s" % e)
    for name in contract_field_names(case):                   # 未映射也未提供的契约字段显式留空，便于发现
        contract_fields.setdefault(name, None)
    # 契约字段按原名在顶层各出现一次，不再另存一份 contract_fields 副本（否则节点、边、查询各重复三遍，
    # 小案例的 result.json 就超过 600KB）。nodes / edges 若已由某个契约字段（如 graph）整体带入，顶层不再重复。
    for name, val in contract_fields.items():
        if name not in result or result[name] is None:
            result[name] = val
    carries_graph = any(isinstance(v, dict) and "nodes" in v and "edges" in v for v in contract_fields.values())

    def _out(v):                                   # 只用于写 result.json：查询里的结果子图改为 id 列表，完整对象仍在 queries.json / graph.md
        if v is queries:
            return [dict(q, nodes=[n.get("id") for n in q.get("nodes") or []], edges=[e.get("id") for e in q.get("edges") or []]) for q in v]
        if isinstance(v, dict):
            return {k: _out(x) for k, x in v.items()}
        return v
    out_result = {k: _out(v) for k, v in result.items() if not (carries_graph and k in ("nodes", "edges"))}
    out_result.update({"contract_field_names": sorted(contract_fields), "unmapped_contract_fields": unmapped,
                       "result_notes": "契约字段按原名放在顶层；queries[].nodes / edges 为结果子图的 id 列表，"
                                       "完整子图对象与证据见 queries.json，全部节点与边见 graph 字段及 graph.json"})
    write_json(os.path.join(a.out, "result.json"), out_result)
    if not a.no_md:
        write_graph_md(os.path.join(a.out, "graph.md"), result, graph, lab)
    log_step(a.work, "check_and_build", "graph built", nodes=len(nodes), edges=len(edges), errors=len(errors),
             warnings=len(warnings), queries=len(queries), incremental=bool(base_nodes))

    out = {"status": status, "status_reason": reason, "nodes": len(nodes), "edges": len(edges),
           "nodes_by_type": stats["nodes_by_type"], "edges_by_relation": stats["edges_by_relation"],
           "cross_source_nodes": stats["cross_source_nodes"], "merges": len(merges_done), "not_merged": len(nm_records),
           "evidence_verified": "%d/%d" % (stats["evidence_verified"], stats["evidence_total"]),
           "queries": [{"id": q["id"], "type": q["type"], "status": q["status"], "nodes": len(q["nodes"]), "edges": len(q["edges"])}
                       for q in queries],
           "errors": len(errors), "warnings": len(warnings), "contract_fields_unmapped": unmapped,
           "coverage": ({k: ["%s:%s" % (x["item"], x["status"]) for x in v] for k, v in coverage.items() if isinstance(v, list)}
                        if coverage else None),
           "unresolved_collisions": sum(1 for c in collisions if c["disposition"].startswith("unresolved")),
           "issues": [dict(level=i["level"], code=i["code"], ref=i["ref"], message=short(i["message"], 150)) for i in errors + warnings][:40],
           "outputs": sorted(out_files)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())
