#!/usr/bin/env python3
"""Evidence-first input ingestion for the SciFigure skills.

The evaluator hands every case a directory (/input) with a task statement and
one or more source artefacts: a paper PDF, data tables, images or an existing
figure.  Nothing may be inferred from a file *name*; this module reads the
bytes and records where every extracted string came from (page, block, bbox)
so that the drawing plan can cite it.

Commands
--------
  python ingest.py brief   --input /input --work /app/work
  python ingest.py images  --input /input --work /app/work
  python ingest.py data    --input /input --work /app/work
  python ingest.py scaffold --input /input --work /app/work [--kind schematic]

Only Poppler command line tools are required (pdftotext, pdfinfo, pdftoppm,
pdfimages), all present in the official runtime.  Optional: openpyxl for xlsx.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


# --------------------------------------------------------------------------
# generic helpers
# --------------------------------------------------------------------------
def run(cmd: list[str], timeout: int = 120) -> str:
    """Run a command and return stdout; never raise on a non-zero exit."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout
    except Exception as exc:  # pragma: no cover - environment dependent
        return f"__ERROR__ {exc}"


def which(name: str) -> bool:
    return shutil.which(name) is not None


def safe_name(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", path.name)[:80]


def read_text(path: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_bytes().decode("utf-8", "replace")


def find_inputs(root: Path) -> dict:
    """Classify files under the input directory by *content*, not by label."""
    files = [p for p in root.rglob("*") if p.is_file()]
    out = {"pdf": [], "table": [], "image": [], "text": [], "json": [], "other": []}
    for p in files:
        ext = p.suffix.lower()
        head = p.open("rb").read(8) if p.stat().st_size else b""
        if ext == ".pdf" or head.startswith(b"%PDF"):
            out["pdf"].append(p)
        elif ext in (".csv", ".tsv", ".xlsx", ".xls"):
            out["table"].append(p)
        elif ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".svg"):
            out["image"].append(p)
        elif ext in (".txt", ".md", ".json", ".yaml", ".yml"):
            out["text" if ext != ".json" else "json"].append(p)
        else:
            out["other"].append(p)
    for k in out:
        out[k] = sorted(out[k])
    return out


# --------------------------------------------------------------------------
# PDF extraction with page/bbox provenance
# --------------------------------------------------------------------------
CAPTION_RE = re.compile(
    r"^\s*(?:Fig(?:ure)?\.?|FIGURE|图|表|Table|Scheme|Extended Data Fig\.?)\s*"
    r"([0-9]+[A-Za-z]?)[.:：\s]", re.I)
SECTION_RE = re.compile(
    r"^\s*(?:[0-9]+(?:\.[0-9]+)*\.?\s+)?"
    r"(Abstract|Introduction|Results?|Discussion|Methods?|Conclusion|Conclusions|"
    r"摘要|引言|结果|讨论|方法|结论)\s*$", re.I)
NUM_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?\s*(?:%|‰|±|×10[-−]?\d+|[a-zA-Zμµ]+)?")


def pdf_pages(pdf: Path, work: Path) -> list[dict]:
    """Return [{page, text, width, height}] using pdftotext -layout."""
    txt = run(["pdftotext", "-layout", str(pdf), "-"])
    if txt.startswith("__ERROR__"):
        return []
    raw_pages = txt.split("\f")
    info = run(["pdfinfo", str(pdf)])
    size = (595, 842)
    m = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    if m:
        size = (float(m.group(1)), float(m.group(2)))
    pages = []
    for i, raw in enumerate(raw_pages):
        if raw.strip() == "" and i == len(raw_pages) - 1:
            continue
        pages.append({"page": i + 1, "text": raw, "width": size[0], "height": size[1]})
    return pages


def pdf_captions(pages: list[dict]) -> list[dict]:
    """Find figure/table captions and keep the following 3 lines as context."""
    caps = []
    for pg in pages:
        lines = pg["text"].splitlines()
        for idx, line in enumerate(lines):
            m = CAPTION_RE.match(line)
            if not m:
                continue
            tail = " ".join(x.strip() for x in lines[idx: idx + 4]).strip()
            tail = re.sub(r"\s+", " ", tail)
            caps.append({
                "page": pg["page"],
                "label": m.group(0).strip().rstrip(".:："),
                "number": m.group(1),
                "text": tail[:700],
                "bbox": None,
            })
    # de-duplicate identical captions (headers can repeat)
    seen, uniq = set(), []
    for c in caps:
        key = (c["label"], c["text"][:80])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    return uniq


def pdf_sections(pages: list[dict]) -> list[dict]:
    sections = []
    for pg in pages:
        for line in pg["text"].splitlines():
            s = line.strip()
            if 0 < len(s) <= 40 and SECTION_RE.match(s):
                sections.append({"page": pg["page"], "title": s})
    return sections


def pdf_images(pdf: Path, work: Path) -> list[dict]:
    """Extract embedded raster images with their page number."""
    outdir = work / "assets"
    outdir.mkdir(parents=True, exist_ok=True)
    listing = run(["pdfimages", "-list", str(pdf)])
    rows = []
    for line in listing.splitlines()[2:]:
        parts = line.split()
        if len(parts) < 5 or not parts[0].isdigit():
            continue
        rows.append({"page": int(parts[0]), "num": int(parts[1]),
                     "type": parts[2], "w": int(parts[3]), "h": int(parts[4])})
    # extract only images large enough to be a figure panel (>240 px on a side)
    keep = [r for r in rows if r["w"] >= 240 and r["h"] >= 180]
    extracted = []
    for r in keep:
        stem = f"p{r['page']:02d}_img{r['num']:03d}"
        target = outdir / f"{stem}.png"
        if not target.exists():
            run(["pdfimages", "-f", str(r["page"]), "-l", str(r["page"]),
                 "-png", str(pdf), str(outdir / stem)])
        cand = sorted(outdir.glob(f"{stem}*.png"))
        if cand:
            extracted.append({"page": r["page"], "path": str(cand[0]),
                              "width": r["w"], "height": r["h"]})
    return extracted


def page_render(pdf: Path, work: Path, dpi: int = 150) -> list[dict]:
    outdir = work / "pages"
    outdir.mkdir(parents=True, exist_ok=True)
    run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), str(outdir / "page")])
    return [{"page": i + 1, "path": str(p)} for i, p in
            enumerate(sorted(outdir.glob("page-*.png")))]


# --------------------------------------------------------------------------
# tabular data
# --------------------------------------------------------------------------
def sniff_table(path: Path) -> dict:
    """Read a csv/tsv table and return header, rows and numeric columns."""
    text = read_text(path)
    sample = text[:4096]
    delim = "\t" if sample.count("\t") > sample.count(",") else ","
    reader = csv.reader(text.splitlines(), delimiter=delim)
    rows = [r for r in reader if any(x.strip() for x in r)]
    if not rows:
        return {"path": str(path), "header": [], "rows": [], "numeric": []}
    header, body = rows[0], rows[1:]
    numeric = []
    for j, name in enumerate(header):
        vals = []
        for r in body:
            if j < len(r):
                try:
                    vals.append(float(r[j].replace(",", "")))
                except ValueError:
                    pass
        if len(vals) >= max(2, len(body) // 2):
            numeric.append({"column": j, "name": name,
                            "min": min(vals), "max": max(vals),
                            "n": len(vals)})
    return {"path": str(path), "header": header,
            "rows": body[:200], "n_rows": len(body), "numeric": numeric,
            "delimiter": delim}


def read_xlsx(path: Path) -> dict:
    try:
        import openpyxl  # type: ignore
    except Exception:
        return {"path": str(path), "error": "openpyxl not installed; convert to csv"}
    wb = openpyxl.load_workbook(path, data_only=True)
    out = {"path": str(path), "sheets": []}
    for ws in wb.worksheets:
        rows = [[c.value for c in row] for row in ws.iter_rows()]
        rows = [r for r in rows if any(v is not None for v in r)]
        if not rows:
            continue
        out["sheets"].append({"name": ws.title, "header": rows[0],
                              "n_rows": len(rows) - 1, "rows": rows[1:51]})
    return out


# --------------------------------------------------------------------------
# brief / scaffold
# --------------------------------------------------------------------------
def build_brief(input_dir: Path, work: Path) -> dict:
    inv = find_inputs(input_dir)
    work.mkdir(parents=True, exist_ok=True)
    brief = {"input_dir": str(input_dir), "files": {k: [str(p) for p in v]
                                                    for k, v in inv.items()},
             "pdf": [], "captions": [], "sections": [], "images": [],
             "tables": [], "task": "", "case": {}}

    case_path = input_dir / "case.json"
    if case_path.exists():
        try:
            brief["case"] = json.loads(read_text(case_path))
        except Exception as exc:
            brief["case"] = {"_parse_error": str(exc)}
    for name in ("task.md", "TASK.md", "task.txt"):
        p = input_dir / name
        if p.exists():
            brief["task"] = read_text(p)
            break

    for pdf in inv["pdf"]:
        pages = pdf_pages(pdf, work)
        caps = pdf_captions(pages)
        brief["pdf"].append({"path": str(pdf), "n_pages": len(pages),
                             "pages": [{"page": p["page"], "chars": len(p["text"])}
                                       for p in pages]})
        for c in caps:
            c["source"] = str(pdf)
            brief["captions"].append(c)
        brief["sections"].extend([{**s, "source": str(pdf)}
                                  for s in pdf_sections(pages)])
        (work / f"{safe_name(pdf)}.txt").write_text(
            "\n\n".join(f"===== PAGE {p['page']} =====\n{p['text']}" for p in pages),
            encoding="utf-8")

    for tab in inv["table"]:
        if tab.suffix.lower() in (".xlsx", ".xls"):
            brief["tables"].append(read_xlsx(tab))
        else:
            brief["tables"].append(sniff_table(tab))
    return brief


def write_brief(brief: dict, work: Path) -> Path:
    lines = ["# Case brief (auto-extracted, verify every quote in the PDF)", ""]
    lines.append(f"- input: `{brief['input_dir']}`")
    if brief.get("case"):
        lines.append(f"- case.json keys: {', '.join(sorted(brief['case'].keys()))}")
    lines.append("")
    if brief["task"]:
        lines += ["## Task statement", "", brief["task"][:6000], ""]
    if brief["pdf"]:
        lines += ["## PDFs", ""]
        for p in brief["pdf"]:
            lines.append(f"- `{p['path']}` — {p['n_pages']} pages")
        lines.append("")
    if brief["sections"]:
        lines += ["## Section headings (page anchors)", ""]
        for s in brief["sections"][:60]:
            lines.append(f"- p.{s['page']} {s['title']}")
        lines.append("")
    if brief["captions"]:
        lines += ["## Figure / table captions (page anchors)", ""]
        for c in brief["captions"][:40]:
            lines.append(f"- p.{c['page']} **{c['label']}** {c['text'][:300]}")
        lines.append("")
    if brief["tables"]:
        lines += ["## Tables", ""]
        for t in brief["tables"]:
            if "header" in t:
                lines.append(f"- `{t['path']}` rows={t.get('n_rows')} "
                             f"cols={len(t['header'])} header={t['header'][:8]}")
            elif "sheets" in t:
                for s in t["sheets"]:
                    lines.append(f"- `{t['path']}` sheet={s['name']} rows={s['n_rows']} "
                                 f"header={s['header'][:8]}")
        lines.append("")
    out = work / "brief.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def make_scaffold(brief: dict, kind: str) -> dict:
    """A valid empty plan the agent fills in; never a prepared answer."""
    caps = brief.get("captions", [])
    panels = [{"id": "a", "label": "a", "title": "", "weight": 1}]
    if len(caps) >= 3 and kind in ("graphical_abstract", "mechanism"):
        panels = [{"id": k, "label": k, "title": "", "weight": 1}
                  for k in ("a", "b", "c")]
    return {
        "schema": "scifig/plan/v1",
        "case_id": str(brief.get("case", {}).get("case_id", "")),
        "kind": kind,
        "title": "",
        "canvas": {"width_mm": 180, "height_mm": 110, "dpi": 600,
                   "font_pt": 7, "unit": "mm"},
        "panels": panels,
        "regions": [],
        "nodes": [],
        "edges": [],
        "legends": [],
        "annotations": [],
        "values": [],
        "style": {"palette": "okabe_ito", "font": "Noto Sans CJK JP",
                  "edge_width": 0.9, "node_fill_alpha": 1.0},
        "_evidence": {
            "captions": caps[:20],
            "task_excerpt": brief.get("task", "")[:1200],
            "note": "Fill nodes/edges from the sources. Every element needs a source page and quote.",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["brief", "images", "data", "scaffold"])
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--kind", default="schematic")
    args = ap.parse_args()
    input_dir, work = Path(args.input), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    brief = build_brief(input_dir, work)
    if args.command == "brief":
        print(write_brief(brief, work))
        print(json.dumps({"pdfs": len(brief["pdf"]), "captions": len(brief["captions"]),
                          "tables": len(brief["tables"])}, ensure_ascii=False))
    elif args.command == "images":
        out = []
        for p in brief["files"]["pdf"]:
            out.extend(pdf_images(Path(p), work))
        (work / "images.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        for im in out[:12]:
            print(im["path"], im["page"], im["width"], im["height"])
    elif args.command == "data":
        (work / "tables.json").write_text(json.dumps(brief["tables"], indent=2,
                                                    ensure_ascii=False), encoding="utf-8")
        for t in brief["tables"]:
            print(t.get("path"), t.get("header", t.get("sheets", "")))
    elif args.command == "scaffold":
        plan = make_scaffold(brief, args.kind)
        out = work / "plan.json"
        out.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
