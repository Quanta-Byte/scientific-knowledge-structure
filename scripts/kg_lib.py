#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""共享工具（仅依赖 Python 标准库）：文本归一化、段落索引读写、引文核验、契约字段名提取。

被 build_index.py / grep_corpus.py / check_and_build.py 共用。不单独运行。
"""
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

TEX_BOILER_RE = re.compile(
    r"\s*\\(?:documentclass(?:\[[^\]]*\])?\{[^}]*\}|usepackage(?:\[[^\]]*\])?\{[^}]*\}|setlength\{[^}]*\}\{[^}]*\}"
    r"|begin\{document\}|end\{document\}|pagestyle\{[^}]*\}|thispagestyle\{[^}]*\})")
WS_RE = re.compile(r"[\s\u200b\u2060\ufeff\-‐‑‒–—―\u00ad]+")
KEY_STRIP_RE = re.compile(r"[^\w]+", re.U)
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
UNIT = {"万": 1e4, "千": 1e3, "亿": 1e8, "百": 1e2, "million": 1e6, "millions": 1e6, "billion": 1e9,
        "billions": 1e9, "thousand": 1e3, "thousands": 1e3, "hundred": 1e2, "m": 1e6, "k": 1e3, "b": 1e9}
NUM_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
             "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
             "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
             "forty": 40, "fifty": 50, "hundred": 100}
STATUSES = ("success", "partial", "cannot_determine", "refused")


def _ensure_utf8_stdio():
    """容器里 locale 不是 UTF-8 时，打印中文原文会抛 UnicodeEncodeError；统一改成 UTF-8 输出、无法编码的字符用 ? 代替。"""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_ensure_utf8_stdio()

SCHEMA = "literature-knowledge-graph/v1"

# 运行环境的默认路径：评测容器里是 /input、/app/work、/app/output；本地没有这些目录时退回当前目录下的 work/ output/
DEFAULTS = {"input": "/input" if os.path.isdir("/input") else "input",
            "work": "/app/work" if os.path.isdir("/app") else "work",
            "out": "/app/output" if os.path.isdir("/app") else "output",
            "case": "/input/case.json" if os.path.isfile("/input/case.json") else None}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def read_json(path, default=None):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def write_text(path, s):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def norm_text(s):
    s = unicodedata.normalize("NFKC", s or "")
    return s.replace("\u00ad", "").replace("\u200b", "").replace("\u2060", "").replace("\ufeff", "")


def clean_tex(s):
    """去掉 JATS 公式段落里混入的 LaTeX 导言区样板（\\documentclass、\\usepackage、\\begin{document} 等），不动公式本身。"""
    s = norm_text(s or "")
    prev = None
    while prev != s:
        prev = s
        s = TEX_BOILER_RE.sub(" ", s)
    return " ".join(s.split())


def norm_match(s):
    """引文比对用的归一化：NFKC、小写、去掉全部空白与各类连字符（容忍换行、断词与全半角差异）。"""
    return WS_RE.sub("", norm_text(s).lower())


def norm_key(s):
    """实体名归一化：NFKC、小写、只保留字母数字与汉字（忽略大小写、空格、标点、连字符）。"""
    s = norm_text(s or "").lower()
    s = unicodedata.normalize("NFKD", s)
    return KEY_STRIP_RE.sub("", "".join(c for c in s if not unicodedata.combining(c)))


def has_term(haystack, needle):
    """needle（实体名/别名）是否作为连续片段出现在 haystack（引文）里；两侧用同一套归一化，
    这样名称里的小数点、百分号、括号、连字符差异不会造成漏判。"""
    needle = norm_key(needle)
    return bool(needle) and needle in norm_key(haystack)


def values_in(text):
    """抽出文本中的数值（支持单位换算、科学计数法与英文数词），用于按值而非字面比较。
    紧跟在英文字母后的数字不算数值（F1、p42、S2、v6 这类标识符）。"""
    t = norm_text(text).lower().replace(",", "")
    vals = set()
    pat = (r"(?<![a-z_])(\d+(?:\.\d+)?)(?:\s*(e|×\s*10\s*|10\s*[-−^]\s*|10\s*)([-−]?\d+))?\s*"
           r"(millions?|billions?|thousands?|hundred|万|千|亿|百|[mkb](?![a-z]))?")
    for m in re.finditer(pat, t):
        try:
            v = float(m.group(1))
        except (TypeError, ValueError):
            continue
        kind, exp, unit = m.group(2), m.group(3), m.group(4)
        if kind and exp:
            e = int(exp.replace("−", "-"))
            v = v if kind.strip() == "e" else v * (10 ** e)
        if unit:
            v *= UNIT.get(unit, 1)
        vals.add(round(v, 6))
    for w, n in NUM_WORDS.items():
        if re.search(r"\b%s\b" % w, t):
            vals.add(float(n))
    return vals


def numbers_missing(text, evidence_text, tol=0.02):
    """text 中的数值若在 evidence_text 中找不到等值者，返回缺失列表（已按单位/数词等价比较）。"""
    src = values_in(evidence_text)
    miss = []
    for x in sorted(values_in(text)):
        if not any(abs(x - s) <= tol * max(abs(s), 1e-9) for s in src):
            miss.append(x)
    return miss


class Corpus(object):
    """段落索引：paragraphs.jsonl 的内存视图。每条含 source_id, paragraph_id, text。"""

    def __init__(self, rows):
        self.rows = rows
        self.by_key = {}
        self.by_source = {}
        self.norm = {}
        for r in rows:
            k = (r.get("source_id"), r.get("paragraph_id"))
            prev = self.by_key.get(k)
            if prev is not None and len(prev.get("text") or "") >= len(r.get("text") or ""):
                continue                      # 同一段落的多种来源格式：保留文本更长的那份
            self.by_key[k] = r
        for k, r in self.by_key.items():
            self.by_source.setdefault(k[0], []).append(r)
            self.norm[k] = norm_match(r.get("text"))
        for s in self.by_source:
            self.by_source[s].sort(key=lambda x: x.get("order", 0))

    @property
    def sources(self):
        return sorted(self.by_source.keys())

    def has(self, source_id, paragraph_id):
        return (source_id, paragraph_id) in self.by_key

    def find_quote(self, quote, source_id=None, paragraph_id=None):
        """返回 (hit_key or None, hint_keys)。只在指定段落的归一化文本里找；找不到时在全源里找开头片段作提示。"""
        q = norm_match(quote)
        if not q:
            return None, []
        if source_id is not None and paragraph_id is not None:
            if (source_id, paragraph_id) in self.by_key and q in self.norm[(source_id, paragraph_id)]:
                return (source_id, paragraph_id), []
        srcs = [source_id] if source_id in self.by_source else self.sources
        hint = []
        pre = q[:16]
        for s in srcs:
            for r in self.by_source[s]:
                k = (s, r.get("paragraph_id"))
                if q in self.norm[k]:
                    return k, []
                if pre and pre in self.norm[k]:
                    hint.append(k)
        # 其他源里也找一遍：提示“引文其实在另一篇”
        if source_id in self.by_source:
            for s in self.sources:
                if s == source_id:
                    continue
                for r in self.by_source[s]:
                    k = (s, r.get("paragraph_id"))
                    if q in self.norm[k]:
                        return None, [k]
        return None, hint[:3]


# ---------------------------------------------------------------- 契约字段
# 契约字段名 → 结果中的哪一类内容（把字段名按非字母数字切成词段，任一词段以下列前缀开头即命中；按顺序取第一个）
CONTRACT_MAP = [
    ("case_id", ("case", "instance", "input")),
    ("status", ("status", "state", "outcome")),
    ("nodes", ("entit", "node", "vertex")),
    ("edges", ("relation", "edge", "triple", "link", "arc")),
    ("alignment", ("align", "merge", "resolution", "disambigu", "alias", "normaliz", "dedup")),
    ("queries", ("quer", "answer", "question", "qa")),
    ("evidence", ("evidence", "source", "citation", "anchor", "referenc", "provenance", "location", "paragraph", "quote")),
    ("uncertainties", ("uncertain", "unknown", "confidence", "conflict", "unresolved", "limit", "boundary", "missing",
                       "caveat", "gap", "unreported")),
    ("validation", ("valid", "check", "verif")),
    ("changes", ("change", "log", "history", "update", "changelog")),
    ("files", ("file", "artifact", "deliverable")),
    ("graph", ("graph", "kg", "knowledge", "network", "result", "output", "summary", "deliver", "content")),
]
CONTAINER_KEYS = ("fields", "required", "optional", "properties", "keys", "schema", "output", "output_fields",
                  "contract", "response", "result", "expected", "must_include", "include", "items", "any", "all")
IGNORE_KEYS = ("type", "description", "title", "$schema", "default", "examples", "additionalproperties",
               "minitems", "maxitems", "minimum", "maximum", "enum", "nullable", "required_true")


def contract_names(obj, depth=0):
    """从输出契约的各种写法里取出字段名。
    支持: ["a","b"] / {"fields":[...]} / {"required":[...],"optional":[...]} /
          {"properties":{"case_id":{"type":"string"}}} / {"status":"success|partial","graph":{...}}（键名即字段名）"""
    names = []
    if depth > 4:
        return names
    if isinstance(obj, str):
        if obj and len(obj) <= 80 and "\n" not in obj:
            names.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            names.extend(contract_names(x, depth + 1))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            low = str(k).lower()
            if low in IGNORE_KEYS:
                continue
            if low in CONTAINER_KEYS or re.search(r"field|column|key|format|spec", low):
                names.extend(contract_names(v, depth + 1))
            else:
                names.append(str(k))
                if isinstance(v, dict) and any(kk in v for kk in ("fields", "required", "properties", "keys")):
                    names.extend(contract_names(v, depth + 1))
    return names


def contract_field_names(case):
    """从 case.json 里找出输出契约的全部字段名（去重、保持顺序）。"""
    fields = []
    if isinstance(case, dict):
        for k, v in case.items():
            if re.search(r"contract|schema|output|deliver|expected_artifacts|response_format", k, re.I) \
                    and not re.search(r"^input_contract$", k, re.I) and isinstance(v, (list, dict)):
                fields.extend(contract_names(v))
    return list(dict.fromkeys(fields))


def map_contract(case):
    """返回 (契约字段名 → 结果类别, 无法自动映射的字段名列表)。"""
    mapped, unmapped = {}, []
    for name in contract_field_names(case):
        toks = [x for x in re.split(r"[^a-z0-9]+", str(name).lower()) if x]
        low = str(name).lower()
        best = None
        if re.search(r"not_?report|unreport", low):                 # not_reported / not_reported_items 一律归入 uncertainties
            best = "uncertainties"
        else:
            for target, prefixes in CONTRACT_MAP:
                if any(t.startswith(px) for t in toks for px in prefixes):
                    best = target
                    break
        if best:
            mapped[name] = best
        else:
            unmapped.append(name)
    return mapped, unmapped


def case_identifier(case):
    for cand in (case, case.get("meta") if isinstance(case.get("meta"), dict) else {},
                 case.get("input") if isinstance(case.get("input"), dict) else {}):
        if isinstance(cand, dict):
            for k in ("case_id", "id", "input_id", "instance_id"):
                v = cand.get(k)
                if isinstance(v, (str, int)) and str(v).strip():
                    return str(v)
    return None
