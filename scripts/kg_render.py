#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图谱预览渲染，仅依赖标准库：把 graph.json 的节点与边画成 SVG（矢量、可编辑、带完整名称）和 PNG（真实栅格预览）。

评测容器里通常没有 Graphviz / Mermaid 渲染器，所以这里自带一个极简绘制器：
  布局 —— 按实体类型分列（论文/研究者 → 方法/材料 → 任务/指标 → 数据集 → 结果 → 结论），同列按来源与 id 排序；
  连线 —— 直接同现的边深灰，同段的边中灰，间接的边土黄，脚本自动生成的作者边浅灰；
  节点 —— 底色表示类型；跨篇共享的概念加黑色粗框；PNG 里用内置 5x7 点阵字体写节点 id，SVG 里写完整名称。
PNG 是给评审快速看的缩略图；要看清文字请打开 SVG 或 graph.md。
"""
import math
import os
import struct
import zlib
from xml.sax.saxutils import escape

# 5x7 点阵字体：每行 5 位，写成 14 位十六进制（7 行 × 2 位）
_FONT_HEX = {
    "A": "0E11111F111111", "B": "1E11111E11111E", "C": "0E11101010110E", "D": "1E11111111111E", "E": "1F10101E10101F",
    "F": "1F10101E101010", "G": "0E11101711110F", "H": "1111111F111111", "I": "0E04040404040E", "J": "0702020202120C",
    "K": "11121418141211", "L": "1010101010101F", "M": "111B1515111111", "N": "11191513111111", "O": "0E11111111110E",
    "P": "1E11111E101010", "Q": "0E11111115120D", "R": "1E11111E141211", "S": "0F10000E01011E", "T": "1F040404040404",
    "U": "1111111111110E", "V": "11111111110A04", "W": "11111115151B11", "X": "11110A040A1111", "Y": "11110A04040404",
    "Z": "1F01020408101F", "0": "0E11131519110E", "1": "040C040404040E", "2": "0E11010204081F", "3": "1E01010E01011E",
    "4": "02060A121F0202", "5": "1F101E0101110E", "6": "0608101E11110E", "7": "1F010204080808", "8": "0E11110E11110E",
    "9": "0E11110F01020C", "_": "0000000000001F", "-": "0000001F000000", ".": "00000000000C0C", " ": "00000000000000",
    "?": "0E110102040004", ":": "00000C000C0000", "/": "01020408102040",
}
FONT = {k: [int(v[i:i + 2], 16) for i in range(0, 14, 2)] for k, v in _FONT_HEX.items()}

GROUPS = [("paper", "论文", "D97706"), ("researcher", "研究者", "7C3AED"),
          ("method", "方法", "1D4ED8"), ("material", "材料", "15803D"), ("task", "任务", "EA580C"), ("metric", "指标", "0E7490"),
          ("dataset", "数据集", "059669"), ("result", "结果", "BE185D"), ("conclusion", "结论", "DC2626")]
GROUP_COLOR = {g[0]: g[2] for g in GROUPS}
COL_W, ROW_H, MARGIN, HEAD = 262, 28, 24, 70


def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def layout(nodes):
    """返回 {node_id: (cx, cy, w)} 以及画布宽高。"""
    total = max(1, len(nodes))
    per_col = max(10, min(16, int(math.ceil(total / 14.0))))
    pos, x, ymax = {}, MARGIN, HEAD + ROW_H
    for t, _, _ in GROUPS:
        group = sorted((n for n in nodes if n["type"] == t), key=lambda n: (sorted(n.get("source_ids") or [""]), n["id"]))
        if not group:
            continue
        for i, n in enumerate(group):
            if i and i % per_col == 0:
                x += COL_W
            label = str(n["id"]).upper()
            w = 12 * min(len(label), 20) + 14
            cx = x + COL_W // 2
            cy = HEAD + ROW_H + (i % per_col) * ROW_H
            pos[n["id"]] = (cx, cy, w)
            ymax = max(ymax, cy)
        x += COL_W
    return pos, max(x + MARGIN, 300), ymax + ROW_H + MARGIN


def _line(buf, W, H, x0, y0, x1, y1, color):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        if 0 <= x0 < W and 0 <= y0 < H:
            i = (y0 * W + x0) * 3
            buf[i:i + 3] = bytes(color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _rect(buf, W, H, x0, y0, x1, y1, color):
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W - 1, x1), min(H - 1, y1)
    row = bytes(color) * (x1 - x0 + 1)
    for y in range(y0, y1 + 1):
        i = (y * W + x0) * 3
        buf[i:i + len(row)] = row


def _text(buf, W, H, x, y, s, color, scale=2):
    for ch in str(s).upper():
        glyph = FONT.get(ch) or FONT[" "]
        for ry, bits in enumerate(glyph):
            for cx in range(5):
                if bits & (1 << (4 - cx)):
                    _rect(buf, W, H, x + cx * scale, y + ry * scale, x + cx * scale + scale - 1, y + ry * scale + scale - 1, color)
        x += 6 * scale
    return x


def render(graph, png_path, svg_path, title=None):
    """graph: graph.json 的 dict。返回 {"png": 相对信息, "svg": ..., "nodes": n, "edges": m}；任何异常交给调用方记录。"""
    nodes, edges = graph.get("nodes") or [], graph.get("edges") or []
    by_id = {n["id"]: n for n in nodes}
    pos, W, H = layout(nodes)
    title = title or "knowledge graph preview"
    S = 2
    buf = bytearray(W * H * 3)
    bg = _hex("FFFFFF")
    _rect(buf, W, H, 0, 0, W - 1, H - 1, bg)
    _text(buf, W, H, MARGIN, 14, title[:80], _hex("111827"))
    _text(buf, W, H, MARGIN, 32, "NODES %d  EDGES %d  (IDS SHOWN; FULL NAMES IN SVG / GRAPH.MD)" % (len(nodes), len(edges)), _hex("6B7280"))
    lx = MARGIN
    for t, zh, c in GROUPS:
        _rect(buf, W, H, lx, 52, lx + 10, 60, _hex(c))
        lx = _text(buf, W, H, lx + 14, 51, t, _hex("374151"))
        lx += 14
    svg = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="Helvetica,Arial,sans-serif">' % (W, H),
           '<rect width="%d" height="%d" fill="#FFFFFF"/>' % (W, H),
           '<text x="%d" y="24" font-size="15" font-weight="bold">%s</text>' % (MARGIN, escape(title)),
           '<text x="%d" y="40" font-size="11" fill="#6B7280">nodes %d, edges %d; cross-source concepts have a black frame</text>'
           % (MARGIN, len(nodes), len(edges))]
    lx = MARGIN
    for t, zh, c in GROUPS:
        svg.append('<rect x="%d" y="50" width="10" height="10" fill="#%s"/>' % (lx, c))
        svg.append('<text x="%d" y="59" font-size="11" fill="#374151">%s %s</text>' % (lx + 14, escape(t), escape(zh)))
        lx += 12 * len(t) + 96
    for e in edges:
        a, b = pos.get(e["from"]), pos.get(e["to"])
        if not a or not b:
            continue
        auto = bool(e.get("auto"))
        color = (205, 205, 205) if auto else (75, 75, 75) if e.get("strength") == "direct" else \
            (140, 140, 140) if e.get("strength") == "same_paragraph" else (196, 150, 60)
        _line(buf, W, H, a[0], a[1], b[0], b[1], color)
        svg.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#%02X%02X%02X" stroke-width="%s" opacity="0.8"/>'
                   % (a[0], a[1], b[0], b[1], color[0], color[1], color[2], "0.6" if auto else "1.1"))
    for n in nodes:
        p = pos.get(n["id"])
        if not p:
            continue
        cx, cy, w = p
        fill = _hex(GROUP_COLOR.get(n["type"], "4B5563"))
        shared = len(n.get("source_ids") or []) >= 2 and n.get("scope") == "concept"
        if shared:
            _rect(buf, W, H, cx - w // 2 - 3, cy - 12, cx + w // 2 + 3, cy + 12, (17, 24, 39))
        _rect(buf, W, H, cx - w // 2, cy - 9, cx + w // 2, cy + 9, fill)
        _text(buf, W, H, cx - w // 2 + 7, cy - 7, str(n["id"]).upper()[:20], (255, 255, 255))
        svg.append('<rect x="%d" y="%d" width="%d" height="18" rx="3" fill="#%s"%s/>'
                   % (cx - w // 2, cy - 9, w, GROUP_COLOR.get(n["type"], "4B5563"), ' stroke="#111827" stroke-width="2.5"' if shared else ""))
        name = str(n.get("name") or n["id"])
        svg.append('<text x="%d" y="%d" font-size="11" fill="#FFFFFF"><title>%s [%s]</title>%s</text>'
                   % (cx - w // 2 + 6, cy + 4, escape(name), escape(n["type"]), escape(name[:26] + ("…" if len(name) > 26 else ""))))
    svg.append("</svg>")

    raw = b"".join(b"\x00" + bytes(buf[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(png_path, "wb") as f:
        f.write(png)
    with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(svg))
    return {"png": os.path.basename(png_path), "svg": os.path.basename(svg_path), "width": W, "height": H,
            "nodes": len(nodes), "edges": len(edges), "note": "缩略预览：PNG 标节点 id，SVG 标完整名称；布局按实体类型分列，不表示坐标含义"}
