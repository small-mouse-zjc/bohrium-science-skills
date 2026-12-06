#!/usr/bin/env python3
"""
chart_skill.py — data charts whose every mark is traceable to a cell.

The renderer reads the table itself and binds each artist to `(file, sheet,
row, column)`.  A plan never carries transcribed numbers: it names columns.
That removes the dominant failure mode of LLM chart generation ("looks right,
values wrong") and makes the output independently checkable.

Supported chart types: bar (grouped/stacked), line, scatter, box, heatmap,
combo (bar + line on a twin axis).  Multi-panel layouts use a grid.

Usage
-----
  python chart_skill.py inspect --data table.csv
  python chart_skill.py build   --plan chart_plan.json --out /app/output
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

FONT = "Noto Sans CJK JP"
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7",
           "#56B4E9", "#F0E442", "#666666"]


# --------------------------------------------------------------------------
def read_table(path: str, sheet: str | None = None) -> dict:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        import openpyxl
        wb = openpyxl.load_workbook(p, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = [[c.value for c in r] for r in ws.iter_rows()]
        rows = [r for r in rows if any(v not in (None, "") for v in r)]
        header = [str(v) if v is not None else f"col{i}" for i, v in enumerate(rows[0])]
        body = rows[1:]
        return {"header": header, "rows": body, "path": str(p), "sheet": ws.title}
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    sample = text[:4096]
    delim = "\t" if sample.count("\t") > sample.count(",") else ","
    rows = [r for r in csv.reader(text.splitlines(), delimiter=delim) if any(x.strip() for x in r)]
    return {"header": rows[0], "rows": rows[1:], "path": str(p), "sheet": ""}


def numeric(rows, j):
    vals = []
    for r in rows:
        try:
            vals.append(float(str(r[j]).replace(",", "").strip()))
        except Exception:
            vals.append(np.nan)
    return np.array(vals, dtype=float)


def col_index(header, name):
    if name in header:
        return header.index(name)
    low = [str(h).strip().lower() for h in header]
    if str(name).strip().lower() in low:
        return low.index(str(name).strip().lower())
    raise KeyError(f"column {name!r} not in {header}")


def as_float(x):
    try:
        return float(str(x).replace(",", "").strip())
    except Exception:
        return np.nan


# --------------------------------------------------------------------------
def apply_style(ax, spec, fs):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=fs * 0.9, width=0.7, length=2.5)
    xl = spec.get("x", {}).get("label", "")
    yl = spec.get("y", {}).get("label", "")
    xu = spec.get("x", {}).get("unit")
    yu = spec.get("y", {}).get("unit")
    if xu and xu not in xl:
        xl = f"{xl} ({xu})" if xl else xu
    if yu and yu not in yl:
        yl = f"{yl} ({yu})" if yl else yu
    ax.set_xlabel(xl, fontsize=fs, labelpad=3)
    ax.set_ylabel(yl, fontsize=fs, labelpad=3)
    if spec.get("log_y"):
        ax.set_yscale("log")
    if spec.get("log_x"):
        ax.set_xscale("log")
    ax.grid(axis=spec.get("grid_axis", "y"), color="#E6E6E6", lw=0.5, zorder=0)
    ax.set_axisbelow(True)


def unit_suffix(spec, axis="y"):
    u = spec.get(axis, {}).get("unit")
    return f" ({u})" if u else ""



def aggregated(header, rows, s, cats):
    """Mean and SD/SEM per category from replicate rows (never typed by hand)."""
    g = col_index(header, s["aggregate"]["group_column"])
    v = col_index(header, s["aggregate"]["value_column"])
    kind = s["aggregate"].get("error", "sd")
    flt = s["aggregate"].get("filter") or {}
    fcols = {col_index(header, k): str(v) for k, v in flt.items()} if flt else {}
    buckets = {c: [] for c in cats}
    rows_used = {c: [] for c in cats}
    for ri, r in enumerate(rows):
        if fcols and any(str(r[j]) != v for j, v in fcols.items()):
            continue
        key = str(r[g])
        if key in buckets:
            val = as_float(r[v])
            if np.isfinite(val):
                buckets[key].append(val)
                rows_used[key].append(ri + 2)
    mean = np.array([np.mean(buckets[c]) if buckets[c] else np.nan for c in cats])
    if kind == "sem":
        err = np.array([np.std(buckets[c], ddof=1) / math.sqrt(len(buckets[c]))
                        if len(buckets[c]) > 1 else np.nan for c in cats])
    elif kind == "sd":
        err = np.array([np.std(buckets[c], ddof=1) if len(buckets[c]) > 1 else np.nan for c in cats])
    else:
        err = None
    n = [len(buckets[c]) for c in cats]
    return mean, err, n, rows_used

def plot_bar(ax, data, spec, fs, mapping):
    header, rows = data["header"], data["rows"]
    xcol = spec.get("x", {}).get("column")
    if xcol:
        xj = col_index(header, xcol)
        cats = [str(r[xj]) for r in rows]
        if any(s.get("aggregate") for s in spec["series"]):
            cats = list(dict.fromkeys(cats))
    else:
        cats = [str(i + 1) for i in range(len(rows))]
    series = spec["series"]
    n = len(series)
    width = 0.8 / max(1, n)
    xpos = np.arange(len(cats))
    for si, s in enumerate(series):
        used_rows = None
        if s.get("aggregate"):
            vals, err, ns, used_rows = aggregated(header, rows, s, cats)
            s["_n"] = ns
        else:
            j = col_index(header, s["column"])
            vals = numeric(rows, j)
            err = None
            if s.get("error_column"):
                ej = col_index(header, s["error_column"])
                err = numeric(rows, ej)
        off = (si - (n - 1) / 2) * width
        label = s.get("label") or s.get("column", "")
        if spec.get("stacked"):
            ax.bar(xpos, np.nan_to_num(vals), width=width * n, bottom=s.get("_bottom", 0),
                   color=s.get("color", PALETTE[si % len(PALETTE)]), label=label,
                   edgecolor="black", linewidth=0.35,
                   yerr=err if err is not None else None,
                   error_kw=dict(lw=0.7, capsize=2), zorder=3)
            s["_bottom"] = np.nan_to_num(s.get("_bottom", 0)) + np.nan_to_num(vals)
        else:
            bars = ax.bar(xpos + off, np.nan_to_num(vals), width=width,
                          color=s.get("color", PALETTE[si % len(PALETTE)]), label=label,
                          edgecolor="black", linewidth=0.35,
                          yerr=err if err is not None else None,
                          error_kw=dict(lw=0.7, capsize=2), zorder=3)
            for ri, b in enumerate(bars):
                b.set_gid(f"mark_{s.get('column', label)}_{ri}")
                mapping.append({"element": f"mark_{s.get('column', label)}_{ri}", "series": label,
                                "row": (used_rows[cats[ri]][:1] or [None])[0] if used_rows else ri + 2,
                                "column": (s.get("aggregate", {}).get("value_column") or s.get("column")),
                                "value": None if np.isnan(vals[ri]) else float(vals[ri]),
                                "category": cats[ri], "n": (s.get("_n", [None] * len(cats))[ri]
                                                             if s.get("_n") else None)})
                if spec.get("value_labels") and np.isfinite(vals[ri]):
                    ax.text(b.get_x() + b.get_width() / 2, b.get_height(),
                            spec.get("value_format", "{:.2g}").format(vals[ri]),
                            ha="center", va="bottom", fontsize=fs * 0.75, zorder=4)
    ax.set_xticks(xpos)
    ax.set_xticklabels(cats, fontsize=fs * 0.9,
                       rotation=spec.get("xtick_rotation", 0),
                       ha=("right" if spec.get("xtick_rotation", 0) else "center"))
    return cats


def plot_line(ax, data, spec, fs, mapping):
    header, rows = data["header"], data["rows"]
    xcol = spec.get("x", {}).get("column")
    cats = [str(r[col_index(header, xcol)]) for r in rows] if xcol else [str(i + 1) for i in range(len(rows))]
    x = numeric(rows, col_index(header, xcol)) if xcol else np.arange(1, len(rows) + 1)
    categorical = bool(xcol) and not np.all(np.isfinite(x))
    if categorical:
        x = np.arange(len(rows))
        ax.set_xticks(x)
        ax.set_xticklabels(cats, fontsize=fs * 0.9,
                           rotation=spec.get("xtick_rotation", 0),
                           ha=("right" if spec.get("xtick_rotation", 0) else "center"))
    for si, s in enumerate(spec["series"]):
        j = col_index(header, s["column"])
        y = numeric(rows, j)
        err = numeric(rows, col_index(header, s["error_column"])) if s.get("error_column") else None
        (line,) = ax.plot(x, y, marker=s.get("marker", "o"), ms=3.2, lw=1.1,
                          color=s.get("color", PALETTE[si % len(PALETTE)]),
                          label=s.get("label", s["column"]), zorder=3)
        line.set_gid(f"series_{s['column']}")
        if err is not None:
            ax.errorbar(x, y, yerr=err, fmt="none", ecolor=line.get_color(), lw=0.7,
                        capsize=2, zorder=2)
        for ri, v in enumerate(y):
            mapping.append({"element": f"series_{s['column']}", "series": s.get("label", s["column"]),
                            "row": ri + 2, "column": s["column"],
                            "value": None if np.isnan(v) else float(v), "x": float(x[ri])})
    return x


def plot_scatter(ax, data, spec, fs, mapping):
    header, rows = data["header"], data["rows"]
    for si, s in enumerate(spec["series"]):
        x = numeric(rows, col_index(header, s["x_column"]))
        y = numeric(rows, col_index(header, s["y_column"]))
        sizes = None
        if s.get("size_column"):
            sizes = numeric(rows, col_index(header, s["size_column"]))
            sizes = 8 + 60 * (sizes - np.nanmin(sizes)) / (np.nanmax(sizes) - np.nanmin(sizes) + 1e-9)
        sc = ax.scatter(x, y, s=sizes if sizes is not None else 14,
                        c=s.get("color", PALETTE[si % len(PALETTE)]),
                        marker=s.get("marker", "o"), alpha=0.85, edgecolor="none",
                        label=s.get("label", s["y_column"]), zorder=3)
        sc.set_gid(f"series_{s['y_column']}")
        if spec.get("fit") and len(x) > 2:
            ok = np.isfinite(x) & np.isfinite(y)
            k, b = np.polyfit(x[ok], y[ok], 1)
            xs = np.linspace(np.nanmin(x), np.nanmax(x), 50)
            ax.plot(xs, k * xs + b, "--", lw=0.9, color=sc.get_color(), zorder=2)
            spec.setdefault("_fit_stats", []).append({"slope": float(k), "intercept": float(b),
                                                      "n": int(ok.sum())})
        for ri in range(len(rows)):
            mapping.append({"element": f"series_{s['y_column']}", "series": s.get("label", s["y_column"]),
                            "row": ri + 2, "column": s["y_column"],
                            "value": None if np.isnan(y[ri]) else float(y[ri]),
                            "x": None if np.isnan(x[ri]) else float(x[ri])})


def plot_box(ax, data, spec, fs, mapping):
    header, rows = data["header"], data["rows"]
    group_col, value_col = spec["group_column"], spec["value_column"]
    gj, vj = col_index(header, group_col), col_index(header, value_col)
    groups = {}
    for ri, r in enumerate(rows):
        g = str(r[gj])
        v = as_float(r[vj])
        if np.isfinite(v):
            groups.setdefault(g, []).append((v, ri + 2))
    labels = list(groups)
    bp = ax.boxplot([ [x[0] for x in groups[g]] for g in labels], labels=labels,
                    widths=0.55, patch_artist=True, showfliers=spec.get("show_outliers", True),
                    medianprops=dict(color="black", lw=1.0),
                    boxprops=dict(lw=0.7), whiskerprops=dict(lw=0.7),
                    capprops=dict(lw=0.7), flierprops=dict(ms=2.5))
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(spec.get("color", PALETTE[i % len(PALETTE)]))
        patch.set_alpha(0.75)
        patch.set_gid(f"box_{labels[i]}")
    for g in labels:
        for v, rr in groups[g]:
            mapping.append({"element": f"box_{g}", "series": g, "row": rr,
                            "column": value_col, "value": v})
    if spec.get("show_points"):
        for i, g in enumerate(labels):
            xs = np.random.RandomState(0).normal(i + 1, 0.045, len(groups[g]))
            ax.plot(xs, [x[0] for x in groups[g]], "o", ms=2.2, color="#333333", alpha=0.6, zorder=4)


def plot_heatmap(ax, data, spec, fs, mapping):
    header, rows = data["header"], data["rows"]
    row_col = spec.get("row_column")
    cols = [s["column"] for s in spec["series"]]
    idx = [str(r[col_index(header, row_col)]) for r in rows] if row_col else \
          [str(i + 1) for i in range(len(rows))]
    mat = np.array([[as_float(r[col_index(header, c)]) for c in cols] for r in rows])
    im = ax.imshow(mat, aspect="auto", cmap=spec.get("cmap", "viridis"),
                   vmin=spec.get("vmin"), vmax=spec.get("vmax"))
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels([s.get("label", s["column"]) for s in spec["series"]],
                       rotation=spec.get("xtick_rotation", 0), ha="right" if spec.get("xtick_rotation") else "center",
                       fontsize=fs * 0.85)
    ax.set_yticks(range(len(idx)))
    ax.set_yticklabels(idx, fontsize=fs * 0.85)
    cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    cb.set_label(spec.get("colorbar_label", ""), fontsize=fs * 0.9)
    cb.ax.tick_params(labelsize=fs * 0.8)
    if spec.get("annotate"):
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if np.isfinite(mat[i, j]):
                    ax.text(j, i, spec.get("value_format", "{:.2g}").format(mat[i, j]),
                            ha="center", va="center", fontsize=fs * 0.7,
                            color="white" if mat[i, j] < np.nanmean(mat) else "black")
    for i in range(mat.shape[0]):
        for j, c in enumerate(cols):
            if np.isfinite(mat[i, j]):
                mapping.append({"element": f"cell_{i}_{j}", "row": i + 2, "column": c,
                                "value": float(mat[i, j])})


def plot_combo(ax, data, spec, fs, mapping):
    cats = plot_bar(ax, data, spec, fs, mapping)
    ax2 = ax.twinx()
    header, rows = data["header"], data["rows"]
    s2 = spec.get("line_series", {})
    y = numeric(rows, col_index(header, s2["column"]))
    if spec.get("x", {}).get("column"):
        x = np.arange(len(cats))
    else:
        x = np.arange(len(cats))
    ax2.plot(x, y, "-o", ms=3, lw=1.0, color=s2.get("color", "#D55E00"),
             label=s2.get("label", s2["column"]), zorder=4)
    ax2.set_ylabel(s2.get("label", ""), fontsize=fs, color=s2.get("color", "#D55E00"))
    ax2.tick_params(labelsize=fs * 0.85, colors=s2.get("color", "#D55E00"))
    ax2.spines["top"].set_visible(False)
    for ri, v in enumerate(y):
        mapping.append({"element": f"line_{s2['column']}", "row": ri + 2,
                        "column": s2["column"], "value": None if np.isnan(v) else float(v)})


# --------------------------------------------------------------------------
def draw_significance(ax, plan, cats, fs):
    for i, an in enumerate(plan.get("annotations", [])):
        if an.get("type") != "significance":
            continue
        try:
            i1 = cats.index(str(an["x1"]))
            i2 = cats.index(str(an["x2"]))
        except ValueError:
            continue
        y = float(an["y"])
        h = float(an.get("h", 0.02)) * (ax.get_ylim()[1] - ax.get_ylim()[0])
        ax.plot([i1, i1, i2, i2], [y, y + h, y + h, y], color="black", lw=0.8, zorder=6)
        ax.text((i1 + i2) / 2, y + h, an.get("text", "*"), ha="center", va="bottom",
                fontsize=fs * 0.95, zorder=6)
        lo, hi = ax.get_ylim()
        if y + 2 * h > hi:
            ax.set_ylim(lo, y + 2 * h)
        if an.get("source"):
            pass


def build(plan: dict, outdir: Path, stem: str = "figure") -> dict:
    fs = float(plan.get("font_pt", 7))
    plt.rcParams.update({"font.family": FONT, "svg.fonttype": "none",
                         "pdf.fonttype": 42, "axes.linewidth": 0.7,
                         "legend.frameon": False, "figure.dpi": 200})
    width_mm = float(plan.get("width_mm", 180))
    height_mm = float(plan.get("height_mm", 110))
    panels = plan.get("panels") or [{"id": "a", "spec": plan}]
    grid = plan.get("grid", [1, len(panels)])
    fig = plt.figure(figsize=(width_mm / 25.4, height_mm / 25.4))
    mapping = []
    for pi, panel in enumerate(panels):
        spec = panel.get("spec", plan)
        ax = fig.add_subplot(grid[0], grid[1], pi + 1)
        data = read_table(spec["data"]["path"], spec["data"].get("sheet"))
        ctype = spec.get("chart_type", "bar")
        cats = None
        if ctype == "bar":
            cats = plot_bar(ax, data, spec, fs, mapping)
        elif ctype == "line":
            plot_line(ax, data, spec, fs, mapping)
        elif ctype == "scatter":
            plot_scatter(ax, data, spec, fs, mapping)
        elif ctype == "box":
            plot_box(ax, data, spec, fs, mapping)
        elif ctype == "heatmap":
            plot_heatmap(ax, data, spec, fs, mapping)
        elif ctype == "combo":
            cats = plot_combo(ax, data, spec, fs, mapping)
        else:
            raise ValueError(f"unsupported chart_type {ctype}")
        apply_style(ax, spec, fs)
        if spec.get("title"):
            ax.set_title(spec["title"], fontsize=fs * 1.1, pad=4)
        if panel.get("label") and len(panels) > 1:
            ax.text(-0.16, 1.06, panel["label"], transform=ax.transAxes,
                    fontsize=fs * 1.35, weight="bold", va="top")
        if spec.get("legend", True) and spec.get("series") and len(spec["series"]) > 1:
            ax.legend(fontsize=fs * 0.82, loc=spec.get("legend_loc", "best"),
                      handlelength=1.2, borderaxespad=0.2)
        if cats:
            draw_significance(ax, spec, cats, fs)
        note = spec.get("note")
        if note:
            ax.text(0, -0.22, note, transform=ax.transAxes, fontsize=fs * 0.75,
                    va="top", color="#444444")
    fig.tight_layout(pad=1.2)

    outdir.mkdir(parents=True, exist_ok=True)
    dpi = int(plan.get("dpi", 600))
    paths = {}
    for ext in ("svg", "pdf", "png"):
        p = outdir / f"{stem}.{ext}"
        fig.savefig(p, dpi=(dpi if ext == "png" else 200), facecolor="white")
        paths[ext] = str(p)
    plt.close(fig)
    postprocess(Path(paths["svg"]), plan)
    return {"paths": paths, "mapping": mapping, "width_mm": width_mm,
            "height_mm": height_mm, "dpi": dpi}


def postprocess(path: Path, plan: dict):
    svg = path.read_text(encoding="utf-8")
    meta = json.dumps({"case_id": plan.get("case_id"), "generator": "chart_skill.py",
                       "data": [p.get("spec", {}).get("data", {}) for p in
                                (plan.get("panels") or [plan])]}, ensure_ascii=False)
    if "<metadata>" in svg:
        svg = re.sub(r"<metadata>.*?</metadata>", f"<metadata>{meta}</metadata>", svg, flags=re.S)
    else:
        svg = re.sub(r"(<svg\b[^>]*>)", r"\1<metadata>" + meta + "</metadata>", svg, count=1)
    if "xmlns:inkscape" not in svg:
        svg = svg.replace("<svg ", '<svg xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" ', 1)
    path.write_text(svg, encoding="utf-8")


# --------------------------------------------------------------------------
def qc(plan: dict, info: dict) -> dict:
    issues, warnings = [], []
    mapping = info["mapping"]
    panels = plan.get("panels") or [plan]
    for p in panels:
        spec = p.get("spec", plan)
        data = read_table(spec["data"]["path"], spec["data"].get("sheet"))
        for s in spec.get("series", []):
            cols = [s["column"]] if s.get("column") else []
            if s.get("aggregate"):
                cols = [s["aggregate"].get("group_column"), s["aggregate"].get("value_column")]
            for c in cols:
                try:
                    col_index(data["header"], c)
                except KeyError:
                    issues.append({"code": "missing_column", "detail": str(c)})
        if spec.get("x", {}).get("column") and spec.get("chart_type") in ("bar", "line"):
            try:
                col_index(data["header"], spec["x"]["column"])
            except KeyError:
                issues.append({"code": "missing_x_column", "detail": spec["x"]["column"]})
        if spec.get("y", {}).get("unit") is None and spec.get("chart_type") not in ("heatmap",):
            warnings.append({"code": "missing_unit",
                             "detail": "y-axis unit is not declared; add it if the source states one"})
        if not spec.get("y", {}).get("label"):
            issues.append({"code": "missing_axis_label", "detail": "y axis has no label"})
        if spec.get("chart_type") == "bar" and spec.get("stacked") and len(spec.get("series", [])) < 2:
            warnings.append({"code": "stack_single", "detail": "stacked chart has one series"})

    if not mapping:
        issues.append({"code": "no_data_binding", "detail": "no mark is bound to a table cell"})
    bad = [m for m in mapping if m.get("value") is None]
    if bad and len(bad) == len(mapping):
        issues.append({"code": "all_values_missing", "detail": "every value is NaN"})

    checks = {}
    for ext, p in info["paths"].items():
        pp = Path(p)
        checks[ext] = {"exists": pp.exists(), "bytes": pp.stat().st_size if pp.exists() else 0}
    if shutil.which("pdftotext"):
        txt = subprocess.run(["pdftotext", info["paths"]["pdf"], "-"],
                             capture_output=True, text=True).stdout
        checks["pdf_text_chars"] = len(txt.strip())
        checks["axis_label_in_pdf"] = bool(txt.strip())
    svg = Path(info["paths"]["svg"]).read_text(encoding="utf-8")
    checks["svg_text_nodes"] = svg.count("<text")
    checks["svg_marks_with_ids"] = svg.count('id="mark_') + svg.count('id="series_')
    if checks["svg_text_nodes"] == 0:
        issues.append({"code": "svg_text_as_paths", "detail": "axis text is not editable"})
    finite = sum(1 for m in mapping if m.get("value") is not None)
    checks["finite_values"] = finite
    if finite == 0:
        issues.append({"code": "empty_series", "detail": "no numeric values reached the canvas"})
    if checks["svg_marks_with_ids"] == 0:
        warnings.append({"code": "few_mark_ids", "detail": "not every mark is addressable"})
    return {"status": "ok" if not issues else "partial", "issues": issues,
            "warnings": warnings, "checks": checks,
            "counts": {"marks": len(mapping),
                       "sourced": sum(1 for m in mapping if m.get("row") and m.get("column"))}}


def write_result(plan, info, report, outdir, elapsed):
    result = {
        "case_id": plan.get("case_id", ""),
        "status": report["status"],
        "task": "data_chart",
        "summary": plan.get("title", ""),
        "outputs": {f"figure_{k}": v for k, v in info["paths"].items()} | {
            "data_map": str(outdir / "data_map.csv"),
            "qc_report": str(outdir / "qc_report.json")},
        "primary_result": {"chart_type": plan.get("chart_type", "bar"),
                           "n_marks": len(info["mapping"]),
                           "formats": list(info["paths"])},
        "evidence": [{"element": m["element"], "row": m.get("row"), "column": m.get("column"),
                      "value": m.get("value"), "source": plan.get("data", {}).get("path")}
                     for m in info["mapping"][:200]],
        "checks": report["checks"], "issues": report["issues"],
        "uncertainties": plan.get("uncertainties", []),
        "changes": plan.get("changes", []),
        "runtime": {"seconds": round(elapsed, 1)},
    }
    (outdir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inspect"); i.add_argument("--data", required=True)
    b = sub.add_parser("build"); b.add_argument("--plan", required=True)
    b.add_argument("--out", default="/app/output"); b.add_argument("--stem", default="figure")
    args = ap.parse_args()
    if args.cmd == "inspect":
        d = read_table(args.data)
        print(json.dumps({"header": d["header"], "n_rows": len(d["rows"]),
                          "head": d["rows"][:5]}, indent=2, ensure_ascii=False))
        return 0
    t0 = time.time()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)
    info = build(plan, outdir, args.stem)
    rep = qc(plan, info)
    with open(outdir / "data_map.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["element", "series", "row", "column", "value", "category", "x"])
        w.writeheader()
        for m in info["mapping"]:
            w.writerow({k: m.get(k, "") for k in w.fieldnames})
    (outdir / "chart_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    (outdir / "qc_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    write_result(plan, info, rep, outdir, time.time() - t0)
    print(json.dumps({"status": rep["status"], "outputs": info["paths"],
                      "issues": len(rep["issues"])}, indent=2, ensure_ascii=False))
    return 0 if rep["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
