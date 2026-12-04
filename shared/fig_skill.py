#!/usr/bin/env python3
"""
fig_skill.py — deterministic, source-bound scientific figure engine.

Design goals
------------
1. The *plan* (JSON) is the single source of truth.  Every node, edge, value
   and legend entry carries a `source` record (file, page, quote) or an
   explicit `inferred: true` flag.  The renderer refuses to invent content.
2. Output is genuinely editable: SVG text stays text with named groups,
   PDF text stays selectable with embedded fonts, and the plan can be edited
   and re-rendered without touching the drawing code.
3. Semantics are drawn, not decorated: activation, inhibition, binding,
   modification, transport, material flow and sequence each have a distinct
   glyph defined once and documented in `references/semantics.md`.
4. Layout is constraint based: layered DAG layout for pathways, explicit
   coordinates for apparatus, obstacle-avoiding orthogonal routing, text
   measured before placement, automatic wrapping and collision checks.
5. Every run produces a machine-readable QC report.  A figure that fails a
   hard check is reported as `partial`, never silently shipped as `ok`.

Usage
-----
  python fig_skill.py build --plan plan.json --out /app/output
  python fig_skill.py check --plan plan.json
  python fig_skill.py icons
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import (Circle, Ellipse, FancyArrowPatch, FancyBboxPatch,
                                Polygon, Rectangle, PathPatch, Wedge)
from matplotlib.path import Path as MPath
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties

MM = 1.0
PT2MM = 25.4 / 72.0
FONT = "Noto Sans CJK JP"          # has full CJK + Latin coverage in the runtime
FONT_FALLBACK = "DejaVu Sans"

PALETTE = {
    "blue": "#0072B2", "orange": "#E69F00", "green": "#009E73",
    "vermillion": "#D55E00", "purple": "#CC79A7", "sky": "#56B4E9",
    "yellow": "#F0E442", "grey": "#666666", "black": "#1A1A1A",
    "light_blue": "#DCEBF5", "light_orange": "#FBEBD0", "light_green": "#D9F0E8",
    "light_purple": "#F4E1EC", "light_grey": "#F2F2F2", "white": "#FFFFFF",
    "membrane": "#F6E7C8", "nucleus": "#E8E4F2", "cytosol": "#F7FAFC",
    "extracellular": "#FFFFFF",
}
SEMANTIC = {
    "activate":   {"color": PALETTE["blue"],       "style": "solid",  "head": "triangle"},
    "inhibit":    {"color": PALETTE["vermillion"], "style": "solid",  "head": "bar"},
    "bind":       {"color": PALETTE["green"],      "style": "solid",  "head": "circle"},
    "modify":     {"color": PALETTE["purple"],     "style": "dashed", "head": "circle_filled"},
    "transport":  {"color": PALETTE["sky"],        "style": "dashed", "head": "open"},
    "flow":       {"color": PALETTE["black"],      "style": "solid",  "head": "triangle"},
    "sequence":   {"color": PALETTE["grey"],       "style": "solid",  "head": "triangle"},
    "signal":     {"color": PALETTE["grey"],       "style": "solid",  "head": "triangle"},
    "contain":    {"color": "#9A9A9A",             "style": "dotted", "head": "none"},
    "feedback":   {"color": PALETTE["orange"],     "style": "solid",  "head": "triangle"},
    "catalyze":   {"color": PALETTE["green"],      "style": "solid",  "head": "open"},
    "express":    {"color": PALETTE["purple"],     "style": "solid",  "head": "triangle"},
}
KIND_FILL = {
    "protein": "light_blue", "gene": "light_orange", "complex": "light_green",
    "cell": "light_green", "material": "light_orange", "device": "light_grey",
    "sample": "light_blue", "step": "white", "phase": "light_blue",
    "concept": "white", "molecule": "light_purple", "ion": "light_grey",
    "data": "white", "note": "yellow", "compartment": "cytosol",
}


# ==========================================================================
# 1. plan loading / validation
# ==========================================================================
def load_plan(path: str | Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    return normalize(plan)


def normalize(plan: dict) -> dict:
    plan.setdefault("schema", "scifig/plan/v1")
    plan.setdefault("kind", "schematic")
    plan.setdefault("canvas", {})
    c = plan["canvas"]
    c.setdefault("width_mm", 180)
    c.setdefault("height_mm", 110)
    c.setdefault("dpi", 600)
    c.setdefault("font_pt", 7)
    c.setdefault("unit", "mm")
    plan.setdefault("style", {})
    plan["style"].setdefault("font", FONT)
    plan["style"].setdefault("edge_width", 0.9)
    for key in ("panels", "regions", "nodes", "edges", "legends", "annotations", "values"):
        plan.setdefault(key, [])
    if not plan["panels"]:
        plan["panels"] = [{"id": "a", "label": "", "title": ""}]
    seen = set()
    for n in plan["nodes"]:
        n.setdefault("id", f"n{len(seen) + 1}")
        if n["id"] in seen:
            raise ValueError(f"duplicate node id: {n['id']}")
        seen.add(n["id"])
        n.setdefault("panel", plan["panels"][0]["id"])
        n.setdefault("kind", "concept")
        n.setdefault("shape", "auto")
    ids = {n["id"] for n in plan["nodes"]}
    for e in plan["edges"]:
        e.setdefault("id", f"e{abs(hash((e.get('from'), e.get('to'), e.get('type')))) % 100000}")
        for end in ("from", "to"):
            if e.get(end) not in ids:
                raise ValueError(f"edge {e['id']} references unknown node {e.get(end)!r}")
        e.setdefault("type", "signal")
    return plan


def source_of(el: dict) -> dict | None:
    s = el.get("source")
    if isinstance(s, list) and s:
        return s[0]
    if isinstance(s, dict) and (s.get("page") or s.get("quote") or s.get("file")):
        return s
    return None


# ==========================================================================
# 2. text measurement and wrapping
# ==========================================================================
@lru_cache(maxsize=20000)
def text_size(text: str, fontsize: float, weight: str = "normal") -> tuple[float, float]:
    """Return (width_mm, height_mm) of a single line, measured with the real font."""
    if not text:
        return (0.0, fontsize * PT2MM)
    prop = FontProperties(family=FONT, size=fontsize, weight=weight)
    try:
        tp = TextPath((0, 0), text, prop=prop)
        bb = tp.get_extents()
        return (bb.width * PT2MM, max(bb.height, fontsize * 0.72) * PT2MM)
    except Exception:
        # conservative fallback: 0.62 em per ASCII char, 1 em per CJK char
        w = sum(1.0 if ord(ch) > 0x2E80 else 0.62 for ch in text) * fontsize * PT2MM
        return (w, fontsize * 1.2 * PT2MM)


def is_cjk(ch: str) -> bool:
    return ord(ch) > 0x2E80


def wrap_text(text: str, max_w: float, fontsize: float, weight: str = "normal") -> list[str]:
    """Greedy wrap that breaks anywhere for CJK and at spaces/hyphens for Latin."""
    if not text:
        return [""]
    lines: list[str] = []
    cur = ""
    for ch in text:
        cand = cur + ch
        if text_size(cand, fontsize, weight)[0] <= max_w or not cur:
            cur = cand
            continue
        if ch == " " and not is_cjk(ch):
            lines.append(cur.rstrip())
            cur = ""
            continue
        # try to break at the last space for latin words
        if not is_cjk(ch) and " " in cur:
            head, tail = cur.rsplit(" ", 1)
            lines.append(head)
            cur = tail + ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines or [""]


# ==========================================================================
# 3. geometry helpers
# ==========================================================================
@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def x2(self) -> float:
        return self.x + self.w

    @property
    def y2(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def inflated(self, d: float) -> "Rect":
        return Rect(self.x - d, self.y - d, self.w + 2 * d, self.h + 2 * d)

    def intersects(self, o: "Rect", tol: float = 0.0) -> bool:
        return not (self.x2 <= o.x + tol or o.x2 <= self.x + tol or
                    self.y2 <= o.y + tol or o.y2 <= self.y + tol)

    def contains_point(self, x: float, y: float, tol: float = 0.0) -> bool:
        return self.x - tol <= x <= self.x2 + tol and self.y - tol <= y <= self.y2 + tol

    def as_list(self) -> list[float]:
        return [round(self.x, 2), round(self.y, 2), round(self.w, 2), round(self.h, 2)]


def segment_rect_hit(p0, p1, r: Rect, pad: float = 0.0) -> bool:
    """True if segment p0-p1 crosses rect (Liang-Barsky)."""
    x0, y0 = p0
    dx, dy = p1[0] - x0, p1[1] - y0
    xmin, xmax = r.x - pad, r.x2 + pad
    ymin, ymax = r.y - pad, r.y2 + pad
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


def polyline_hits_rect(pts: list[tuple[float, float]], r: Rect, pad: float = 0.0) -> bool:
    return any(segment_rect_hit(pts[i], pts[i + 1], r, pad) for i in range(len(pts) - 1))


def simplify(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out = []
    for p in pts:
        if out and abs(p[0] - out[-1][0]) < 1e-6 and abs(p[1] - out[-1][1]) < 1e-6:
            continue
        out.append(p)
    changed = True
    while changed and len(out) > 2:
        changed = False
        for i in range(1, len(out) - 1):
            a, b, c = out[i - 1], out[i], out[i + 1]
            if (abs(a[0] - b[0]) < 1e-6 and abs(b[0] - c[0]) < 1e-6) or \
               (abs(a[1] - b[1]) < 1e-6 and abs(b[1] - c[1]) < 1e-6):
                out.pop(i)
                changed = True
                break
    return out


# ==========================================================================
# 4. layout
# ==========================================================================
@dataclass
class NodeBox:
    node: dict
    rect: Rect
    lines: list[str]
    sub_lines: list[str]
    fontsize: float



def legend_entries(plan: dict) -> list[dict]:
    """Explicit legend items plus one auto entry per semantic edge type."""
    entries = []
    for lg in plan.get("legends", []):
        entries.extend(lg.get("items", []))
    used = sorted({e.get("type", "signal") for e in plan.get("edges", [])} - {"contain"})
    for t in used:
        sem = SEMANTIC.get(t, SEMANTIC["signal"])
        entries.append({"channel": "edge", "label": t, "semantic": t,
                        "color": sem["color"], "style": sem["style"], "head": sem["head"]})
    return entries


def legend_geometry(plan: dict, width: float, fs: float) -> tuple[int, int, float]:
    entries = legend_entries(plan)
    fs2 = fs * 0.82
    lh = fs2 * 1.5 * PT2MM
    ncol = max(1, min(4, int(width / 42)))
    rows = math.ceil(len(entries) / ncol) if entries else 0
    return len(entries), ncol, rows * lh + 4

def panel_boxes(plan: dict, bottom_reserve: float = 0.0) -> dict[str, Rect]:
    W, H = plan["canvas"]["width_mm"], plan["canvas"]["height_mm"]
    panels = plan["panels"]
    margin = 4.0
    gap = 5.0
    arrangement = plan.get("panel_arrangement", "column")
    weights = [max(0.35, float(p.get("weight", 1))) for p in panels]
    if arrangement == "row" and len(panels) > 1:
        total_w = W - 2 * margin - gap * (len(panels) - 1)
        out, x = {}, margin
        for p, wt in zip(panels, weights):
            w = total_w * wt / sum(weights)
            out[p["id"]] = Rect(x, margin, w, H - 2 * margin)
            x += w + gap
        return out
    total_h = H - 2 * margin - bottom_reserve - gap * (len(panels) - 1)
    out, y = {}, H - margin
    for p, wt in zip(panels, weights):
        h = total_h * wt / sum(weights)
        out[p["id"]] = Rect(margin, y - h, W - 2 * margin, h)
        y -= h + gap
    return out


def measure_nodes(plan: dict) -> dict[str, NodeBox]:
    fs = float(plan["canvas"]["font_pt"])
    out = {}
    for n in plan["nodes"]:
        if n.get("kind") == "region" or n.get("shape") == "region":
            continue
        max_w = float(n.get("max_width_mm", 40))
        label = str(n.get("label", ""))
        sub = str(n.get("sub", ""))
        lines = wrap_text(label, max_w - 4.2, fs, n.get("weight", "normal"))
        sub_lines = wrap_text(sub, max_w - 4.2, fs * 0.85) if sub else []
        w = max([text_size(l, fs, n.get("weight", "normal"))[0] for l in lines] +
                [text_size(l, fs * 0.85)[0] for l in sub_lines] + [8.0]) + 4.2
        w = min(max(w, float(n.get("min_width_mm", 12))), max_w)
        lh = fs * 1.28 * PT2MM
        h = len(lines) * lh + len(sub_lines) * lh * 0.9 + 4.0
        h = max(h, float(n.get("min_height_mm", 8)))
        out[n["id"]] = NodeBox(n, Rect(0, 0, w, h), lines, sub_lines, fs)
    return out


def _ranks(plan: dict) -> dict[str, int]:
    nodes = [n for n in plan["nodes"] if n.get("shape") != "region"]
    ids = [n["id"] for n in nodes]
    edges = [e for e in plan["edges"]
             if not e.get("feedback") and e.get("type") not in ("contain",)]
    succ = {i: [] for i in ids}
    indeg = {i: 0 for i in ids}
    for e in edges:
        if e["from"] in succ and e["to"] in succ:
            succ[e["from"]].append(e["to"])
            indeg[e["to"]] += 1
    # Kahn with longest-path rank; nodes left in a cycle get rank 0
    rank = {i: 0 for i in ids}
    q = [i for i in ids if indeg[i] == 0]
    seen = 0
    while q:
        u = q.pop(0)
        seen += 1
        for v in succ[u]:
            rank[v] = max(rank[v], rank[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    if seen < len(ids):
        for i in ids:
            if indeg[i] > 0:
                rank[i] = max(rank.values()) if rank else 0
    # explicit level wins
    for n in nodes:
        if n.get("level") is not None:
            rank[n["id"]] = int(n["level"])
    return rank


def resolve_overlaps(items: list[Rect], bounds: Rect, plan: dict,
                     gap: float = 1.0, iterations: int = 80) -> None:
    """In-place minimal separation of explicitly placed boxes.

    The author keeps the intended topology; only the smallest axis is nudged.
    Coordinates are written back to the plan so the exported plan matches the
    rendered geometry exactly (important for reproducibility).
    """
    for _ in range(iterations):
        moved = False
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if not a.intersects(b, tol=0.0):
                    continue
                ox = min(a.x2, b.x2) - max(a.x, b.x) + gap
                oy = min(a.y2, b.y2) - max(a.y, b.y) + gap
                if ox <= oy:
                    push = ox / 2 + 0.05
                    if a.cx <= b.cx:
                        a.x -= push; b.x += push
                    else:
                        a.x += push; b.x -= push
                else:
                    push = oy / 2 + 0.05
                    if a.cy <= b.cy:
                        a.y -= push; b.y += push
                    else:
                        a.y += push; b.y -= push
                for r in (a, b):
                    r.x = min(max(r.x, bounds.x), bounds.x2 - r.w)
                    r.y = min(max(r.y, bounds.y), bounds.y2 - r.h)
                moved = True
        if not moved:
            break
    # write the resolved centres back to the plan (0..1 panel coordinates)
    return None


def layout(plan: dict, boxes: dict[str, NodeBox],
           bottom_reserve: float = 0.0) -> tuple[dict[str, Rect], dict[str, Rect]]:
    """Return (node rects, panel rects) in mm canvas coordinates."""
    prects = panel_boxes(plan, bottom_reserve)
    rects: dict[str, Rect] = {}
    manual = any(n.get("x") is not None for n in plan["nodes"] if n.get("shape") != "region")
    orient = plan.get("flow", "TB")

    for p in plan["panels"]:
        pid = p["id"]
        pr = prects[pid]
        inner = Rect(pr.x + 2, pr.y + 2, pr.w - 4, pr.h - 4)
        if p.get("label"):
            inner = Rect(inner.x, inner.y, inner.w, inner.h - 5)
        pnodes = [b for b in boxes.values() if b.node.get("panel", pid) == pid]
        if not pnodes:
            continue
        if manual:
            # explicit 0..1 coordinates; nodes without coords are gridded below the rest
            for i, b in enumerate(pnodes):
                n = b.node
                if n.get("x") is None:
                    n["x"] = 0.5
                    n["y"] = 0.12 + 0.1 * i
                cx = inner.x + float(n["x"]) * inner.w
                cy = inner.y + float(n["y"]) * inner.h
                b.rect = Rect(cx - b.rect.w / 2, cy - b.rect.h / 2, b.rect.w, b.rect.h)
            resolve_overlaps([b.rect for b in pnodes], inner, plan)
            for b in pnodes:
                n = b.node
                n["x"] = round((b.rect.cx - inner.x) / inner.w, 4)
                n["y"] = round((b.rect.cy - inner.y) / inner.h, 4)
                rects[n["id"]] = b.rect
            continue

        # --- layered DAG layout -------------------------------------------
        ranks = _ranks({"nodes": [b.node for b in pnodes], "edges": plan["edges"]})
        by_rank: dict[int, list[NodeBox]] = {}
        for b in pnodes:
            by_rank.setdefault(ranks.get(b.node["id"], 0), []).append(b)
        rk = sorted(by_rank)
        # barycenter ordering, two sweeps
        pos = {b.node["id"]: i for i, b in enumerate(pnodes)}
        for _ in range(2):
            for r in rk[1:]:
                preds = {}
                for e in plan["edges"]:
                    if e["to"] in [b.node["id"] for b in by_rank[r]]:
                        preds.setdefault(e["to"], []).append(e["from"])
                by_rank[r].sort(key=lambda b: sum(pos.get(p, 0) for p in preds.get(b.node["id"], []))
                                or 0)
                for i, b in enumerate(by_rank[r]):
                    pos[b.node["id"]] = i
        if orient == "LR":
            col_w = max(max(b.rect.w for b in by_rank[r]) for r in rk)
            gapx = max(10.0, min(18.0, (inner.w - len(rk) * col_w) / max(1, len(rk) - 1)))
            for r in rk:
                col = by_rank[r]
                total_h = sum(b.rect.h for b in col) + 3 * (len(col) - 1)
                y = inner.cy + total_h / 2
                for b in col:
                    x = inner.x + r * (col_w + gapx)
                    b.rect = Rect(x, y - b.rect.h, b.rect.w, b.rect.h)
                    y -= b.rect.h + 3
        else:
            row_h = max(max(b.rect.h for b in by_rank[r]) for r in rk)
            gapy = max(7.0, min(14.0, (inner.h - len(rk) * row_h) / max(1, len(rk) - 1)))
            for i, r in enumerate(rk):
                row = by_rank[r]
                total_w = sum(b.rect.w for b in row) + 4 * (len(row) - 1)
                x = inner.cx - total_w / 2
                y = inner.y2 - 3 - i * (row_h + gapy)
                for b in row:
                    b.rect = Rect(x, y - b.rect.h, b.rect.w, b.rect.h)
                    x += b.rect.w + 4
        for b in pnodes:
            rects[b.node["id"]] = b.rect
    return rects, prects


# ==========================================================================
# 5. routing
# ==========================================================================
def ports(a: Rect, b: Rect) -> tuple[tuple[float, float], tuple[float, float]]:
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if abs(dx) >= abs(dy):
        if dx >= 0:
            return (a.x2, a.cy), (b.x, b.cy)
        return (a.x, a.cy), (b.x2, b.cy)
    if dy >= 0:
        return (a.cx, a.y2), (b.cx, b.y)
    return (a.cx, a.y), (b.cx, b.y2)


def orthogonal_route(p0, p1, obstacles: list[Rect], bounds: Rect, step: float = 2.0) -> list:
    """Grid A* with a bend penalty; keeps labels clear of boxes."""
    nx = max(2, int(bounds.w / step))
    ny = max(2, int(bounds.h / step))

    def snap(p):
        return (min(nx - 1, max(0, int((p[0] - bounds.x) / step))),
                min(ny - 1, max(0, int((p[1] - bounds.y) / step))))

    def free(c):
        x = bounds.x + c[0] * step
        y = bounds.y + c[1] * step
        return not any(r.contains_point(x, y, 1.4) for r in obstacles)

    s, g = snap(p0), snap(p1)

    def nearest_free(c, ref):
        for rad in (1, 2, 3, 5, 8, 12):
            cands = [(c[0] + i, c[1] + j)
                     for i in range(-rad, rad + 1) for j in range(-rad, rad + 1)]
            cands = [q for q in cands if 0 <= q[0] < nx and 0 <= q[1] < ny and free(q)]
            if cands:
                return min(cands, key=lambda q: abs(q[0] - ref[0]) + abs(q[1] - ref[1]))
        return c

    if not free(s):
        s = nearest_free(s, g)
    if not free(g):
        g = nearest_free(g, s)
    import heapq
    start = (s[0], s[1], 0)
    pq = [(0, 0, start)]   # (f = g + h, g, state)
    best = {start: 0}
    parent = {}
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    found = None
    while pq:
        _, cost, cur = heapq.heappop(pq)
        if cur[:2] == g:
            found = cur
            break
        if cost > best.get(cur, 1e9):
            continue
        for di, (dx, dy) in enumerate(dirs):
            nb = (cur[0] + dx, cur[1] + dy, di)
            if not (0 <= nb[0] < nx and 0 <= nb[1] < ny) or not free(nb):
                continue
            ncost = cost + 1 + (3 if cur[2] and di != cur[2] else 0)
            if ncost < best.get(nb, 1e9):
                best[nb] = ncost
                parent[nb] = cur
                h = abs(nb[0] - g[0]) + abs(nb[1] - g[1])
                heapq.heappush(pq, (ncost + h, ncost, nb))
    if not found:
        # last resort: route around the outside of the obstacle cloud
        left = min((r.x for r in obstacles), default=bounds.x) - 2
        right = max((r.x2 for r in obstacles), default=bounds.x2) + 2
        xd = left if abs(p0[0] - left) + abs(p1[0] - left) < abs(p0[0] - right) + abs(p1[0] - right) else right
        return [p0, (xd, p0[1]), (xd, p1[1]), p1]
    cells = []
    c = found
    while c in parent:
        cells.append(c)
        c = parent[c]
    cells.append(start)
    cells.reverse()
    pts = [(bounds.x + c[0] * step, bounds.y + c[1] * step) for c in cells]
    if len(pts) < 2:
        return [p0, p1]
    pts[0], pts[-1] = p0, p1
    return simplify(pts)


# ==========================================================================
# 6. glyph drawing
# ==========================================================================
def _fit_text(ax, cx, cy, lines, fontsize, color="#1A1A1A", weight="normal",
              line_gap=1.28, style="normal"):
    lh = fontsize * line_gap * PT2MM
    y = cy + (len(lines) - 1) * lh / 2
    for line in lines:
        ax.text(cx, y, line, ha="center", va="center", fontsize=fontsize,
                color=color, family=FONT, weight=weight, style=style, zorder=5)
        y -= lh


def draw_node(ax, box: NodeBox):
    n, r = box.node, box.rect
    shape = n.get("shape", "auto")
    if shape == "auto":
        shape = {"protein": "round", "gene": "rect", "complex": "round",
                 "cell": "ellipse", "material": "hexagon", "device": "rect",
                 "sample": "vial", "step": "round", "phase": "chevron",
                 "molecule": "hexagon", "ion": "circle", "data": "document",
                 "concept": "round", "note": "note", "region": "rect"}.get(n["kind"], "round")
    fill_key = n.get("fill", KIND_FILL.get(n["kind"], "white"))
    fill = PALETTE.get(fill_key, fill_key)
    stroke = n.get("stroke", "#333333")
    lw = float(n.get("linewidth", 0.9))
    alpha = float(n.get("alpha", 1.0))
    common = dict(facecolor=fill, edgecolor=stroke, linewidth=lw, zorder=3, alpha=alpha)
    gid = f"node_{n['id']}"
    if shape == "rect":
        p = Rectangle((r.x, r.y), r.w, r.h, **common)
    elif shape in ("round", "stadium"):
        rad = r.h / 2 if shape == "stadium" else min(2.2, r.h / 3)
        p = FancyBboxPatch((r.x, r.y), r.w, r.h,
                           boxstyle=f"round,pad=0,rounding_size={rad}", **common)
    elif shape == "ellipse":
        p = Ellipse((r.cx, r.cy), r.w, r.h, **common)
    elif shape == "circle":
        p = Circle((r.cx, r.cy), min(r.w, r.h) / 2, **common)
    elif shape == "diamond":
        p = Polygon([(r.cx, r.y2), (r.x2, r.cy), (r.cx, r.y), (r.x, r.cy)], closed=True, **common)
    elif shape == "hexagon":
        k = r.h * 0.28
        p = Polygon([(r.x + k, r.y), (r.x2 - k, r.y), (r.x2, r.cy),
                     (r.x2 - k, r.y2), (r.x + k, r.y2), (r.x, r.cy)], closed=True, **common)
    elif shape == "document":
        p = Polygon([(r.x, r.y), (r.x2, r.y), (r.x2, r.y2 - 2), (r.x2 - 2, r.y2),
                     (r.x, r.y2)], closed=True, **common)
    elif shape == "note":
        p = Polygon([(r.x, r.y), (r.x2 - 3, r.y), (r.x2, r.y + 3), (r.x2, r.y2),
                     (r.x, r.y2)], closed=True, **common)
    elif shape == "chevron":
        k = min(4.0, r.w * 0.14)
        p = Polygon([(r.x, r.y), (r.x + k, r.cy), (r.x, r.y2), (r.x2, r.y2),
                     (r.x2, r.y)], closed=True, **common)
    elif shape == "vial":
        p = FancyBboxPatch((r.x + r.w * 0.25, r.y), r.w * 0.5, r.h,
                           boxstyle="round,pad=0,rounding_size=1.2", **common)
    elif shape == "cylinder":
        p = FancyBboxPatch((r.x, r.y), r.w, r.h, boxstyle="round,pad=0,rounding_size=1.4", **common)
        ax.add_patch(p)
        ax.add_patch(Ellipse((r.cx, r.y2 - 1.2), r.w, 2.4, facecolor="white",
                             edgecolor=stroke, linewidth=lw, zorder=4, alpha=0.35))
        p = None
    elif shape == "transmembrane":
        p = FancyBboxPatch((r.x, r.y), r.w, r.h,
                           boxstyle="round,pad=0,rounding_size=1.6", **common)
        ax.add_patch(p)
        for yy in (r.y, r.y2):
            ax.plot([r.x + 1, r.x2 - 1], [yy, yy], color=stroke, lw=max(1.2, lw * 1.4),
                    zorder=4, solid_capstyle="round")
        p = None
    elif shape == "membrane":
        p = Rectangle((r.x, r.y), r.w, r.h, facecolor=PALETTE["membrane"],
                      edgecolor=stroke, linewidth=lw, zorder=2, alpha=alpha)
    else:
        p = FancyBboxPatch((r.x, r.y), r.w, r.h, boxstyle="round,pad=0,rounding_size=1.6",
                           **common)
    if p is not None:
        p.set_gid(gid)
        ax.add_patch(p)

    # icons for apparatus components: a small pictogram above the label
    icon = n.get("icon")
    if icon:
        icon_cy = r.cy + r.h * 0.18
        draw_icon(ax, icon, r.cx, icon_cy, min(r.w * 0.42, r.h * 0.34), stroke, gid)
        _fit_text(ax, r.cx, r.y + 0.3 + len(box.lines) * box.fontsize * 0.64 * PT2MM,
                  box.lines, box.fontsize, n.get("text_color", "#1A1A1A"))
        return

    tx, ty = r.cx, r.cy
    if box.sub_lines:
        total = (len(box.lines) * 1.28 + len(box.sub_lines) * 0.9) * box.fontsize * PT2MM
        ty = r.cy + total / 2 - len(box.lines) * box.fontsize * 1.28 * PT2MM / 2
    tx = r.cx
    object.__setattr__(box, "text_anchor", (tx, ty))
    _fit_text(ax, tx, ty, box.lines, box.fontsize, n.get("text_color", "#1A1A1A"),
              n.get("weight", "normal"), style=("italic" if n.get("italic") else "normal"))
    if box.sub_lines:
        _fit_text(ax, r.cx, r.y + 2.0 + len(box.sub_lines) * box.fontsize * 0.45 * PT2MM,
                  box.sub_lines, box.fontsize * 0.85, "#555555")


def draw_icon(ax, icon: str, cx: float, cy: float, s: float, color: str, gid: str):
    """Reusable line-art components (mm). s is the half-size."""
    lw = 0.9
    kw = dict(edgecolor=color, facecolor="white", linewidth=lw, zorder=4)
    if icon == "pump":
        ax.add_patch(Circle((cx, cy), s, **kw))
        ax.add_patch(Polygon([(cx - s * .45, cy + s * .4), (cx - s * .45, cy - s * .4),
                              (cx + s * .45, cy + s * .1)], closed=True,
                             facecolor=color, edgecolor=color, zorder=5))
    elif icon == "valve":
        ax.add_patch(Polygon([(cx - s, cy - s * .6), (cx, cy), (cx - s, cy + s * .6)],
                             closed=True, **kw))
        ax.add_patch(Polygon([(cx + s, cy - s * .6), (cx, cy), (cx + s, cy + s * .6)],
                             closed=True, **kw))
    elif icon == "flask":
        ax.add_patch(Polygon([(cx - s * .35, cy + s), (cx + s * .35, cy + s),
                              (cx + s * .35, cy), (cx + s * .8, cy - s),
                              (cx - s * .8, cy - s), (cx - s * .35, cy)],
                             closed=True, **kw))
    elif icon == "furnace":
        ax.add_patch(Rectangle((cx - s, cy - s * .8), 2 * s, 1.6 * s, **kw))
        for i in (-1, 0, 1):
            ax.plot([cx + i * s * .45, cx + i * s * .45], [cy - s * .5, cy + s * .5],
                    color=color, lw=lw, zorder=5)
    elif icon == "reactor":
        ax.add_patch(FancyBboxPatch((cx - s * .7, cy - s), 1.4 * s, 2 * s,
                                    boxstyle="round,pad=0,rounding_size=2", **kw))
    elif icon == "sensor":
        ax.add_patch(Circle((cx, cy), s * .55, **kw))
        ax.plot([cx, cx], [cy + s * .55, cy + s], color=color, lw=lw, zorder=5)
        ax.plot([cx - s * .3, cx + s * .3], [cy + s, cy + s], color=color, lw=lw, zorder=5)
    elif icon == "balance":
        ax.plot([cx, cx], [cy - s, cy + s * .7], color=color, lw=lw, zorder=5)
        ax.plot([cx - s * .8, cx + s * .8], [cy + s * .5, cy + s * .5], color=color, lw=lw, zorder=5)
    elif icon == "computer":
        ax.add_patch(Rectangle((cx - s, cy - s * .5), 2 * s, 1.3 * s, **kw))
        ax.plot([cx - s * .8, cx + s * .8], [cy - s * .7, cy - s * .7], color=color, lw=lw)
    elif icon == "cell":
        ax.add_patch(Ellipse((cx, cy), 2 * s, 1.5 * s, **kw))
    elif icon == "molecule":
        for dx, dy in ((-.5, .3), (.3, .45), (.1, -.45)):
            ax.add_patch(Circle((cx + dx * s, cy + dy * s), s * .22, **kw))


def point_along(pts: list[tuple[float, float]], frac: float) -> tuple[float, float]:
    segs = [(math.dist(pts[i], pts[i + 1]), pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(s[0] for s in segs) or 1.0
    target = total * frac
    for length, a, b in segs:
        if target <= length:
            t = target / (length or 1.0)
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        target -= length
    return pts[-1]


def route_best(a: Rect, b: Rect, obstacles: list[Rect], bounds: Rect) -> list:
    """Try the four side combinations and keep the shortest legal orthogonal path."""
    cand = [
        ((a.x2, a.cy), (b.x, b.cy)),
        ((a.x, a.cy), (b.x2, b.cy)),
        ((a.cx, a.y2), (b.cx, b.y)),
        ((a.cx, a.y), (b.cx, b.y2)),
        ((a.x2, a.cy), (b.cx, b.y)),
        ((a.cx, a.y2), (b.x, b.cy)),
    ]
    others = [r for r in obstacles
              if not (r.contains_point(a.cx, a.cy) or r.contains_point(b.cx, b.cy))]
    best, best_len = None, 1e9
    for p0, p1 in cand:
        pts = orthogonal_route(p0, p1, others, bounds, step=2.0)
        length = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        if length < best_len and len(pts) >= 2:
            best, best_len = pts, length
        if len(pts) == 2:
            break
    return best or [(a.cx, a.cy), (b.cx, b.cy)]


def draw_edge(ax, e: dict, a: Rect, b: Rect, obstacles: list[Rect], bounds: Rect,
              panel_rect: Rect, fs: float):
    sem = SEMANTIC.get(e.get("type"), SEMANTIC["signal"])
    color = e.get("color", sem["color"])
    ls = {"solid": "-", "dashed": (0, (4, 2)), "dotted": (0, (1, 2))}[e.get("style", sem["style"])]
    lw = float(e.get("linewidth", 1.0))
    route = e.get("route", "orthogonal" if e.get("type") in ("flow", "sequence") else "curve")

    if e.get("from") == e.get("to"):
        p0 = (a.x2, a.cy)
        pts = [p0, (a.x2 + 5, a.cy + 5), (a.cx, a.y2 + 5), (a.cx, a.y2)]
    else:
        p0, p1 = ports(a, b)
        if route == "orthogonal":
            pts = route_best(a, b, obstacles, panel_rect)
        elif route == "straight":
            pts = [p0, p1]
        else:
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            norm = math.hypot(dx, dy) or 1
            bend = float(e.get("bend", 0.18)) * norm
            pts = [p0, (mx - dy / norm * bend, my + dx / norm * bend), p1]
            if any(polyline_hits_rect(pts, r, pad=0.4) for r in obstacles):
                pts = orthogonal_route(p0, p1, obstacles, panel_rect, step=1.6)
    xs, ys = zip(*pts)
    line = ax.plot(xs, ys, color=color, lw=lw, linestyle=ls, zorder=2,
                   solid_capstyle="round", solid_joinstyle="round",
                   dash_capstyle="round")[0]
    line.set_gid(f"edge_{e['id']}")

    head = e.get("head", sem["head"])
    end, prev = pts[-1], pts[-2]
    ang = math.atan2(end[1] - prev[1], end[0] - prev[0])
    if head == "triangle":
        L, Wd = 2.4, 0.85
        tri = [(end[0], end[1]),
               (end[0] - L * math.cos(ang) + Wd * math.sin(ang),
                end[1] - L * math.sin(ang) - Wd * math.cos(ang)),
               (end[0] - L * math.cos(ang) - Wd * math.sin(ang),
                end[1] - L * math.sin(ang) + Wd * math.cos(ang))]
        patch = Polygon(tri, closed=True, facecolor=color, edgecolor=color, lw=0.4, zorder=3)
        patch.set_gid(f"head_{e['id']}")
        ax.add_patch(patch)
    elif head == "open":
        L, Wd = 2.3, 0.8
        for s in (1, -1):
            ax.plot([end[0], end[0] - L * math.cos(ang) + s * Wd * math.sin(ang)],
                    [end[1], end[1] - L * math.sin(ang) - s * Wd * math.cos(ang)],
                    color=color, lw=lw, zorder=3)
    elif head == "bar":
        L = 1.6
        bar = ax.plot([end[0] - L * math.sin(ang), end[0] + L * math.sin(ang)],
                      [end[1] + L * math.cos(ang), end[1] - L * math.cos(ang)],
                      color=color, lw=max(1.6, lw * 1.8), zorder=4,
                      solid_capstyle="round")[0]
        bar.set_gid(f"head_{e['id']}")
    elif head in ("circle", "circle_filled"):
        rad = 0.9
        hx, hy = end[0] - rad * math.cos(ang), end[1] - rad * math.sin(ang)
        dot = Circle((hx, hy), rad,
                     facecolor=(color if head == "circle_filled" else "white"),
                     edgecolor=color, lw=lw, zorder=4)
        dot.set_gid(f"head_{e['id']}")
        ax.add_patch(dot)
        if head == "circle_filled" and e.get("label"):
            ax.text(hx, hy, e["label"], fontsize=fs * 0.62, color="white", ha="center",
                    va="center", family=FONT, weight="bold", zorder=6)

    if e.get("label") and not (head == "circle_filled" and len(str(e["label"])) <= 2):
        mid = point_along(pts, 0.38)
        ax.text(mid[0], mid[1], e["label"], fontsize=fs * 0.78, color=color,
                ha="center", va="center", family=FONT, zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92)
                ).set_gid(f"elabel_{e['id']}")
    return pts


# ==========================================================================
# 7. legend, regions, annotations
# ==========================================================================
def draw_ga_bands(ax, plan: dict, prects: dict[str, Rect], fs: float, top: float, bottom: float):
    """Four-beat reading bands for a graphical abstract."""
    pr = prects[plan["panels"][0]["id"]]
    bands = ["PROBLEM", "METHOD", "RESULT", "CONCLUSION"]
    fills = [PALETTE["light_grey"], PALETTE["light_blue"], PALETTE["light_orange"], PALETTE["light_green"]]
    w = pr.w / 4
    for i, name in enumerate(bands):
        x = pr.x + i * w
        ax.add_patch(Rectangle((x + 0.6, bottom), w - 1.2, top - bottom,
                               facecolor=fills[i], edgecolor="white", lw=1.2, zorder=0.5,
                               alpha=0.85))
        ax.add_patch(Circle((x + 5, top - 4.5), 2.8, facecolor="white",
                            edgecolor="#666666", lw=0.8, zorder=1))
        ax.text(x + 5, top - 4.5, str(i + 1), ha="center", va="center", fontsize=fs * 1.1,
                weight="bold", family=FONT, zorder=2)
        ax.text(x + 9, top - 4.5, name, ha="left", va="center", fontsize=fs * 0.85,
                color="#555555", family=FONT, zorder=2)
    if plan.get("title"):
        ax.text(pr.x + 1, pr.y2 + 0.6, plan["title"], ha="left", va="bottom",
                fontsize=fs * 1.5, weight="bold", family=FONT, zorder=6)
    concl = (plan.get("beats") or {}).get("conclusion", {})
    labels = {str(n.get("label", "")).strip().lower() for n in plan.get("nodes", [])}
    if isinstance(concl, dict) and concl.get("text") and concl["text"].strip().lower() not in labels:
        ax.text(pr.x + 1, bottom - 4.8, "Take-home: " + concl["text"], ha="left", va="bottom",
                fontsize=fs * 0.95, style="italic", color="#333333", family=FONT, zorder=6,
                wrap=True)


def draw_regions(ax, plan: dict, prects: dict[str, Rect], fs: float):
    for reg in plan["regions"]:
        pr = prects.get(reg.get("panel", plan["panels"][0]["id"]))
        if not pr:
            continue
        x, y, w, h = reg.get("rect", [0.02, 0.02, 0.96, 0.96])
        r = Rect(pr.x + x * pr.w, pr.y + y * pr.h, w * pr.w, h * pr.h)
        style = reg.get("style", {})
        fill = PALETTE.get(style.get("fill", "cytosol"), style.get("fill", "#F7FAFC"))
        box = FancyBboxPatch((r.x, r.y), r.w, r.h,
                             boxstyle="round,pad=0,rounding_size=2.5",
                             facecolor=fill, edgecolor=style.get("stroke", "#B8C4CE"),
                             linewidth=style.get("linewidth", 0.7),
                             linestyle=style.get("linestyle", "-"),
                             alpha=style.get("alpha", 0.75), zorder=1)
        box.set_gid(f"region_{reg['id']}")
        ax.add_patch(box)
        if reg.get("label"):
            ax.text(r.x + 1.5, r.y2 - 1.2, reg["label"], fontsize=fs * 0.9,
                    color=style.get("label_color", "#4A5A68"), ha="left", va="top",
                    family=FONT, style="italic", zorder=2).set_gid(f"region_label_{reg['id']}")
    # membrane as a band with two lines
    for mem in plan.get("membranes", []):
        pr = prects.get(mem.get("panel", plan["panels"][0]["id"]))
        if not pr:
            continue
        x, y, w, h = mem.get("rect", [0, 0.48, 1, 0.04])
        r = Rect(pr.x + x * pr.w, pr.y + y * pr.h, w * pr.w, h * pr.h)
        ax.add_patch(Rectangle((r.x, r.y), r.w, r.h, facecolor=PALETTE["membrane"],
                               edgecolor="none", alpha=0.8, zorder=1))
        for yy in (r.y, r.y2):
            ax.plot([r.x, r.x2], [yy, yy], color="#8A6D3B", lw=0.8, zorder=2)


def draw_legend(ax, plan: dict, rect: Rect, fs: float):
    entries = legend_entries(plan)
    if not entries:
        return
    fs2 = fs * 0.82
    lh = fs2 * 1.5 * PT2MM
    ncol = max(1, min(4, int(rect.w / 42)))
    rows = math.ceil(len(entries) / ncol)
    ax.add_patch(FancyBboxPatch((rect.x, rect.y), rect.w, rect.h,
                                boxstyle="round,pad=0,rounding_size=1.2",
                                facecolor="white", edgecolor="#DDDDDD", lw=0.6, zorder=7))
    for i, en in enumerate(entries):
        col, row = i // rows, i % rows
        x = rect.x + 2 + col * (rect.w / ncol)
        y = rect.y + rect.h - 2.4 - row * lh
        if en.get("semantic"):
            sem = SEMANTIC[en["semantic"]]
            ax.plot([x, x + 6], [y, y], color=sem["color"], lw=1.1,
                    linestyle={"solid": "-", "dashed": (0, (3, 1.6)), "dotted": (0, (1, 1.6))}[sem["style"]],
                    zorder=8)
            if sem["head"] == "bar":
                ax.plot([x + 6, x + 6], [y - 1, y + 1], color=sem["color"], lw=1.8, zorder=8)
            elif sem["head"] in ("triangle", "open"):
                ax.plot([x + 6, x + 4.6], [y, y + 0.7], color=sem["color"], lw=1.0, zorder=8)
                ax.plot([x + 6, x + 4.6], [y, y - 0.7], color=sem["color"], lw=1.0, zorder=8)
            elif sem["head"] in ("circle", "circle_filled"):
                ax.add_patch(Circle((x + 6, y), 0.7,
                                    facecolor=("white" if sem["head"] == "circle" else sem["color"]),
                                    edgecolor=sem["color"], lw=1.0, zorder=8))
            ax.text(x + 7.8, y, en.get("label", ""), fontsize=fs2, va="center",
                    family=FONT, color="#333333", zorder=8)
        else:
            ax.add_patch(Rectangle((x, y - 1.4), 3.2, 2.8,
                                   facecolor=en.get("color", "#CCCCCC"),
                                   edgecolor="#555555", lw=0.5, zorder=8))
            ax.text(x + 4.4, y, en.get("label", ""), fontsize=fs2, va="center",
                    family=FONT, color="#333333", zorder=8)


def draw_annotations(ax, plan: dict, rects: dict[str, Rect], prects: dict[str, Rect], fs: float):
    for i, an in enumerate(plan["annotations"]):
        pr = prects.get(an.get("panel", plan["panels"][0]["id"]), Rect(0, 0, 1, 1))
        x = pr.x + float(an.get("x", 0.5)) * pr.w
        y = pr.y + float(an.get("y", 0.5)) * pr.h
        txt = an.get("text", "")
        ax.text(x, y, txt, fontsize=float(an.get("fontsize", fs * 0.9)),
                ha=an.get("ha", "center"), va=an.get("va", "center"),
                color=an.get("color", "#1A1A1A"), weight=an.get("weight", "normal"),
                family=FONT, zorder=9,
                bbox=dict(boxstyle="round,pad=0.2", fc=an.get("fill", "none"),
                          ec=an.get("stroke", "none"), lw=0.6) if an.get("box") else None
                ).set_gid(f"annotation_{i}")
        if an.get("arrow_to") in rects:
            r = rects[an["arrow_to"]]
            ax.annotate("", xy=(r.cx, r.cy), xytext=(x, y),
                        arrowprops=dict(arrowstyle="-|>", color=an.get("color", "#555555"),
                                        lw=0.8, shrinkA=2, shrinkB=2), zorder=8)


# ==========================================================================
# 8. render + export
# ==========================================================================
def render(plan: dict, outdir: Path, stem: str = "figure") -> dict:
    W = float(plan["canvas"]["width_mm"])
    H = float(plan["canvas"]["height_mm"])
    dpi = int(plan["canvas"].get("dpi", 600))
    fs = float(plan["canvas"].get("font_pt", 7))
    plt.rcParams["font.family"] = FONT
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42

    fig = plt.figure(figsize=(W / 25.4, H / 25.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.axis("off")

    n_leg, n_col, leg_h = legend_geometry(plan, W - 8, fs)
    legend_reserve = leg_h if n_leg else 0.0
    boxes = measure_nodes(plan)
    rects, prects = layout(plan, boxes, legend_reserve)
    for n in plan["nodes"]:
        if n["id"] in boxes:
            boxes[n["id"]].rect = rects[n["id"]]

    if plan.get("kind") == "graphical_abstract":
        draw_ga_bands(ax, plan, prects, fs, H - 14, legend_reserve + 11)
    draw_regions(ax, plan, prects, fs)

    # panel frames and labels
    for p in plan["panels"]:
        pr = prects[p["id"]]
        if p.get("frame"):
            ax.add_patch(Rectangle((pr.x, pr.y), pr.w, pr.h, fill=False,
                                   edgecolor="#CCCCCC", lw=0.5, zorder=0))
        if p.get("label"):
            ax.text(pr.x + 0.5, pr.y2 - 0.5, p["label"], fontsize=fs * 1.35,
                    weight="bold", va="top", ha="left", family=FONT,
                    zorder=10).set_gid(f"panel_label_{p['id']}")

    obstacles = [boxes[n["id"]].rect.inflated(1.2) for n in plan["nodes"] if n["id"] in boxes]
    edge_paths = {}
    for e in plan["edges"]:
        if e["from"] not in boxes or e["to"] not in boxes:
            continue
        pr = prects.get(boxes[e["from"]].node.get("panel", plan["panels"][0]["id"]))
        edge_paths[e["id"]] = draw_edge(ax, e, boxes[e["from"]].rect, boxes[e["to"]].rect,
                                        obstacles, pr, pr, fs)

    for n in plan["nodes"]:
        if n["id"] in boxes:
            draw_node(ax, boxes[n["id"]])

    draw_annotations(ax, plan, rects, prects, fs)

    if n_leg:
        draw_legend(ax, plan, Rect(4, 1.0, W - 8, leg_h), fs)

    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for ext in ("svg", "pdf", "png"):
        p = outdir / f"{stem}.{ext}"
        fig.savefig(p, dpi=(dpi if ext == "png" else 200),
                    facecolor="white", edgecolor="none", bbox_inches=None)
        paths[ext] = str(p)
    plt.close(fig)
    postprocess_svg(Path(paths["svg"]), plan)
    return {"paths": paths, "width_mm": W, "height_mm": H, "dpi": dpi,
            "rects": {k: v.as_list() for k, v in rects.items()},
            "edge_paths": edge_paths}


def postprocess_svg(path: Path, plan: dict):
    """Add provenance metadata and named layers to an otherwise plain SVG."""
    svg = path.read_text(encoding="utf-8")
    prov = {n["id"]: source_of(n) for n in plan["nodes"] if source_of(n)}
    prov.update({e["id"]: source_of(e) for e in plan["edges"] if source_of(e)})
    meta = json.dumps({"plan_schema": plan.get("schema"), "kind": plan.get("kind"),
                       "case_id": plan.get("case_id"), "provenance": prov,
                       "generator": "fig_skill.py"}, ensure_ascii=False)
    # tag groups with provenance and inkscape labels
    def tag(m):
        gid = m.group(1)
        short = re.sub(r"^(node|edge|head|elabel|region|annotation)_", "", gid)
        extra = f' data-src="{prov.get(short, "")}"' if short in prov and isinstance(prov.get(short), dict) else ""
        return (f'<g id="{gid}" inkscape:label="{gid}" inkscape:groupmode="layer"'
                f'{extra}')
    svg = re.sub(r'<g id="([^"]+)"', tag, svg, count=0)
    if "xmlns:inkscape" not in svg:
        svg = svg.replace("<svg ", '<svg xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" ', 1)
    if "<metadata>" in svg:
        svg = re.sub(r"<metadata>.*?</metadata>", f"<metadata>{meta}</metadata>", svg,
                     flags=re.S, count=1)
    else:
        svg = re.sub(r"(<svg\b[^>]*>)", r"\1<metadata>" + meta + "</metadata>", svg,
                     count=1)
    path.write_text(svg, encoding="utf-8")


# ==========================================================================
# 9. QC
# ==========================================================================
def _lum(hexcolor: str) -> float:
    hexcolor = hexcolor.lstrip("#")
    r, g, b = (int(hexcolor[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(fg: str, bg: str) -> float:
    a, b = _lum(fg), _lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def deuteranopia(hexcolor: str) -> str:
    """Rough simulation used only to flag indistinguishable categorical colours."""
    h = hexcolor.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    rr = 0.625 * r + 0.375 * g
    gg = 0.7 * r + 0.3 * g
    bb = 0.3 * g + 0.7 * b
    return "#%02X%02X%02X" % tuple(int(max(0, min(1, v)) * 255) for v in (rr, gg, bb))


def qc(plan: dict, render_info: dict, outdir: Path) -> dict:
    rects = {k: Rect(*v) for k, v in render_info["rects"].items()}
    issues, warnings = [], []
    ids = [n["id"] for n in plan["nodes"]]
    if len(ids) != len(set(ids)):
        issues.append({"code": "duplicate_id", "detail": "node ids are not unique"})

    # 1. source provenance
    missing_src = [n["id"] for n in plan["nodes"]
                   if n.get("kind") != "region" and not source_of(n) and not n.get("inferred")]
    missing_src += [e["id"] for e in plan["edges"] if not source_of(e) and not e.get("inferred")]
    if missing_src:
        issues.append({"code": "missing_source",
                       "detail": f"{len(missing_src)} elements have neither a source nor an explicit inferred flag",
                       "elements": missing_src[:20]})

    # 2. overlaps and bounds
    boxes = list(rects.items())
    W, H = render_info["width_mm"], render_info["height_mm"]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if boxes[i][1].intersects(boxes[j][1], tol=0.3):
                issues.append({"code": "node_overlap",
                               "detail": f"{boxes[i][0]} overlaps {boxes[j][0]}"})
    for k, r in rects.items():
        if r.x < 0 or r.y < 0 or r.x2 > W + 0.1 or r.y2 > H + 0.1:
            issues.append({"code": "out_of_canvas", "detail": k})

    # 3. edges crossing unrelated nodes (use the path that was actually drawn)
    for e in plan["edges"]:
        if e["from"] not in rects or e["to"] not in rects:
            continue
        pts = render_info.get("edge_paths", {}).get(e["id"])
        if not pts:
            p0, p1 = ports(rects[e["from"]], rects[e["to"]])
            pts = [p0, p1]
        for n in plan["nodes"]:
            if n["id"] in (e["from"], e["to"]) or n["id"] not in rects:
                continue
            if polyline_hits_rect(pts, rects[n["id"]], pad=0.2):
                warnings.append({"code": "edge_crosses_node",
                                 "detail": f"edge {e['id']} crosses {n['id']}"})

    # 4. legend vs semantics
    used = {e.get("type", "signal") for e in plan["edges"]} - {"contain"}
    declared = {en.get("semantic") for lg in plan["legends"] for en in lg.get("items", [])}
    if used - declared and plan["edges"]:
        warnings.append({"code": "legend_auto",
                         "detail": "semantic edge types are covered by the auto legend only"})

    # 5. colour contrast for text on node fills
    for n in plan["nodes"]:
        fill = PALETTE.get(n.get("fill", KIND_FILL.get(n.get("kind", ""), "white")), "#FFFFFF")
        tc = n.get("text_color", "#1A1A1A")
        if contrast(tc, fill) < 4.5:
            warnings.append({"code": "low_contrast", "detail": f"{n['id']} text/fill ratio "
                             f"{contrast(tc, fill):.1f}"})

    # 6. categorical colour separation under deuteranopia
    cats = [en.get("color") for lg in plan["legends"] for en in lg.get("items", [])
            if en.get("channel") in ("fill", "color") and en.get("color")]
    sims = [deuteranopia(c) for c in cats if c.startswith("#")]
    for i in range(len(sims)):
        for j in range(i + 1, len(sims)):
            if sum(abs(int(sims[i][k:k + 2], 16) - int(sims[j][k:k + 2], 16))
                   for k in (1, 3, 5)) < 60:
                warnings.append({"code": "colour_confusion",
                                 "detail": f"legend colours {i} and {j} are close under deuteranopia"})

    # 7. exported artefacts
    checks = {}
    for ext, p in render_info["paths"].items():
        pp = Path(p)
        checks[ext] = {"exists": pp.exists(), "bytes": pp.stat().st_size if pp.exists() else 0}
    if checks["png"]["bytes"] < 20000:
        issues.append({"code": "empty_png", "detail": "PNG is suspiciously small"})
    # editable text survives in PDF and SVG
    if shutil.which("pdftotext") and checks["pdf"]["exists"]:
        txt = subprocess.run(["pdftotext", str(render_info["paths"]["pdf"]), "-"],
                             capture_output=True, text=True).stdout
        labels = [str(n.get("label", "")) for n in plan["nodes"] if n.get("label")]
        checks["pdf_text_chars"] = len(txt.strip())
        checks["labels_in_pdf"] = sum(1 for l in labels if l[:12] and l[:12] in txt)
        checks["labels_total"] = len(labels)
        if labels and checks["labels_in_pdf"] < max(1, len(labels) // 3):
            issues.append({"code": "pdf_text_not_extractable",
                           "detail": "fewer than a third of node labels survive as text in the PDF"})
    svg = Path(render_info["paths"]["svg"]).read_text(encoding="utf-8")
    checks["svg_text_nodes"] = svg.count("<text")
    checks["svg_named_groups"] = len(re.findall(r'inkscape:groupmode="layer"', svg))
    if checks["svg_text_nodes"] == 0:
        issues.append({"code": "svg_text_as_paths",
                       "detail": "SVG contains no <text> elements; labels are not editable"})
    if checks["svg_named_groups"] < len(plan["nodes"]):
        warnings.append({"code": "few_named_groups",
                         "detail": "some elements are not individually addressable"})
    # font embedding
    if shutil.which("pdffonts") and checks["pdf"]["exists"]:
        fonts = subprocess.run(["pdffonts", render_info["paths"]["pdf"]],
                               capture_output=True, text=True).stdout
        checks["pdf_fonts"] = [l.split()[0] for l in fonts.splitlines()[2:] if l.strip()]
        checks["fonts_embedded"] = all(" yes " in l for l in fonts.splitlines()[2:] if l.strip())
        if not checks["fonts_embedded"]:
            issues.append({"code": "font_not_embedded", "detail": "PDF has a non-embedded font"})

    return {
        "status": "ok" if not issues else "partial",
        "issues": issues,
        "warnings": warnings,
        "checks": checks,
        "counts": {"nodes": len(plan["nodes"]), "edges": len(plan["edges"]),
                   "sourced": sum(1 for n in plan["nodes"] if source_of(n)) +
                               sum(1 for e in plan["edges"] if source_of(e))},
    }


def qc_markdown(plan: dict, report: dict) -> str:
    lines = [f"# Figure QC — {plan.get('case_id', 'case')}", "",
             f"Status: **{report['status']}**", "",
             "## Checks", ""]
    for k, v in report["checks"].items():
        lines.append(f"- `{k}`: {v}")
    lines += ["", f"## Issues ({len(report['issues'])})", ""]
    for i in report["issues"]:
        lines.append(f"- **{i['code']}** — {i['detail']}")
    lines += ["", f"## Warnings ({len(report['warnings'])})", ""]
    for w in report["warnings"][:40]:
        lines.append(f"- {w['code']} — {w['detail']}")
    return "\n".join(lines)


# ==========================================================================
# 10. result.json contract
# ==========================================================================
def write_result(plan: dict, render_info: dict, report: dict, outdir: Path,
                 elapsed: float, command: str) -> dict:
    outputs = {f"figure_{k}": v for k, v in render_info["paths"].items()}
    outputs["plan"] = str(outdir / "plan.json")
    outputs["qc_report"] = str(outdir / "qc_report.json")
    result = {
        "case_id": plan.get("case_id", ""),
        "status": report["status"],
        "task": plan.get("kind", ""),
        "summary": plan.get("caption") or plan.get("title") or "",
        "outputs": outputs,
        "primary_result": {
            "title": plan.get("title", ""),
            "panels": [p.get("label") for p in plan["panels"]],
            "n_nodes": len(plan["nodes"]),
            "n_edges": len(plan["edges"]),
            "canvas_mm": [render_info["width_mm"], render_info["height_mm"]],
            "formats": list(render_info["paths"].keys()),
        },
        "evidence": [
            {"element": n["id"], "label": n.get("label", ""), "source": source_of(n)}
            for n in plan["nodes"] if source_of(n)
        ] + [
            {"element": e["id"], "label": e.get("label", ""), "source": source_of(e)}
            for e in plan["edges"] if source_of(e)
        ],
        "checks": report["checks"],
        "issues": report["issues"],
        "uncertainties": plan.get("uncertainties", []),
        "changes": plan.get("changes", []),
        "runtime": {"seconds": round(elapsed, 1), "command": command},
    }
    # mirror any output_contract keys the platform asked for
    contract = plan.get("output_contract") or {}
    if isinstance(contract, dict):
        for k in contract:
            if k not in result:
                result[k] = outputs.get(k, {"status": "not_applicable",
                                            "note": "the contract key has no direct figure analogue"})
    (outdir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False),
                                       encoding="utf-8")
    return result


# ==========================================================================
# 11. CLI
# ==========================================================================
def main() -> int:
    import time
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--plan", required=True)
    b.add_argument("--out", default="/app/output")
    b.add_argument("--stem", default="figure")
    c = sub.add_parser("check")
    c.add_argument("--plan", required=True)
    s = sub.add_parser("icons")
    args = ap.parse_args()

    if args.cmd == "icons":
        print("pump valve flask furnace reactor sensor balance computer cell molecule")
        return 0

    t0 = time.time()
    plan = load_plan(args.plan)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    if args.cmd == "check":
        outdir = Path("/tmp/figcheck")
        outdir.mkdir(parents=True, exist_ok=True)
        info = render(plan, outdir, "figure")
        rep = qc(plan, info, outdir)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["status"] == "ok" else 2

    info = render(plan, outdir, args.stem)
    rep = qc(plan, info, outdir)
    # always keep the plan next to the artefacts, plus a provenance sidecar
    (outdir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False),
                                     encoding="utf-8")
    prov = [{"element": n["id"], "type": n.get("kind"), "label": n.get("label"),
             "source": source_of(n), "inferred": bool(n.get("inferred"))}
            for n in plan["nodes"]]
    prov += [{"element": e["id"], "type": e.get("type"), "label": e.get("label"),
              "from": e["from"], "to": e["to"], "source": source_of(e),
              "inferred": bool(e.get("inferred"))} for e in plan["edges"]]
    (outdir / "provenance.json").write_text(json.dumps(prov, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    (outdir / "qc_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    (outdir / "qc_report.md").write_text(qc_markdown(plan, rep), encoding="utf-8")
    write_result(plan, info, rep, outdir, time.time() - t0,
                 f"{sys.argv[0]} {' '.join(sys.argv[1:])}")
    print(json.dumps({"status": rep["status"], "outputs": info["paths"],
                      "issues": len(rep["issues"]), "warnings": len(rep["warnings"])},
                     indent=2, ensure_ascii=False))
    return 0 if rep["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
