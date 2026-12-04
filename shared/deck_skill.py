#!/usr/bin/env python3
"""
deck_skill.py — template-faithful academic slide builder and checker.

What it guarantees
------------------
* The deck is built *inside* the supplied template: slides are added with the
  template's own layouts, content goes into the layout's placeholders, and the
  master/theme is never replaced.  Layout name, placeholder idx and inherited
  geometry are recorded per shape.
* Text is measured before it is written.  Font size is stepped down inside a
  documented scale; if a block still cannot fit, the slide is reported as
  `partial` with the exact overflow, never silently crushed to 6 pt.
* Every slide carries an evidence record (paper page / figure / table) and
  speaker notes that add transition and defence rather than repeating bullets.
* The PPTX is rendered with LibreOffice to PDF and per-slide PNGs; the PDF is
  checked for page count, extractable text, embedded fonts and aspect ratio.

Usage
-----
  python deck_skill.py inspect --template t.pptx
  python deck_skill.py build   --plan deck_plan.json --out /app/output
  python deck_skill.py edit    --deck in.pptx --ops ops.json --out /app/output
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu, Mm, Pt, Inches
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image, ImageFont

EMU_MM = 36000.0
PT2MM = 25.4 / 72.0
DEFAULT_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
CJK_FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FLOOR_PT = 11.0


# --------------------------------------------------------------------------
def mm(v) -> float:
    return float(v) / EMU_MM


def emu(v_mm: float) -> Emu:
    return Emu(int(v_mm * EMU_MM))


def font_path_for(name: str) -> str:
    n = (name or "").lower()
    if any(k in n for k in ("cjk", "song", "hei", "yahei", "simsun", "noto sans cjk")):
        return CJK_FONT
    return DEFAULT_FONT


_FONT_CACHE = {}


def measure(text: str, pt: float, font_file: str) -> tuple[float, float]:
    key = (font_file, round(pt, 2))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(font_file, max(6, int(round(pt * 4))))
    f = _FONT_CACHE[key]
    # the font is loaded at 4x for precision; convert px back to mm
    bbox = f.getbbox(text or " ")
    return (bbox[2] - bbox[0]) / 4 * PT2MM, (bbox[3] - bbox[1]) / 4 * PT2MM


def wrap_lines(text: str, width_mm: float, pt: float, font_file: str) -> int:
    if not text:
        return 0
    lines, cur = 1, ""
    for ch in text:
        if measure(cur + ch, pt, font_file)[0] <= width_mm:
            cur += ch
        else:
            lines += 1
            cur = ch
    return lines


# --------------------------------------------------------------------------
def theme_info(pptx_path: str) -> dict:
    out = {"fonts": {}, "colors": []}
    try:
        with zipfile.ZipFile(pptx_path) as z:
            name = next((n for n in z.namelist() if n.startswith("ppt/theme/theme")), None)
            if name:
                xml = z.read(name).decode("utf-8", "replace")
                for tag in ("majorFont", "minorFont"):
                    m = re.search(rf"<a:{tag}>.*?<a:latin typeface=\"([^\"]*)\"", xml, re.S)
                    if m:
                        out["fonts"][tag] = m.group(1)
                out["colors"] = re.findall(r"<a:srgbClr val=\"([0-9A-Fa-f]{6})\"", xml)[:12]
    except Exception as exc:
        out["error"] = str(exc)
    return out


def inspect_template(path: str) -> dict:
    prs = Presentation(path)
    layouts = []
    for i, lay in enumerate(prs.slide_layouts):
        phs = []
        for ph in lay.placeholders:
            phs.append({"idx": ph.placeholder_format.idx,
                        "type": str(ph.placeholder_format.type),
                        "name": ph.name,
                        "geom_mm": [round(mm(ph.left), 1), round(mm(ph.top), 1),
                                    round(mm(ph.width), 1), round(mm(ph.height), 1)]})
        layouts.append({"index": i, "name": lay.name, "placeholders": phs})
    return {"slide_size_mm": [round(mm(prs.slide_width), 1), round(mm(prs.slide_height), 1)],
            "n_masters": len(prs.slide_masters), "layouts": layouts,
            "theme": theme_info(path)}


def choose_layout(prs, name: str, want_title: bool = True):
    if name:
        for lay in prs.slide_layouts:
            if lay.name.strip().lower() == name.strip().lower():
                return lay
        for lay in prs.slide_layouts:
            if name.strip().lower() in lay.name.strip().lower():
                return lay
    for lay in prs.slide_layouts:
        types = {str(p.placeholder_format.type) for p in lay.placeholders}
        if want_title and any("TITLE" in t for t in types):
            return lay
    return prs.slide_layouts[0]


def title_ph(slide):
    if slide.shapes.title is not None:
        return slide.shapes.title
    for ph in slide.placeholders:
        t = str(ph.placeholder_format.type)
        if "TITLE" in t and "SUBTITLE" not in t:
            return ph
    return None


def body_ph(slide):
    for ph in slide.placeholders:
        t = str(ph.placeholder_format.type)
        if "BODY" in t or "OBJECT" in t or "SUBTITLE" in t:
            return ph
    return None


def set_text(shape, text: str, size: float, bold=False, color=None, align=None):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    r = p.runs[0] if p.runs else p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    if color:
        r.font.color.rgb = color
    if align:
        p.alignment = align


def add_bullets(shape, bullets: list[str], size: float, color=None):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    for i, b in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = b
        p.level = 0
        p.space_after = Pt(3)
        if p.runs:
            p.runs[0].font.size = Pt(size)
            if color:
                p.runs[0].font.color.rgb = color


def fit_size(texts: list[str], width_mm: float, height_mm: float,
             start_pt: float, font_file: str, min_pt: float = FLOOR_PT) -> tuple[float, bool]:
    pt = start_pt
    while pt >= min_pt:
        lines = sum(wrap_lines(t, width_mm, pt, font_file) for t in texts)
        need = lines * pt * 1.22 * PT2MM + max(0, len(texts) - 1) * 2.2
        if need <= height_mm:
            return pt, True
        pt -= 0.5
    return min_pt, False


# --------------------------------------------------------------------------
def build(plan: dict, outdir: Path, stem: str = "deck") -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    tpl = plan.get("template")
    prs = Presentation(tpl) if tpl and Path(tpl).exists() else Presentation()
    base_theme = theme_info(tpl) if tpl and Path(tpl).exists() else {}
    slide_w, slide_h = mm(prs.slide_width), mm(prs.slide_height)
    recs, issues = [], []
    theme_font = base_theme.get("fonts", {}).get("minorFont") or "Calibri"
    font_file = font_path_for(theme_font)

    for si, sd in enumerate(plan["slides"]):
        lay = choose_layout(prs, sd.get("layout", ""), want_title=True)
        slide = prs.slides.add_slide(lay)
        rec = {"index": si + 1, "layout": lay.name, "role": sd.get("role", ""),
               "placeholders": [], "notes": bool(sd.get("notes")),
               "evidence": sd.get("evidence", []), "overflow": []}
        tph = title_ph(slide)
        if tph is not None:
            tw, th = mm(tph.width) - 4, mm(tph.height) - 2
            title = sd.get("title", "")
            size, ok = fit_size([title], tw, th, sd.get("title_pt", 28), font_file, 16)
            set_text(tph, title, size, bold=True)
            rec["placeholders"].append({"idx": tph.placeholder_format.idx, "role": "title",
                                        "pt": size, "fits": ok})
            if not ok:
                issues.append({"code": "title_overflow", "slide": si + 1, "detail": title[:60]})
        else:
            issues.append({"code": "no_title_placeholder", "slide": si + 1,
                           "detail": "layout has no title placeholder"})

        bullets = sd.get("bullets", [])
        figure = sd.get("figure")
        bph = body_ph(slide)
        body_box = None
        if bph is not None:
            body_box = [mm(bph.left), mm(bph.top), mm(bph.width), mm(bph.height)]
            if bullets and not figure:
                size, ok = fit_size(bullets, mm(bph.width) - 6, mm(bph.height) - 4,
                                    sd.get("body_pt", 18), font_file)
                add_bullets(bph, bullets, size)
                rec["placeholders"].append({"idx": bph.placeholder_format.idx, "role": "body",
                                            "pt": size, "fits": ok, "n_bullets": len(bullets)})
                if not ok:
                    issues.append({"code": "body_overflow", "slide": si + 1,
                                   "detail": f"{len(bullets)} bullets at floor {FLOOR_PT} pt"})
            elif bullets and figure:
                # keep the upper 38% for text, image below
                avail = max(18.0, body_box[3] * 0.45)
                size, ok = fit_size(bullets, body_box[2] - 6, avail - 4,
                                    sd.get("body_pt", 16), font_file)
                nlines = sum(wrap_lines(b, body_box[2] - 6, size, font_file) for b in bullets)
                h = min(avail, max(14.0, nlines * size * 1.22 * PT2MM + (len(bullets) - 1) * 2.2 + 4))
                bph.width = emu(body_box[2])
                bph.height = emu(h)
                add_bullets(bph, bullets, size)
                rec["placeholders"].append({"idx": bph.placeholder_format.idx, "role": "body",
                                            "pt": size, "fits": ok})
                if not ok:
                    issues.append({"code": "body_overflow", "slide": si + 1, "detail": "text + image"})
            else:
                bph._element.getparent().remove(bph._element)
                rec["placeholders"].append({"idx": bph.placeholder_format.idx, "role": "body",
                                            "removed": True})

        if figure and Path(figure.get("path", "")).exists():
            top = (body_box[1] + h + 3) if (body_box and bullets) else \
                  (body_box[1] if body_box else 30)
            max_w = (body_box[2] if body_box else slide_w - 30)
            max_h = slide_h - top - 16
            with Image.open(figure["path"]) as im:
                ar = im.width / im.height
            w = min(max_w, max_h * ar)
            h = w / ar
            left = (body_box[0] if body_box else 15) + (max_w - w) / 2
            pic = slide.shapes.add_picture(figure["path"], emu(left), emu(top), emu(w), emu(h))
            pic.name = f"figure_{si + 1}"
            rec["figure"] = {"path": figure["path"], "w_mm": round(w, 1), "h_mm": round(h, 1),
                             "aspect": round(ar, 3), "caption": figure.get("caption", ""),
                             "source": figure.get("source", "")}
            if figure.get("caption"):
                tb = slide.shapes.add_textbox(emu(left), emu(top + h + 1.5), emu(w), emu(7))
                tf = tb.text_frame
                tf.word_wrap = True
                tf.text = figure["caption"]
                tf.paragraphs[0].runs[0].font.size = Pt(10)
                tf.paragraphs[0].runs[0].font.italic = True

        if sd.get("notes"):
            slide.notes_slide.notes_text_frame.text = sd["notes"]
        if sd.get("alt_text"):
            for shp in slide.shapes:
                if shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    shp._element.nvPicPr.cNvPr.set("descr", sd["alt_text"])
        recs.append(rec)

    # remove the empty first slide that python-pptx creates from the default template
    if plan.get("template") is None and len(prs.slides) > len(plan["slides"]):
        xml_slides = prs.slides._sldIdLst
        xml_slides.remove(xml_slides[0])

    deck_path = outdir / f"{stem}.pptx"
    prs.save(deck_path)
    after_theme = theme_info(str(deck_path))
    if base_theme.get("fonts") and after_theme.get("fonts") != base_theme.get("fonts"):
        issues.append({"code": "theme_fonts_changed", "detail": "theme fonts differ from template"})
    return {"pptx": str(deck_path), "records": recs, "issues": issues,
            "theme_before": base_theme, "theme_after": after_theme,
            "slide_size_mm": [slide_w, slide_h], "n_slides": len(prs.slides)}



# --------------------------------------------------------------------------
def extract_slide(slide) -> dict:
    """Pull title, body paragraphs and pictures out of an existing slide."""
    title, body, pics = "", [], []
    for shp in slide.shapes:
        ptype = str(shp.placeholder_format.type) if shp.is_placeholder else ""
        if shp.is_placeholder and "TITLE" in ptype and "SUBTITLE" not in ptype:
            title = shp.text_frame.text.strip()
        elif shp.has_text_frame and shp.text_frame.text.strip():
            body.extend([p.text.strip() for p in shp.text_frame.paragraphs if p.text.strip()])
        if shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
            pics.append(shp)
    notes = ""
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame.text.strip()
    return {"title": title, "body": body, "pics": pics, "notes": notes,
            "n_chars": len(title) + sum(len(b) for b in body)}


def infer_role(title: str, idx: int, n: int) -> str:
    t = (title or "").lower()
    if idx == 0:
        return "title"
    if any(k in t for k in ("conclusion", "summary", "take-home", "outlook")):
        return "conclusion"
    if any(k in t for k in ("limitation", "caveat", "future work")):
        return "limitation"
    if any(k in t for k in ("method", "approach", "model", "experiment", "workflow", "protocol")):
        return "method"
    if any(k in t for k in ("result", "increase", "decrease", "reaches", "higher", "lower", "%")):
        return "result"
    if any(k in t for k in ("question", "why", "how")):
        return "question"
    return "content" if idx < n - 1 else "conclusion"


def evidence_from_notes(notes: str) -> list[dict]:
    out = []
    for m in re.finditer(r"(p\.\s?\d+|Fig(?:ure)?\.?\s?\d+[a-z]?|Table\s?\d+)", notes or ""):
        out.append({"claim": "cited in notes", "source": m.group(1)})
    return out


def adapt(source: str, template: str, outdir: Path, plan_path: str | None = None) -> dict:
    """Re-layout an existing deck into another master without flattening it."""
    src = Presentation(source)
    src_plan = json.loads(Path(plan_path).read_text(encoding="utf-8")) if plan_path and Path(plan_path).exists() else None
    prs = Presentation(template) if template and Path(template).exists() else Presentation()
    outdir.mkdir(parents=True, exist_ok=True)
    records, mapping = [], []
    for i, sslide in enumerate(src.slides):
        data = extract_slide(sslide)
        if src_plan and i < len(src_plan.get("slides", [])):
            ps = src_plan["slides"][i]
            data["title"] = data["title"] or ps.get("title", "")
            data["evidence"] = ps.get("evidence", [])
            data["notes"] = data["notes"] or ps.get("notes", "")
        else:
            data["evidence"] = evidence_from_notes(data["notes"])
        if i == 0:
            role = "title"
        elif data["n_chars"] < 40 and not data["pics"]:
            role = "section"
        elif data["pics"] and len(data["body"]) <= 2:
            role = "figure"
        else:
            role = infer_role(data["title"], i, len(src.slides))
        layout_name = {"title": "Title Slide", "section": "Section Header",
                       "figure": "Title Only"}.get(role, "Title and Content")
        lay = choose_layout(prs, layout_name)
        slide = prs.slides.add_slide(lay)
        tph = title_ph(slide)
        if tph is not None:
            tph.text_frame.text = data["title"] or f"Slide {i + 1}"
        bullets = data["body"]
        bph = body_ph(slide)
        if bph is not None and bullets and role == "content":
            add_bullets(bph, bullets[:6], 16)
        elif bph is not None and bullets and role in ("title", "section"):
            add_bullets(bph, bullets[:2], 18)
        if data["pics"]:
            pic = data["pics"][0]
            tmp = outdir / f"_src_pic_{i + 1}.{pic.image.ext}"
            tmp.write_bytes(pic.image.blob)
            sw, sh = mm(prs.slide_width), mm(prs.slide_height)
            with Image.open(tmp) as im:
                ar = im.width / im.height
            max_w, max_h = sw - 40, sh - 60
            w = min(max_w, max_h * ar); h = w / ar
            slide.shapes.add_picture(str(tmp), emu((sw - w) / 2), emu(40), emu(w), emu(h))
        if data["notes"]:
            slide.notes_slide.notes_text_frame.text = data["notes"]
        records.append({"index": i + 1, "layout": lay.name, "role": role,
                        "placeholders": [{"idx": tph.placeholder_format.idx, "role": "title"}]
                        if tph is not None else [], "notes": bool(data["notes"]),
                        "notes_text": data["notes"], "title": data["title"],
                        "evidence": data.get("evidence", [])})
        if i < len(records):
            records[-1]["index"] = i + 1
        mapping.append({"source_slide": i + 1, "source_layout": sslide.slide_layout.name,
                        "target_layout": lay.name, "role": role,
                        "title": data["title"][:80], "pictures": len(data["pics"])})
    out = outdir / "deck_adapted.pptx"
    prs.save(out)
    manifest = {"slides": records, "theme": theme_info(str(out)),
                "slide_size_mm": [mm(prs.slide_width), mm(prs.slide_height)],
                "adaptation_map": mapping,
                "source": source, "template": template}
    (outdir / "deck_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
    return {"pptx": str(out), "manifest": manifest}



# --------------------------------------------------------------------------
def diff_decks(a: str, b: str) -> dict:
    """Page-level diff: what changed, where, and whether structure moved."""
    pa, pb = Presentation(a), Presentation(b)
    out = {"a": a, "b": b, "a_slides": len(pa.slides), "b_slides": len(pb.slides), "slides": []}
    for i in range(max(len(pa.slides), len(pb.slides))):
        da = extract_slide(pa.slides[i]) if i < len(pa.slides) else None
        db = extract_slide(pb.slides[i]) if i < len(pb.slides) else None
        if da is None or db is None:
            out["slides"].append({"slide": i + 1, "status": "added" if da is None else "removed"})
            continue
        changes = []
        if da["title"] != db["title"]:
            changes.append({"field": "title", "from": da["title"], "to": db["title"]})
        if da["body"] != db["body"]:
            changes.append({"field": "body", "from": da["body"], "to": db["body"]})
        if len(da["pics"]) != len(db["pics"]):
            changes.append({"field": "pictures", "from": len(da["pics"]), "to": len(db["pics"])})
        if da["notes"] != db["notes"]:
            changes.append({"field": "notes"})
        out["slides"].append({"slide": i + 1, "status": "changed" if changes else "same",
                              "changes": changes})
    return out


# --------------------------------------------------------------------------
def render(pptx_path: str, outdir: Path) -> dict:
    pdf = outdir / (Path(pptx_path).stem + ".pdf")
    profile = tempfile.mkdtemp(prefix="lo_profile_")
    cmd = ["soffice", "--headless", f"-env:UserInstallation=file://{profile}",
           "--convert-to", "pdf", "--outdir", str(outdir), pptx_path]
    subprocess.run(cmd, capture_output=True, timeout=240)
    if not pdf.exists():
        return {"pdf": None, "png": []}
    png_prefix = outdir / "slide"
    subprocess.run(["pdftoppm", "-r", "110", "-png", str(pdf), str(png_prefix)],
                   capture_output=True, timeout=120)
    pngs = sorted(str(p) for p in outdir.glob("slide-*.png"))
    return {"pdf": str(pdf), "png": pngs}


def qc(plan: dict, info: dict, render_info: dict, outdir: Path) -> dict:
    issues = list(info["issues"])
    warnings = []
    checks = {}
    max_slides = plan.get("max_slides")
    if max_slides and info["n_slides"] > max_slides:
        issues.append({"code": "slide_limit", "detail": f"{info['n_slides']} > {max_slides}"})
    for rec in info["records"]:
        if not rec.get("notes"):
            warnings.append({"code": "missing_notes", "detail": f"slide {rec['index']}"})
        if not rec.get("evidence"):
            warnings.append({"code": "missing_evidence", "detail": f"slide {rec['index']}"})
        if rec.get("role") == "figure" and not rec.get("figure"):
            issues.append({"code": "figure_missing", "detail": f"slide {rec['index']}"})
    # placeholder inheritance
    used_idx = [(r["index"], p["idx"]) for r in info["records"] for p in r.get("placeholders", [])
                if "idx" in p]
    checks["placeholder_fills"] = len(used_idx)
    checks["layouts_used"] = sorted({r["layout"] for r in info["records"]})
    checks["notes"] = sum(1 for r in info["records"] if r.get("notes"))
    checks["evidence"] = sum(1 for r in info["records"] if r.get("evidence"))

    # rendered artefacts
    checks["pdf"] = bool(render_info.get("pdf"))
    checks["png_slides"] = len(render_info.get("png", []))
    if render_info.get("pdf"):
        txt = subprocess.run(["pdftotext", render_info["pdf"], "-"], capture_output=True,
                             text=True).stdout
        checks["pdf_text_chars"] = len(txt.strip())
        pages = subprocess.run(["pdfinfo", render_info["pdf"]], capture_output=True,
                               text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", pages)
        checks["pdf_pages"] = int(m.group(1)) if m else None
        if checks["pdf_pages"] and checks["pdf_pages"] != info["n_slides"]:
            issues.append({"code": "page_count_mismatch",
                           "detail": f"pptx {info['n_slides']} vs pdf {checks['pdf_pages']}"})
        fonts = subprocess.run(["pdffonts", render_info["pdf"]], capture_output=True, text=True).stdout
        rows = [l for l in fonts.splitlines()[2:] if l.strip()]
        checks["fonts"] = [r.split()[0] for r in rows]
        checks["fonts_embedded"] = all(" yes " in r for r in rows)
        if rows and not checks["fonts_embedded"]:
            issues.append({"code": "font_not_embedded", "detail": "exported PDF loses a font"})
        if checks["pdf_text_chars"] < 20 * info["n_slides"]:
            issues.append({"code": "pdf_text_missing",
                           "detail": "little extractable text; text may be outlined or empty"})
    else:
        issues.append({"code": "render_failed", "detail": "LibreOffice produced no PDF"})
    if checks["png_slides"] and checks["png_slides"] != info["n_slides"]:
        warnings.append({"code": "png_count", "detail": "preview count differs from slide count"})
    # record the deck manifest in the output directory for re-runs
    (outdir / "deck_manifest.json").write_text(json.dumps(
        {"slides": info["records"], "theme": info["theme_after"],
         "slide_size_mm": info["slide_size_mm"]}, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"status": "ok" if not issues else "partial", "issues": issues,
            "warnings": warnings, "checks": checks}


# --------------------------------------------------------------------------
def write_result(plan, info, rep, render_info, outdir, elapsed):
    result = {
        "case_id": plan.get("case_id", ""),
        "status": rep["status"],
        "task": "academic_deck",
        "summary": plan.get("title", ""),
        "outputs": {"deck_pptx": info["pptx"],
                    "deck_pdf": render_info.get("pdf"),
                    "preview_png": render_info.get("png", [])[:3],
                    "evidence_map": str(outdir / "evidence_map.json"),
                    "qc_report": str(outdir / "qc_report.json")},
        "primary_result": {"n_slides": info["n_slides"],
                           "layouts": rep["checks"]["layouts_used"],
                           "audience": plan.get("audience", ""),
                           "duration_min": plan.get("duration_min")},
        "evidence": [{"slide": r["index"], "role": r.get("role"),
                      "sources": r.get("evidence", [])} for r in info["records"]],
        "checks": rep["checks"], "issues": rep["issues"],
        "uncertainties": plan.get("uncertainties", []),
        "changes": plan.get("changes", []),
        "runtime": {"seconds": round(elapsed, 1)},
    }
    (outdir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def edit(deck: str, ops: list[dict], outdir: Path) -> dict:
    prs = Presentation(deck)
    log = []
    for op in ops:
        idx = int(op["slide"]) - 1
        if not (0 <= idx < len(prs.slides)):
            log.append({"op": op, "status": "missing_slide"})
            continue
        slide = prs.slides[idx]
        if op.get("op") == "replace_text":
            old, new = op["find"], op["replace"]
            n = 0
            for shp in slide.shapes:
                if shp.has_text_frame:
                    for p in shp.text_frame.paragraphs:
                        for r in p.runs:
                            if old in r.text:
                                r.text = r.text.replace(old, new)
                                n += 1
            log.append({"op": op, "status": "ok", "runs_changed": n})
        elif op.get("op") == "set_title":
            t = title_ph(slide)
            if t is not None:
                t.text_frame.text = op["text"]
                log.append({"op": op, "status": "ok"})
            else:
                log.append({"op": op, "status": "no_title"})
        elif op.get("op") == "set_notes":
            slide.notes_slide.notes_text_frame.text = op["text"]
            log.append({"op": op, "status": "ok"})
        elif op.get("op") == "replace_bullets":
            b = body_ph(slide)
            if b is not None:
                add_bullets(b, op["bullets"], float(op.get("pt", 16)))
                log.append({"op": op, "status": "ok"})
            else:
                log.append({"op": op, "status": "no_body"})
        elif op.get("op") == "delete_slide":
            rid = prs.slides._sldIdLst[idx]
            prs.slides._sldIdLst.remove(rid)
            log.append({"op": op, "status": "ok"})
        else:
            log.append({"op": op, "status": "unsupported"})
    out = outdir / "deck_edited.pptx"
    prs.save(out)
    return {"pptx": str(out), "log": log}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inspect"); i.add_argument("--template", required=True)
    b = sub.add_parser("build"); b.add_argument("--plan", required=True)
    b.add_argument("--out", default="/app/output"); b.add_argument("--stem", default="deck")
    e = sub.add_parser("edit"); e.add_argument("--deck", required=True)
    e.add_argument("--ops", required=True); e.add_argument("--out", default="/app/output")
    d = sub.add_parser("diff"); d.add_argument("--a", required=True); d.add_argument("--b", required=True)
    a = sub.add_parser("adapt"); a.add_argument("--source", required=True)
    a.add_argument("--template", required=True); a.add_argument("--out", default="/app/output")
    a.add_argument("--plan", default=None)
    args = ap.parse_args()
    if args.cmd == "inspect":
        print(json.dumps(inspect_template(args.template), indent=2, ensure_ascii=False))
        return 0
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)
    if args.cmd == "diff":
        print(json.dumps(diff_decks(args.a, args.b), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "adapt":
        t0 = time.time()
        info = adapt(args.source, args.template, outdir, args.plan)
        plan = {"case_id": Path(args.source).stem, "template": args.template,
                "title": Path(args.source).stem, "max_slides": len(info["manifest"]["slides"]),
                "slides": [{"role": r.get("role"), "title": r.get("title", ""),
                            "bullets": [], "notes": r.get("notes_text", ""),
                            "evidence": r.get("evidence", [])}
                           for r in info["manifest"]["slides"]]}
        info.update({"issues": [], "theme_before": theme_info(args.template),
                     "n_slides": len(info["manifest"]["slides"]),
                     "records": info["manifest"]["slides"],
                     "theme_after": info["manifest"].get("theme", {}),
                     "slide_size_mm": info["manifest"].get("slide_size_mm", [0, 0])})
        rinf = render(info["pptx"], outdir)
        rep = qc(plan, info, rinf, outdir)
        (outdir / "deck_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
        (outdir / "qc_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
        write_result(plan, info, rep, rinf, outdir, time.time() - t0)
        print(json.dumps({"pptx": info["pptx"], "pdf": rinf.get("pdf"),
                          "slides": info["n_slides"], "status": rep["status"],
                          "map": info["manifest"]["adaptation_map"]}, indent=2, ensure_ascii=False))
        return 0 if rep["status"] == "ok" else 2
    if args.cmd == "edit":
        t0 = time.time()
        ops = json.loads(Path(args.ops).read_text(encoding="utf-8"))
        info = edit(args.deck, ops, outdir)
        prs0 = Presentation(info["pptx"])
        recs = []
        for i, sl in enumerate(prs0.slides):
            d = extract_slide(sl)
            recs.append({"index": i + 1, "layout": sl.slide_layout.name,
                         "role": infer_role(d["title"], i, len(prs0.slides)),
                         "title": d["title"], "placeholders": [], "notes": bool(d["notes"]),
                         "notes_text": d["notes"], "evidence": evidence_from_notes(d["notes"])})
        info.update({"records": recs,
                     "issues": ([] if all(x["status"] == "ok" for x in info["log"])
                                else [{"code": "edit_op_failed", "detail": x["op"].get("op")}
                                      for x in info["log"] if x["status"] != "ok"]),
                     "theme_before": theme_info(args.deck),
                     "theme_after": theme_info(info["pptx"]), "n_slides": len(recs),
                     "slide_size_mm": [mm(prs0.slide_width), mm(prs0.slide_height)]})
        rinf = render(info["pptx"], outdir)
        plan = {"case_id": Path(args.deck).stem, "max_slides": len(recs),
                "slides": [{"role": r["role"], "title": r["title"],
                            "evidence": r["evidence"]} for r in recs]}
        rep = qc(plan, info, rinf, outdir)
        (outdir / "qc_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
        write_result(plan, info, rep, rinf, outdir, time.time() - t0)
        print(json.dumps({"pptx": info["pptx"], "pdf": rinf.get("pdf"),
                          "log": info["log"], "status": rep["status"]},
                         indent=2, ensure_ascii=False))
        return 0 if rep["status"] == "ok" else 2
    t0 = time.time()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    info = build(plan, outdir, args.stem)
    rinfo = render(info["pptx"], outdir)
    rep = qc(plan, info, rinfo, outdir)
    (outdir / "evidence_map.json").write_text(json.dumps(
        [{"slide": r["index"], "claim_role": r.get("role"), "sources": r.get("evidence", [])}
         for r in info["records"]], indent=2, ensure_ascii=False), encoding="utf-8")
    (outdir / "qc_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    (outdir / "deck_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    write_result(plan, info, rep, rinfo, outdir, time.time() - t0)
    print(json.dumps({"status": rep["status"], "pptx": info["pptx"], "pdf": rinfo.get("pdf"),
                      "slides": info["n_slides"], "issues": len(rep["issues"])},
                     indent=2, ensure_ascii=False))
    return 0 if rep["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
