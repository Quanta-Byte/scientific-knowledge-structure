#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把案例输入（两篇或多篇论文的 JSON / JATS XML / PDF / 文本材料 + 语料清单）整理成统一的段落索引。

用法:
  python3 build_index.py --input /input --work /app/work [--out /app/output] [--case /input/case.json]
                         [--source-map work/source_map.json] [--max-hints 40]

做什么（全部由脚本确定性完成，不需要模型逐篇摘录）:
  1. 找出输入目录里的材料文件：语料清单（corpus-manifest.json）、各论文正文（JSON / XML / PDF / TXT / MD）。
     case.json、task.md、契约/说明类文件一律不当论文正文。
  2. 从 JSON 的任意嵌套结构里认出“带段落 ID 的文本段”（兼容 material.json 汇总索引 + 各论文单独文件），
     XML 取带 id 的 <p>，PDF 逐页抽取（有 pypdf 或 PyMuPDF 时），文本按空行切段。
  3. 判定每一段属于哪篇论文：段级标记 > 上层节点标记 > 清单里的文件对应关系 > 文件名（primary/secondary）
     > 路径位置推断。清单里每篇的 DOI / 题名 / 作者只用于它自己；case.json 根上的 DOI/题名/作者不会被套到第二篇。
  4. 同一篇的同一段落若以多种格式出现只保留一份（同篇多格式不算跨篇证据）；两篇内容高度重合时给出告警。
  5. 写出: work/paragraphs.jsonl、work/corpus_<S?>.md（每段一行，带 [S?|段落ID] 标头，供阅读与逐字复制引文）、
     work/corpus_index.json、work/alignment_hints.json（跨篇同名候选、缩写定义、同名冲突候选），
     并在输出目录先落一份 partial 状态的 result.json（之后只完善、不回退）。

位置语义: 段落 ID 是材料自带的 JATS 段落 ID；自建的编号一律标 synthetic_id。PDF 抽取才有真实页码，
JSON/XML 材料不会生成“页码”。退出码: 0 成功 | 3 没有找到任何论文正文。
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kg_lib import (DEFAULTS, SCHEMA, case_identifier, clean_tex, contract_field_names, norm_key, norm_match, now_iso, read_json,
                    sha256_text, write_json, write_text)

ID_KEYS = ("paragraph_id", "paragraphid", "para_id", "paraid", "pid", "jid", "xml_id", "p_id", "anchor_id",
           "segment_id", "block_id", "id", "_id")
TEXT_KEYS = ("text", "content", "paragraph", "body", "value", "raw", "plain_text", "text_content", "passage")
SRC_KEYS = ("source_id", "source", "paper_id", "paper", "document", "doc_id", "doc", "file", "filename",
            "material", "material_id", "article_id", "work_id", "corpus_id", "primary", "secondary")
META_KEYS = ("title", "doi", "license", "licence", "url", "hash", "sha256", "authors", "author", "name", "label",
             "id", "_id", "year", "journal", "venue", "version", "type", "kind", "role")
TITLE_KEYS = ("section", "section_title", "heading", "title", "label", "name", "caption")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "work", "output", "outputs", "app"}
# 只把“文件名主干以这些词开头”的文件当作非材料（题面、契约、说明）；论文文件名里偶然含 case/task 不受影响
NON_MATERIAL = re.compile(r"^(_?[0-9]*\s*)?(case|task|contract|interface|readme|guide|instruction|resources?|output|challenge|config|"
                           r"meta|whiteboard|white_board|environment|submission|prompt|rubric)([.\-_ ].*)?$|^.*\.pyc?$", re.I)
FILE_REF_EXT = (".json", ".xml", ".pdf", ".txt", ".md", ".nxml", ".html")
FILE_REF_RE = re.compile(r"^[\w\-./ \\]+$")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.I)
EXT_KIND = {".json": "json", ".xml": "xml", ".nxml": "xml", ".txt": "text", ".md": "text", ".pdf": "pdf",
            ".html": "html"}


def log_step(work, step, action, **kw):
    rec = {"step": step, "action": action, "at": now_iso()}
    rec.update(kw)
    try:
        os.makedirs(work, exist_ok=True)
        with open(os.path.join(work, "changes.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------ 文件发现
def discover(root):
    rows = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            ext = os.path.splitext(fn)[1].lower()
            if ext not in EXT_KIND:
                continue
            try:
                size = os.path.getsize(p)
            except OSError:
                size = -1
            rows.append({"path": p, "name": fn, "rel": os.path.relpath(p, root).replace(os.sep, "/"),
                         "ext": ext, "size": size, "kind": EXT_KIND[ext],
                         "non_material": bool(NON_MATERIAL.search(fn))})
    return rows


# ------------------------------------------------------------------ 清单（manifest）
def string_values(obj, depth=0, out=None):
    out = [] if out is None else out
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list) and depth < 3:
        for x in obj:
            string_values(x, depth + 1, out)
    elif isinstance(obj, dict) and depth < 3:
        for v in obj.values():
            string_values(v, depth + 1, out)
    return out


def looks_like_manifest(obj):
    entries = manifest_entries(obj)
    hits = 0
    for _, e in entries:
        if not isinstance(e, dict):
            continue
        keys = {str(k).lower() for k in e.keys()}
        if (keys & {"doi", "title", "paper_id", "source_id"}) and (keys & {"license", "licence", "sha256", "hash",
                                                                      "source_hash", "source_sha256", "files", "file"}):
            hits += 1
    return hits >= 1


def manifest_entries(obj):
    """返回 [(默认id, entry_dict)]：清单可以是列表、{'papers': [...]}、{'papers': {'id': {...}}} 等形态。"""
    out = []
    if isinstance(obj, list):
        for i, e in enumerate(obj):
            out.append(("S%d" % (i + 1), e))
    elif isinstance(obj, dict):
        list_key = None
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                list_key = k
                break
        if list_key:
            for i, e in enumerate(obj[list_key]):
                out.append(("S%d" % (i + 1), e))
        else:
            for k, v in obj.items():
                if isinstance(v, dict) and (len(v) >= 3):
                    out.append((str(k), v))
                elif isinstance(v, list) and v and isinstance(v[0], dict):
                    for i, e in enumerate(v):
                        out.append(("%s%d" % (k, i + 1), e))
    return out


class Sources(object):
    """论文来源登记表：source_id（规范 ID）+ label（S1/S2…）+ 元数据 + 关联文件。"""

    def __init__(self):
        self.order = []
        self.meta = {}

    def ensure(self, sid, meta=None):
        sid = str(sid).strip() or "S%d" % (len(self.order) + 1)
        if sid not in self.meta:
            self.meta[sid] = {"source_id": sid, "label": "S%d" % (len(self.order) + 1), "files": [], "meta": {}}
            self.order.append(sid)
        if meta:
            self.meta[sid]["meta"].update({k: v for k, v in meta.items() if v not in (None, "", [])})
        return sid

    def add_file(self, sid, name):
        if name and name not in self.meta[sid]["files"]:
            self.meta[sid]["files"].append(name)

    def resolve(self, value):
        """把任意标记（source_id / DOI / 题名 / 文件名 / S? 标签）解析成 source_id；解析不了返回 None。"""
        if value is None:
            return None
        if isinstance(value, dict):
            for k in ("source_id", "id", "paper_id", "doi", "title", "name", "file", "filename"):
                if value.get(k):
                    r = self.resolve(value[k])
                    if r:
                        return r
            return None
        s = str(value).strip()
        if not s:
            return None
        if s in self.meta:
            return s
        nk = norm_key(s)
        for sid in self.order:
            m = self.meta[sid]
            if m["label"] == s:
                return sid
            for k in ("doi", "title", "sha256", "hash", "source_sha256", "source_hash"):
                v = m["meta"].get(k)
                if v and norm_key(v) == nk:
                    return sid
            base = os.path.basename(s).lower()
            if base in [f.lower() for f in m["files"]]:
                return sid
            stem = os.path.splitext(base)[0]
            if stem and (stem == sid.lower() or stem == norm_key(sid)):
                return sid
        # 题名包含匹配（至少 20 个归一化字符）
        if len(nk) >= 20:
            for sid in self.order:
                t = norm_key(self.meta[sid]["meta"].get("title") or "")
                if t and (nk in t or t in nk):
                    return sid
        return None

    def public(self):
        out = []
        for sid in self.order:
            m = self.meta[sid]
            d = dict(source_id=sid, label=m["label"])
            d.update(m["meta"])
            d["files"] = list(m["files"])
            out.append(d)
        return out


def load_manifest(path, sources):
    """读取 corpus-manifest.json，登记每篇论文的 DOI/题名/作者/许可证/哈希/关联文件。"""
    obj = read_json(path)
    anomalies = []
    entries = manifest_entries(obj)
    for default_id, e in entries:
        if not isinstance(e, dict):
            continue
        sid = None
        for k in ("source_id", "id", "paper_id", "key", "name"):
            v = e.get(k)
            if isinstance(v, str) and v.strip() and " " not in v.strip():
                sid = v.strip()
                break
        meta = {}
        for k in ("doi", "title", "authors", "author", "license", "licence", "year", "journal", "venue", "url",
                  "sha256", "hash", "source_sha256", "source_hash", "content_hash", "publisher", "version"):
            if k in e and e[k] not in (None, "", []):
                meta.setdefault("doi" if k == "doi" else k, e[k])
        if isinstance(meta.get("authors"), list):
            meta["authors"] = [a if isinstance(a, str) else (a.get("name") or a.get("author") or json.dumps(a, ensure_ascii=False))
                               for a in meta["authors"]]
        sid = sources.ensure(sid or default_id, meta)
        for s in string_values(e):
            b = os.path.basename(s.strip())
            if b.lower().endswith(FILE_REF_EXT) and FILE_REF_RE.match(b):
                sources.add_file(sid, b)
    return sources.public(), anomalies


# ------------------------------------------------------------------ JSON 段落识别
def flatten_text(v):
    """把可能是字符串 / 文本片段数组 / 混合内容字段的值摊平成一段文本；若其子项本身是带 ID 的段落则返回 None。"""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        parts = []
        for x in v:
            if isinstance(x, dict) and any(k in x for k in ID_KEYS):
                return None
            t = flatten_text(x)
            if t:
                parts.append(t)
        return " ".join(parts).strip() if parts else None
    if isinstance(v, dict):
        for k in ("text", "#text", "value", "content"):
            if k in v:
                t = flatten_text(v[k])
                if t:
                    return t
        strs = [x for x in v.values() if isinstance(x, str) and x.strip()]      # 行内标记：{"_": "…", "italic": true} / {"sup": "2"}
        if len(strs) == 1 and all(isinstance(x, (str, int, float, bool)) or x is None for x in v.values()):
            return strs[0].strip()
        return None
    return None


def pick_id(d):
    for k in ID_KEYS:
        v = d.get(k)
        if isinstance(v, (str, int)) and not isinstance(v, bool):
            s = str(v).strip()
            if s and len(s) <= 120 and "\n" not in s:
                return k, s
    return None, None


def pick_text(d):
    for k in TEXT_KEYS:
        if k in d:
            t = flatten_text(d[k])
            if t and len(t.strip()) >= 20:
                return k, t.strip()
    best = None
    for k, v in d.items():
        if k in ID_KEYS or k in META_KEYS or k in SRC_KEYS:
            continue
        if isinstance(v, list) and not (v and isinstance(v[0], dict) and any(kk in v[0] for kk in ID_KEYS)):
            t = flatten_text(v)                                  # 正文放在 runs / segments / tokens 等数组字段里
            if t and len(t.strip()) >= 80:
                if best is None or len(t) > len(best[1]):
                    best = (k + "*", t.strip())
            continue
        if isinstance(v, str) and len(v.strip()) >= 80:
            if best is None or len(v) > len(best[1]):
                best = (k, v.strip())
    return best if best else (None, None)


def collect_hints(d, path):
    """从一个 dict 节点取来源标记：SRC_KEYS 的值，以及路径上的键名。返回 [(值)]。"""
    hints = []
    for k in SRC_KEYS:
        if k in d and d[k] not in (None, "", [], {}):
            hints.append(d[k])
    for k in ("doi", "article", "work"):
        if k in d and isinstance(d[k], str) and d[k].strip():
            hints.append(d[k])
    if "title" in d and isinstance(d["title"], str) and len(d["title"]) >= 20:
        hints.append(d["title"])
    return hints


def ancestor_dois(chain, path=None):
    """祖先节点上出现的 DOI：{"doi": …} 的值，或以 DOI 为键的分组（{"10.xxxx/yyy": {...}}，只取该段落所在的那一组）。"""
    out = []
    for d in chain:
        if not isinstance(d, dict):
            continue
        v = d.get("doi") or d.get("DOI")
        if isinstance(v, str) and DOI_RE.match(v.strip()) and v.strip() not in out:
            out.append(v.strip())
        for k in d:
            if isinstance(k, str) and DOI_RE.match(k) and k not in out and (path is None or k in path):
                out.append(k)
    return out


def collect_hints_chain(obj, chain, path=None):
    """段落自身的来源标记 + 上层节点的标记。上层节点的题名只在它同时带 DOI / 来源 ID 时才算，避免把语料总标题当成论文题名。"""
    hints = collect_hints(obj, [])
    for d in reversed(chain if chain else []):
        if not isinstance(d, dict):
            continue
        dois = ancestor_dois([d], path)
        has_id = bool(dois) or any(isinstance(d.get(k), str) and d.get(k).strip()
                                   for k in ("source_id", "paper_id", "id", "_id"))
        for k in SRC_KEYS:
            if k in d and d[k] not in (None, "", [], {}) and d[k] not in hints:
                hints.append(d[k])
        hints.extend(x for x in dois if x not in hints)
        t = d.get("title")
        if has_id and isinstance(t, str) and len(t) >= 20 and t not in hints:
            hints.append(t)
    return hints


def section_of(chain):
    for d in reversed(chain):
        if not isinstance(d, dict):
            continue
        for k in TITLE_KEYS:
            v = d.get(k)
            if isinstance(v, str) and 0 < len(v.strip()) <= 200:
                return v.strip()
    return ""


def small_meta(d):
    out = {}
    for k, v in d.items():
        if k in TEXT_KEYS:
            continue
        if isinstance(v, (str, int, float, bool)) and len(str(v)) <= 160:
            out[str(k)] = v
        elif isinstance(v, list) and v and all(isinstance(x, str) for x in v) and len(json.dumps(v)) <= 200:
            out[str(k)] = v
    return out


def walk_json(obj, path, chain, out, counter):
    if isinstance(obj, dict):
        # {段落ID: 文本, ...} 形态：键就是段落 ID
        if obj and all(isinstance(v, str) and len(v.strip()) >= 20 for v in obj.values()) \
                and not any(k in TEXT_KEYS or k in META_KEYS for k in obj) and not pick_id(obj)[1]:
            for k, v in obj.items():
                counter[0] += 1
                out.append({"path": list(path) + [k], "paragraph_id": str(k), "pid_key": "map_key", "text": v.strip(),
                            "text_key": "map_value", "synthetic_id": False, "hints": collect_hints_chain(obj, chain, path), "_chain": chain,
                            "section": section_of(chain), "meta": {}, "order": counter[0]})
            return
        pid_key, pid = pick_id(obj)
        if pid_key:
            tk, txt = pick_text(obj)
            if tk and not tk.endswith("*") or (tk and len(txt) >= 80):
                counter[0] += 1
                out.append({"path": list(path), "paragraph_id": pid, "pid_key": pid_key, "text": txt,
                            "text_key": tk, "synthetic_id": False, "hints": collect_hints_chain(obj, chain, path), "_chain": chain,
                            "section": section_of(chain + [obj]), "meta": small_meta(obj), "order": counter[0]})
                return
        # 无 ID 的节点：自身带长文本 → 作为自建编号段落；否则继续向下
        own = None
        for k in TEXT_KEYS:
            if k in obj:
                t = flatten_text(obj[k])
                if t and len(t.strip()) >= 80:
                    own = (k, t.strip())
                    break
        if own:
            counter[0] += 1
            out.append({"path": list(path), "paragraph_id": "para-%d" % counter[0], "pid_key": None, "text": own[1],
                        "text_key": own[0], "synthetic_id": True, "hints": collect_hints_chain(obj, chain, path), "_chain": chain,
                        "section": section_of(chain + [obj]), "meta": small_meta(obj), "order": counter[0]})
            for k, v in obj.items():
                if k not in TEXT_KEYS and isinstance(v, (dict, list)):
                    walk_json(v, path + [k], chain + [obj], out, counter)
            return
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                walk_json(v, path + [k], chain + [obj], out, counter)
            elif isinstance(v, str) and len(v) >= 200 and k not in META_KEYS and k not in SRC_KEYS:
                counter[0] += 1
                out.append({"path": list(path) + [k], "paragraph_id": "para-%d" % counter[0], "pid_key": None,
                            "text": v.strip(), "text_key": k, "synthetic_id": True,
                            "hints": collect_hints_chain(obj, chain, path), "_chain": chain, "section": section_of(chain + [obj]),
                            "meta": {}, "order": counter[0]})
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                walk_json(v, path + [i], chain, out, counter)
            elif isinstance(v, str) and len(v) >= 200:
                counter[0] += 1
                out.append({"path": list(path) + [i], "paragraph_id": "para-%d" % counter[0], "pid_key": None,
                            "text": v.strip(), "text_key": None, "synthetic_id": True, "hints": [],
                            "section": section_of(chain), "meta": {}, "order": counter[0]})


def path_str(path):
    s = ""
    for t in path:
        s += "[%d]" % t if isinstance(t, int) else ("." if s else "") + str(t)
    return s or "$"


# ------------------------------------------------------------------ XML / PDF / 文本
XML_META = {}


def paragraphs_from_xml(path):
    import xml.etree.ElementTree as ET
    out, counter = [], [0]

    def local(tag):
        return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""

    def rec(el, section, sec_id):
        sec, sid = section, sec_id
        for ch in el:
            if local(ch.tag) == "title" and (ch.text or "").strip():
                sec = " ".join("".join(ch.itertext()).split())
        if local(el.tag) in ("sec", "abstract", "ack", "app", "app-group", "author-notes", "fn-group", "ref-list", "caption"):
            sid = el.get("id") or sid
        if local(el.tag) == "p":
            pid = None
            for k in ("id", "{http://www.w3.org/XML/1998/namespace}id"):
                if el.get(k):
                    pid = el.get(k)
                    break
            txt = " ".join("".join(el.itertext()).split())
            if len(txt) >= 20:
                counter[0] += 1
                counts[sec_id] = counts.get(sec_id, 0) + 1
                if not pid:                                   # 出版商 XML 的段落没带 id：用“所在小节 id + 序号”作自建编号
                    pid = "%s-p%d" % (sec_id or "x", counts[sec_id])
                out.append({"path": [counter[0]], "paragraph_id": pid, "pid_key": "id" if el.get("id") else None,
                            "text": txt, "text_key": "p", "synthetic_id": not el.get("id"), "hints": [],
                            "section": sec, "meta": {}, "order": counter[0]})
            return
        for ch in el:
            rec(ch, sec, sid)

    counts = {}
    try:
        root = ET.parse(path).getroot()
    except Exception as e:                                    # 解析失败：记录后返回空
        return out, "xml_parse_error: %s" % e
    doi = None
    for el in root.iter():
        if local(el.tag) == "article-id" and (el.get("pub-id-type") or "").lower() == "doi":
            doi = "".join(el.itertext()).strip()
            break
    title = None
    for el in root.iter():
        if local(el.tag) == "article-title":
            title = " ".join("".join(el.itertext()).split())
            break
    rec(root, "", root.get("id"))
    for p in out:
        p["hints"] = [x for x in (doi, title) if x]
    authors = []
    for el in root.iter():
        if local(el.tag) == "contrib" and (el.get("contrib-type") or "author") == "author":
            for nm in el:
                if local(nm.tag) == "name":                       # 按本地标签名找，带命名空间的出版商 XML 也适用
                    gn = next((" ".join("".join(x.itertext()).split()) for x in nm if local(x.tag) == "given-names"), "")
                    sn = next((" ".join("".join(x.itertext()).split()) for x in nm if local(x.tag) == "surname"), "")
                    full = " ".join(x for x in (gn, sn) if x) or " ".join("".join(nm.itertext()).split())
                    if full and full not in authors and len(full) <= 120:
                        authors.append(full)
    XML_META[os.path.basename(path)] = {"doi": doi, "title": title, "authors": authors}
    return out, None


def paragraphs_from_pdf(path):
    pages = []
    backend = None
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")                       # PyMuPDF 旧导入名的弃用提示不写进 stderr
            try:
                import pymupdf as fitz                             # PyMuPDF >= 1.24
            except ImportError:
                import fitz                                        # PyMuPDF < 1.24
        doc = fitz.open(path)
        pages = [pg.get_text("text") for pg in doc]
        backend = "pymupdf"
    except Exception:
        try:
            import pypdf
            r = pypdf.PdfReader(path)
            pages = [(pg.extract_text() or "") for pg in r.pages]
            backend = "pypdf"
        except Exception as e:
            return [], None, "pdf_extract_unavailable: %s" % e
    out, n = [], [0]
    for i, txt in enumerate(pages, 1):
        for chunk in re.split(r"\n\s*\n", txt):
            c = " ".join(chunk.split())
            if len(c) >= 20:
                n[0] += 1
                out.append({"path": [i], "paragraph_id": "page%d-p%d" % (i, n[0]), "pid_key": None, "text": c,
                            "text_key": "page", "synthetic_id": True, "hints": [], "section": "", "meta": {"page": i},
                            "order": n[0]})
    low = [i + 1 for i, t in enumerate(pages) if len(t.strip()) < 40]
    return out, {"backend": backend, "pages": len(pages), "low_text_pages": low}, None


def paragraphs_from_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    out, n = [], [0]
    for chunk in re.split(r"\n\s*\n", raw):
        c = chunk.strip()
        if len(c) >= 20:
            n[0] += 1
            out.append({"path": [n[0]], "paragraph_id": "para-%d" % n[0], "pid_key": None, "text": c,
                        "text_key": None, "synthetic_id": True, "hints": [], "section": "", "meta": {}, "order": n[0]})
    return out


# ------------------------------------------------------------------ 对齐提示
ABBR_PAREN_RE = re.compile(r"\(([A-Z][A-Za-z0-9\-]{1,11})\)")
LOWER_OK = {"and", "of", "for", "the", "in", "on", "from", "with", "by", "to", "de", "la", "vs", "a", "an"}
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-'’]*")
STOP = set("""a an the and or of for in on with to by from as at is are was were be been this that these those we our us
you your they their it its their not no but if then than so such can may might could would should will shall must have has
had do does did there here where when while during after before above below under between among into onto over within
without also both each all any some more most other others same only very via per using used use based note however
thus therefore here ie eg fig figure figures table tables section sections ref refs eq eqs supplementary materials
methods method results result conclusions conclusion discussion introduction abstract background related work
paper papers study studies article data model models analysis analyses author authors present proposed propose
shown show shows shown given gives give provided provides respectively approximately et al
finally according hence therefore thus moreover furthermore however whereas besides overall specifically
particularly notably importantly similarly consequently accordingly indeed namely instead otherwise additionally
together compared taken since because due while whereas first second third meanwhile also although though
""".split())
CONNECT = {"of", "the", "and", "for", "in", "on", "with", "de", "la", "du", "des", "vs"}
GENERIC_SINGLE = set("""chinese english japanese german french spanish italian russian mandarin korean arabic portuguese
internet online website web mobile cloud large deep neural social public private national international clinical medical
""".split())


def worth_flagging(term):
    """跨篇同名候选是否值得提示：缩写/带数字或连字符的词、多词短语、以及较长的专名；滤掉语种、网络等泛词。"""
    t = term.strip()
    low = t.lower()
    if " " in t:
        return low not in STOP
    if sum(1 for c in t if c.isupper()) >= 2 or any(c.isdigit() or c in "-’'" for c in t):
        return True
    return len(t) >= 6 and low not in STOP and low not in GENERIC_SINGLE


def abbr_definitions(text):
    """识别“全称 (缩写)”写法；线性向左取词，不做嵌套量词回溯。返回 [(全称, 缩写)]。"""
    out = []
    for m in ABBR_PAREN_RE.finditer(text):
        abbr = m.group(1)
        if sum(1 for ch in abbr if ch.isupper()) < 2 or not abbr.isalpha():
            continue
        words = WORD_RE.findall(text[max(0, m.start() - 160):m.start()])
        long = []
        for w in reversed(words):
            lw = w.lower()
            if (w[:1].isupper() and lw not in STOP) or lw in LOWER_OK:
                long.append(w)
                if len(long) >= 8:
                    break
            else:
                break
        while long and long[-1].lower() in LOWER_OK:
            long.pop()
        if 2 <= len(long) <= 8 and norm_key(" ".join(long)) != norm_key(abbr):
            out.append((" ".join(reversed(long)), abbr))
    return out


def term_keys(text):
    """候选术语：全大写缩写（≥2 个大写字母）与 1–4 词的专有名词短语。只是字符串层面的候选。"""
    words = [(m.group(0), m.start()) for m in WORD_RE.finditer(text)]
    lower_counts = {}
    for w, _ in words:
        if w[:1].islower():
            lower_counts[w.lower()] = lower_counts.get(w.lower(), 0) + 1
    out = []
    for i, (w, pos) in enumerate(words):
        if 2 <= len(w) <= 12 and sum(1 for c in w if c.isupper()) >= 2:      # 缩写，如 BERT、LiCoO2
            out.append((w, pos))
        # 专有名词开头：不在停用词里；且（全文从不以小写出现 或 词内有额外大写 或 长度≥5）
        if w[:1].isupper() and w.lower() not in STOP \
                and (w.lower() not in lower_counts or any(c.isupper() for c in w[1:]) or len(w) >= 5):
            phrase, last, j = [w], i, i + 1
            while j < len(words) and len(phrase) < 4:
                w2 = words[j][0]
                if w2[:1].isupper() and w2.lower() not in STOP:
                    phrase.append(w2)
                    last = j
                    j += 1
                elif w2.lower() in CONNECT and j + 1 < len(words) and words[j + 1][0][:1].isupper() \
                        and words[j + 1][0].lower() not in STOP:
                    phrase.append(w2)
                    j += 1
                else:
                    break
            if len(phrase) >= 2 or len(w) >= 5:
                out.append((" ".join(phrase[:last - i + 1]), pos))
    return out


def alignment_hints(paras):
    counts, first, abbr_defs = {}, {}, {}
    for p in paras:
        key = (p["source_id"], p["paragraph_id"])
        seen = set()
        for full, abbr in abbr_definitions(p["text"]):
            abbr_defs.setdefault(norm_key(abbr).upper(), set()).add(norm_key(full))
        for term, _ in term_keys(p["text"]):
            k = norm_key(term)
            if not k or k in seen:
                continue
            seen.add(k)
            d = counts.setdefault(k, {"surface": term, "sources": {}})
            d["sources"][p["source_id"]] = d["sources"].get(p["source_id"], 0) + 1
            first.setdefault((k, p["source_id"]), key)
    sources = sorted({p["source_id"] for p in paras})
    shared = []
    for k, d in counts.items():
        if len(d["sources"]) < 2 or not worth_flagging(d["surface"]):
            continue
        shared.append({"term": d["surface"], "per_source": d["sources"],
                       "example": {s: list(first[(k, s)]) for s in d["sources"]}})
    shared.sort(key=lambda x: (-min(x["per_source"].values()), -sum(x["per_source"].values()), x["term"]))
    ambiguous = [{"abbr": a, "expansions": sorted(v)} for a, v in sorted(abbr_defs.items()) if len(v) > 1]
    defs = [{"abbr": a, "expansion": sorted(v)[0]} for a, v in sorted(abbr_defs.items())]
    single = {}
    for k, d in counts.items():
        for s in d["sources"]:
            single[s] = single.get(s, 0) + 1
    return {"sources": sources, "candidate_terms_per_source": single, "shared_terms": shared,
            "abbreviations_defined": defs, "ambiguous_abbreviations": ambiguous,
            "note": "只是字符串层面的候选：同名不等于同一对象，是否合并必须由阅读后给出依据（见 references/schema.md）。"}


# ------------------------------------------------------------------ 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULTS["input"], help="案例输入目录（默认 /input）")
    ap.add_argument("--work", default=DEFAULTS["work"], help="工作目录（默认 /app/work）")
    ap.add_argument("--out", default=DEFAULTS["out"], help="输出目录；给出时先落一份 partial 的 result.json（默认 /app/output）")
    ap.add_argument("--case", default=None, help="case.json 路径（默认 <input>/case.json）")
    ap.add_argument("--source-map", default=None, help='{"文件名或JSON路径前缀": "source_id"}，人工指定来源')
    ap.add_argument("--max-hints", type=int, default=30)
    ap.add_argument("--include", nargs="*", default=None, help="强制按论文材料处理的文件名（被误判为非材料时使用）")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    anomalies, notes = [], []

    files = discover(a.input)
    for f in files:                                          # --include：把被文件名规则误判为非材料的文件拉回来
        if a.include and (f["name"] in a.include or f["rel"] in a.include):
            f["non_material"] = False
    if not files:
        print(json.dumps({"status": "cannot_determine", "reason": "输入目录里没有可识别的材料文件", "input": a.input},
                         ensure_ascii=False, indent=2))
        return 3

    # 1) 清单
    sources = Sources()
    manifest_file = None
    for f in files:
        if f["kind"] != "json" or f["non_material"]:
            continue
        try:
            obj = read_json(f["path"])
        except Exception:
            continue
        if re.search(r"manifest", f["name"], re.I) or looks_like_manifest(obj):
            srcs, _ = load_manifest(f["path"], sources)
            manifest_file = f["name"]
            if len(srcs) >= 2:
                break
    src_list = sources.public()

    # 2) 逐个材料文件抽段落
    raw, pdf_info, empty_files = [], {}, set()
    json_tops = {}
    for f in files:
        if f["non_material"] or f["name"] == manifest_file:
            continue
        before = len(raw)
        if f["kind"] == "json":
            try:
                obj = read_json(f["path"])
            except Exception as e:
                anomalies.append("json_parse_error: %s (%s)" % (f["name"], str(e)[:80]))
                continue
            out, counter = [], [0]
            walk_json(obj, [], [], out, counter)
            for p in out:
                p["file"] = f["name"]
            raw.extend(out)
            json_tops[f["name"]] = obj
        elif f["kind"] == "xml":
            out, err = paragraphs_from_xml(f["path"])
            if err:
                anomalies.append(err.split(":")[0] + ": " + f["name"])
            for p in out:
                p["file"] = f["name"]
            raw.extend(out)
        elif f["kind"] == "pdf":
            out, info, err = paragraphs_from_pdf(f["path"])
            if err:
                anomalies.append(err.split(":")[0] + ": " + f["name"])
            if info:
                pdf_info[f["name"]] = info
                if info.get("low_text_pages"):
                    anomalies.append("pdf_low_text_pages: %s %s（可能是扫描页，无法由文本核实）" % (f["name"], info["low_text_pages"][:10]))
            for p in out:
                p["file"] = f["name"]
            raw.extend(out)
        else:
            out = paragraphs_from_text(f["path"])
            for p in out:
                p["file"] = f["name"]
            raw.extend(out)
        if len(raw) == before:
            empty_files.add(f["name"])

    if not raw:
        res = {"schema": SCHEMA, "stage": "index", "status": "cannot_determine",
               "status_reason": "没有从输入材料中抽到任何论文正文段落；请人工检查材料文件是否缺失或格式不受支持",
               "anomalies": anomalies, "files_seen": [f["name"] for f in files]}
        write_json(os.path.join(a.work, "corpus_index.json"), res)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 3

    # 3) 判定每段的来源
    for p in raw:
        p["text"] = clean_tex(p["text"])
    raw = [p for p in raw if p["text"]]
    overrides = {}
    smap = None
    if a.source_map:
        try:
            smap = json.loads(a.source_map) if a.source_map.strip().startswith("{") else read_json(a.source_map)
        except Exception as e:
            anomalies.append("source_map_invalid: --source-map 不是合法的 JSON 对象或文件路径 (%s)" % str(e)[:80])
    for k, v in (smap or {}).items():
        if isinstance(v, dict):                                # 允许顺便给出元数据：{"file.pdf": {"source_id": "S3", "title": "…"}}
            meta = {mk: v[mk] for mk in ("doi", "title", "authors", "year", "license", "sha256") if v.get(mk)}
            sid = sources.ensure(v.get("source_id") or v.get("id") or k, meta)
        else:
            sid = sources.ensure(v)
        overrides[str(k).lower()] = sid
    for p in raw:
        sid, how, conf = None, None, "high"
        file_sources = {}
        if p["file"].lower() in overrides:
            sid, how = overrides[p["file"].lower()], "source_map"
        if sid is None:
            for key in p["path"]:                              # 人工指定的 JSON 路径键
                if isinstance(key, str) and key.lower() in overrides:
                    sid, how = overrides[key.lower()], "source_map"
                    break
        if sid is None:
            for h in p["hints"]:                               # 段级/上层节点标记（就近优先）
                sid = sources.resolve(h)
                if sid:
                    how = "paragraph_or_parent_marker"
                    break
        if sid is None and not src_list:
            ad = sorted({str(h).strip() for h in p["hints"] if isinstance(h, str) and DOI_RE.match(h.strip())})
            if len(ad) == 1:                                     # 没有清单：祖先节点上唯一的 DOI 直接作为来源 ID
                sid, how, conf = sources.ensure(ad[0], {"doi": ad[0]}), "ancestor_doi", "high"
        if sid is None:
            for key in p["path"]:                              # 路径上的键名（primary/secondary/各篇 id）
                if isinstance(key, str):
                    sid = sources.resolve(key)
                    if sid:
                        how, conf = "json_path_key", "medium"
                        break
        if sid is None:
            low = p["file"].lower()
            if src_list:
                for s in src_list:                             # 清单里登记的文件名
                    if low in [x.lower() for x in s["files"]]:
                        sid, how = s["source_id"], "manifest_file"
                        break
            m1 = re.search(r"primary|first|paper_?1|p1", low)
            m2 = re.search(r"secondary|second|paper_?2|p2", low)
            if sid is None and (m1 or m2) and low != "material.json":
                how, conf = "file_name", "medium"
                if src_list:
                    sid = src_list[0 if m1 else min(1, len(src_list) - 1)]["source_id"]
                else:                                         # 没有清单：以文件名登记一个来源
                    stem = os.path.splitext(p["file"])[0]
                    sid = file_sources.setdefault(stem.lower(), sources.ensure(stem))
            if sid is None:
                top = json_tops.get(p["file"])
                if isinstance(top, dict):
                    for k in ("doi", "title", "paper_id", "source_id", "id"):
                        if top.get(k):
                            sid = sources.resolve(top[k])
                            if sid:
                                how, conf = "file_header", "medium"
                                break
        p["_sid"], p["_how"], p["_conf"] = sid, how, conf

    # 3b) 仍未定来源的段落：按文件 + 路径首段分组，依次对应尚无段落的清单条目
    unresolved = [p for p in raw if p["_sid"] is None]
    if unresolved:
        groups, stems = {}, {}
        for p in unresolved:
            # 分组键 = 文件 + 路径首段（路径只有一层时整份文件算一组）
            gkey = str(p["path"][0]) if len(p["path"]) >= 2 else "*"
            g = (p["file"], gkey)
            groups.setdefault(g, []).append(p)
        have = {p["_sid"] for p in raw if p["_sid"]}
        free = [s["source_id"] for s in src_list if s["source_id"] not in have]
        multi_file = len({g[0] for g in groups}) < len(groups)       # 同一文件被分成多组 → 来源名带组号
        for (fname, gkey), items in groups.items():
            if free:
                sid, how = free.pop(0), "position_fallback"
            else:
                stem = os.path.splitext(fname)[0]
                if multi_file and gkey != "*" and DOI_RE.match(gkey):
                    stem = gkey                                        # 分组键本身就是 DOI：直接用它作来源 ID
                elif multi_file and gkey != "*":
                    stem = "%s_%s" % (stem, re.sub(r"[^\w\-]", "_", gkey)[:30])
                if stem.lower() in stems:
                    sid = stems[stem.lower()]
                else:
                    sid = sources.ensure(stem)
                    stems[stem.lower()] = sid
                how = "inferred_new_source"
            for p in items:
                p["_sid"], p["_how"], p["_conf"] = sid, how, "low"
        anomalies.append("source_mapping_inferred: %d 个段落的论文归属是按位置推断的，请核对 corpus_<S?>.md 的题头与正文是否对应"
                         % len(unresolved))
    if not src_list:
        anomalies.append("manifest_missing: 未找到语料清单；来源 ID 由材料文件推断")

    # 3c) 同一篇论文以两种文件形式各算了一个来源（如汇总索引 + 出版商 XML）：正文高度重合则并回一个来源，
    #     优先保留段落 ID 是材料自带编号、且不是清单登记之外新推断出来的那一方
    sig_raw = {}
    for p in raw:
        nk = norm_match(p["text"])
        if len(nk) >= 40:
            sig_raw.setdefault(p["_sid"], set()).add(nk[:200])
    for i, s1 in enumerate(list(sources.order)):
        for s2 in list(sources.order)[i + 1:]:
            if s1 not in sig_raw or s2 not in sig_raw:
                continue
            inter = len(sig_raw[s1] & sig_raw[s2])
            union = len(sig_raw[s1] | sig_raw[s2]) or 1
            if not inter or inter / float(union) < 0.5:
                continue

            def rank(s):
                rows = [p for p in raw if p["_sid"] == s]
                return (1 - (sum(1 for p in rows if p["synthetic_id"]) / float(len(rows) or 1)),
                        -sum(1 for p in rows if p["_how"] == "inferred_new_source"), len(rows))
            keep, drop = (s1, s2) if rank(s1) >= rank(s2) else (s2, s1)
            for p in raw:
                if p["_sid"] == drop:
                    p["_sid"], p["_how"] = keep, (p["_how"] or "") + "+format_merged"
            for fn in sources.meta[drop]["files"]:
                sources.add_file(keep, fn)
            sources.order.remove(drop)
            del sources.meta[drop]
            anomalies.append("same_paper_two_formats_merged: `%s` 与 `%s` 正文重合（Jaccard=%.2f），判定为同一篇的两种格式，已并为 `%s`；同篇多格式不算跨篇证据"
                             % (drop, keep, inter / float(union), keep))

    # 3d) 清单没给作者的来源：用其 XML / JSON 文件自带的作者名单补上（同一来源的多个文件须给出同一份名单）
    def source_files(sid):                                       # 清单登记的文件 + 实际读到段落的文件
        seen = []
        for fn in list(sources.meta[sid]["files"]) + [p["file"] for p in raw if p["_sid"] == sid]:
            if fn not in seen:
                seen.append(fn)
        return seen

    for sid in sources.order:
        if sources.meta[sid]["meta"].get("authors"):
            continue
        lists = []
        for fn in source_files(sid):
            if fn in XML_META and XML_META[fn]["authors"]:
                lists.append(XML_META[fn]["authors"])
            elif fn in json_tops and isinstance(json_tops[fn], dict) and json_tops[fn].get("authors"):
                lists.append([a if isinstance(a, str) else (a.get("name") or "") for a in json_tops[fn]["authors"]])
        uniq = [list(x) for x in {tuple(x) for x in lists if any(x)}]
        if len(uniq) == 1:
            sources.meta[sid]["meta"]["authors"] = list(uniq[0])
            anomalies.append("authors_from_material_file: `%s` 的清单条目未列作者，已取自材料文件自带信息" % sid)
        elif len(uniq) > 1:
            anomalies.append("authors_conflict: `%s` 的各材料文件给出的作者名单不一致（%d 份），未写入" % (sid, len(uniq)))

    # 3e) 清单缺失或没写全时：用该来源各材料文件自带的 DOI / 题名补全元数据（多个文件说法不一致就不写）
    manifest_ids = {s["source_id"] for s in src_list}          # 清单明确给出的来源 ID 不改名
    for sid in sources.order:
        for field in ("doi", "title", "license"):
            if sources.meta[sid]["meta"].get(field):
                continue
            vals = set()
            for fn in source_files(sid):
                if fn in XML_META and XML_META[fn].get(field):
                    vals.add(str(XML_META[fn][field]).strip())
                elif fn in json_tops and isinstance(json_tops[fn], dict) and json_tops[fn].get(field) \
                        and isinstance(json_tops[fn][field], str) and json_tops[fn][field].strip():
                    vals.add(json_tops[fn][field].strip())
            if len(vals) == 1:
                sources.meta[sid]["meta"][field] = vals.pop()
                if field == "doi":
                    anomalies.append("metadata_from_material_file: `%s` 的 DOI 取自材料文件自带的题名信息（清单未给出）" % sid)
        if not sources.meta[sid]["meta"].get("doi") or not sources.meta[sid]["meta"].get("title"):
            # 文件头没有、但每个段落的上层节点都带着同一个 DOI / 题名：用它补全
            hv = {"doi": set(), "title": set()}
            for p in raw:
                if p["_sid"] != sid:
                    continue
                for h in p["hints"]:
                    if not isinstance(h, str):
                        continue
                    if DOI_RE.match(h.strip()):
                        hv["doi"].add(h.strip())
                    elif len(h.strip()) >= 20 and not re.search(r"[/\\]", h):
                        hv["title"].add(h.strip())
            for field in ("doi", "title"):
                if not sources.meta[sid]["meta"].get(field) and len(hv[field]) == 1:
                    sources.meta[sid]["meta"][field] = hv[field].pop()
        if sources.meta[sid]["meta"].get("doi") and sid not in manifest_ids \
                and not re.match(r"^s\d+$", sid, re.I) and norm_key(sid) != norm_key(sources.meta[sid]["meta"]["doi"]):
            # 来源 ID 是从文件名推断出来的占位名：改成 DOI，便于结果里引用
            new = sources.meta[sid]["meta"]["doi"]
            if new not in sources.meta:
                anomalies.append("source_id_renamed: `%s` → `%s`（按材料自带 DOI 规范来源 ID）" % (sid, new))
                sources.meta[new] = sources.meta.pop(sid)
                sources.order[sources.order.index(sid)] = new
                for p in raw:
                    if p["_sid"] == sid:
                        p["_sid"] = new
                sid = new

    # 4) 去重 + 变体检测
    final, variants = {}, []
    for p in raw:
        sid = p["_sid"]
        sources.add_file(sid, p["file"])
        k = (sid, p["paragraph_id"])
        row = {"source_id": sid, "paragraph_id": p["paragraph_id"], "text": p["text"], "section": p["section"],
               "file": p["file"], "json_path": path_str(p["path"]), "synthetic_id": p["synthetic_id"],
               "mapping": p["_how"], "mapping_confidence": p["_conf"], "order": p["order"], "meta": p["meta"]}
        prev = final.get(k)
        if prev is None:
            final[k] = row
        else:
            prev.setdefault("also_in", []).append(p["file"])
            a_n, b_n = norm_match(prev["text"]), norm_match(p["text"])
            if a_n != b_n and not (a_n.startswith(b_n) or b_n.startswith(a_n)):
                variants.append({"source_id": sid, "paragraph_id": p["paragraph_id"], "files": sorted({prev["file"], p["file"]}),
                                 "note": "同一段落在两种格式里文本不同（常见于行内公式线性化差异）"})
            if len(b_n) > len(a_n):
                row["also_in"] = prev.get("also_in", []) + [prev["file"]]
                final[k] = row
    paras = list(final.values())
    # 4b) 同一篇里“同文不同编号”的段落（例如 JSON 与出版商 XML 各给了一套编号）：只保留材料自带编号的那份
    by_text, dropped = {}, []
    for r in sorted(paras, key=lambda x: (x["synthetic_id"], x["file"].lower().endswith(".xml"))):
        nk = norm_match(r["text"])
        if len(nk) < 40:
            continue
        prev = by_text.get((r["source_id"], nk))
        if prev is None:
            by_text[(r["source_id"], nk)] = r
        elif r["file"] == prev["file"]:
            continue                                          # 同一文件里的重复短句是原文如此，保留
        else:
            prev.setdefault("also_in", [])
            if r["file"] not in prev["also_in"]:
                prev["also_in"].append(r["file"])
            prev.setdefault("alt_paragraph_ids", []).append(r["paragraph_id"])
            dropped.append(r)
    if dropped:
        paras = [r for r in paras if r not in dropped]
        anomalies.append("format_duplicates_dropped: %d 个段落与另一格式里的段落同文但编号不同，已只保留材料自带编号的一份（同篇多格式不算跨篇证据）" % len(dropped))
    for s in sources.order:
        rows = [r for r in paras if r["source_id"] == s]
        rows.sort(key=lambda r: r["order"])
        for i, r in enumerate(rows, 1):
            r["seq"] = i
    paras.sort(key=lambda r: (sources.order.index(r["source_id"]), r["seq"]))
    if variants:
        anomalies.append("paragraph_text_variants: %d 个段落存在格式间文本差异（见 corpus_index.json.variants）" % len(variants))

    # 5) 独立性 / 空来源检查
    src_rows = {}
    for s in sources.order:
        rows = [r for r in paras if r["source_id"] == s]
        chars = sum(len(r["text"]) for r in rows)
        kinds = sorted({("pdf_page" if r["file"].lower().endswith(".pdf") else ("jats_paragraph_id" if not r["synthetic_id"] else "synthetic_index"))
                        for r in rows})
        src_rows[s] = {"paragraphs": len(rows), "chars": chars, "location_kinds": kinds,
                       "synthetic_id_ratio": (round(sum(1 for r in rows if r["synthetic_id"]) / float(len(rows)), 3) if rows else None),
                       "mapping": sorted({r["mapping"] or "unknown" for r in rows}),
                       "mapping_confidence": ("low" if any(r["mapping_confidence"] == "low" for r in rows) else
                                              "medium" if any(r["mapping_confidence"] == "medium" for r in rows) else "high"),
                       "first_paragraph_ids": [r["paragraph_id"] for r in rows[:4]],
                       "sample_text": next((r["text"][:160] for r in rows if len(r["text"]) >= 200), rows[0]["text"][:160] if rows else "")}
        if not rows:
            anomalies.append("source_without_text: %s 在材料里没有任何正文段落" % s)
        elif chars < 1500:
            anomalies.append("source_text_short: %s 只有 %d 个字符，可能只是摘要" % (s, chars))
    sig = {}
    for s in sources.order:
        sig[s] = {norm_match(r["text"])[:200] for r in paras if r["source_id"] == s and len(norm_match(r["text"])) >= 40}
    for i, s1 in enumerate(sources.order):
        for s2 in sources.order[i + 1:]:
            inter = len(sig[s1] & sig[s2])
            union = len(sig[s1] | sig[s2]) or 1
            if inter and inter / float(union) > 0.5:
                anomalies.append("sources_not_independent: %s 与 %s 正文高度重合（Jaccard=%.2f），可能是同一篇的不同格式，不得当作跨篇证据"
                                 % (s1, s2, inter / float(union)))
    if len(sources.order) == 1:
        anomalies.append("single_source: 只识别出一篇论文；跨篇对齐无从谈起，如确有两篇请用 --source-map 指定")
    for name in sorted(empty_files):
        anomalies.append("file_without_text: %s 没有抽到文本（空文件、扫描件或格式不受支持）" % name)

    # 6) 落盘
    for i, s in enumerate(sources.order, 1):                  # 标签按最终顺序重新编号（合并过的来源会留下空号）
        sources.meta[s]["label"] = "S%d" % i
    src_public = sources.public()
    for s in src_public:
        s["stats"] = src_rows.get(s["source_id"], {})
    with open(os.path.join(a.work, "paragraphs.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in paras:
            f.write(json.dumps({k: r.get(k) for k in ("source_id", "paragraph_id", "text", "section", "file", "seq",
                                                       "synthetic_id", "meta", "also_in")}, ensure_ascii=False) + "\n")
    for s in src_public:
        rows = [r for r in paras if r["source_id"] == s["source_id"]]
        L = ["# %s | source_id=%s" % (s["label"], s["source_id"]),
             "- title: %s" % (s.get("title") or "（清单未给出）"),
             "- doi: %s | authors: %s | license: %s" % (s.get("doi") or "—", "; ".join(s.get("authors") or []) or "—", s.get("license") or "—"),
             "- files: %s | paragraphs: %d | location: %s | synthetic_id: %s" % (
                 ", ".join(s.get("files") or []), len(rows), "/".join(s["stats"].get("location_kinds") or []),
                 "yes" if s["stats"].get("synthetic_id_ratio") else "no"),
             "- 段落 ID 是材料自带的标识，不是 PDF 页码；引文请从下一行开始逐字复制。", ""]
        for r in rows:
            L.append("## [%s|%s] %s%s" % (s["label"], r["paragraph_id"], ("§ " + r["section"]) if r["section"] else "",
                                         "" if not r["synthetic_id"] else " (synthetic_id)"))
            L.append(r["text"])
            L.append("")
        write_text(os.path.join(a.work, "corpus_%s.md" % re.sub(r"[^\w\-]", "_", s["label"])), "\n".join(L))

    hints = alignment_hints(paras)
    write_json(os.path.join(a.work, "alignment_hints.json"), hints)
    case_file = a.case or os.path.join(a.input, "case.json")
    if not os.path.exists(case_file):
        case_file = None
    a.case = case_file
    index = {"schema": SCHEMA, "stage": "index", "generated_at": now_iso(), "input_dir": os.path.abspath(a.input),
             "case_file": case_file,
             "manifest_file": manifest_file, "files_seen": [dict(name=f["name"], rel=f["rel"], kind=f["kind"],
                                                                 bytes=f["size"], material=not f["non_material"]) for f in files],
             "sources": src_public, "paragraphs_total": len(paras), "variants": variants, "pdf_info": pdf_info,
             "anomalies": anomalies, "notes": notes,
             "location_semantics": "paragraph_id 为材料自带段落标识（JATS 段落 ID 等）；synthetic_id=true 的编号是本脚本自建；只有 PDF 抽取才对应真实页码"}
    write_json(os.path.join(a.work, "corpus_index.json"), index)

    if a.out:
        os.makedirs(a.out, exist_ok=True)
        write_json(os.path.join(a.out, "corpus_index.json"), index)
        rp = os.path.join(a.out, "result.json")
        if not os.path.exists(rp):                              # 先落诚实的 partial，后续步骤只完善
            case = read_json(a.case) if a.case else {}
            res = {"schema": SCHEMA, "case_id": case_identifier(case), "input_id": case_identifier(case),
                   "status": "partial", "stage": "index",
                   "status_reason": "段落索引与来源登记已完成；实体、关系、对齐与查询尚未抽取（进行中）",
                   "contract_fields": {k: None for k in contract_field_names(case)},
                   "unmapped_contract_fields": contract_field_names(case),
                   "sources": [{"source_id": s["source_id"], "label": s["label"], "title": s.get("title"),
                                "doi": s.get("doi"), "paragraphs": s["stats"].get("paragraphs")} for s in src_public],
                   "uncertainties": list(anomalies), "generated_at": now_iso()}
            write_json(rp, res)
    log_step(a.work, "build_index", "paragraph index built", sources=[s["source_id"] for s in src_public],
             paragraphs=len(paras), anomalies=len(anomalies))

    shown = hints["shared_terms"][:a.max_hints]
    shown_sources = src_public[:12]
    summary = {"status": "ok", "sources_total": len(src_public), "sources": [
        {"source_id": s["source_id"], "label": s["label"], "title": (s.get("title") or "")[:90], "doi": s.get("doi"),
         "files": s.get("files"), "paragraphs": s["stats"].get("paragraphs"), "chars": s["stats"].get("chars"),
         "location": s["stats"].get("location_kinds"), "mapping": s["stats"].get("mapping"),
         "mapping_confidence": s["stats"].get("mapping_confidence"), "sample": s["stats"].get("sample_text")}
                        for s in shown_sources],
        "sources_omitted": max(0, len(src_public) - len(shown_sources)),
        "paragraphs_total": len(paras), "anomalies": anomalies,
        "alignment_hints": {"shared_terms_total": len(hints["shared_terms"]),
                            "shared_terms_top": [{"term": t["term"], "n": t["per_source"]} for t in shown],
                            "ambiguous_abbreviations": hints["ambiguous_abbreviations"][:10],
                            "abbreviations_defined_total": len(hints["abbreviations_defined"])},
        "work_files": ["paragraphs.jsonl", "corpus_index.json", "alignment_hints.json"] +
                      ["corpus_%s.md" % s["label"] for s in src_public],
        "next": "完整读一遍 task.md；按 corpus_<S?>.md 逐篇阅读，写 graph_part_<S?>.json（格式见 references/schema.md）；用 grep_corpus.py 定位段落"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
