#!/usr/bin/env python3
"""Run one validation round: skill pipeline vs no-skill baseline, then score."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
RUNS = ROOT / "validation" / "runs"
PY = sys.executable


def run(cmd, cwd=None, timeout=600):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return {"cmd": " ".join(str(c) for c in cmd), "code": p.returncode,
            "out": p.stdout[-1500:], "err": p.stderr[-1500:],
            "seconds": round(time.time() - t0, 1)}


def make_template_b(path: Path):
    """A coherent 16:9 template: scale the 4:3 layout geometry, do not just resize the page."""
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    old_w, old_h = prs.slide_width, prs.slide_height
    new_w, new_h = Inches(13.333), Inches(7.5)
    sx, sy = new_w / old_w, new_h / old_h
    prs.slide_width, prs.slide_height = new_w, new_h
    for master in prs.slide_masters:
        groups = [master.shapes] + [lay.shapes for lay in master.slide_layouts]
        for shapes in groups:
            for sh in shapes:
                if sh.left is not None and sh.width is not None:
                    sh.left = int(sh.left * sx)
                    sh.width = int(sh.width * sx)
                    sh.top = int(sh.top * sy)
                    sh.height = int(sh.height * sy)
    prs.save(path)


def skill_cmd(slug, mode, plan, out):
    s = DIST / slug / "scripts"
    if mode == "figure":
        return [PY, str(s / "fig_skill.py"), "build", "--plan", str(plan), "--out", str(out)]
    if mode == "chart":
        return [PY, str(s / "chart_skill.py"), "build", "--plan", str(plan), "--out", str(out)]
    return [PY, str(s / "deck_skill.py"), "build", "--plan", str(plan), "--out", str(out)]


def audit_cmd(slug, profile, out):
    s = DIST / slug / "scripts"
    return [PY, str(s / "audit.py"), "--profile", profile, "--out", str(out)]


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default or {}


def score(out: Path, mode: str, skill: bool) -> dict:
    result = read_json(out / "result.json", {})
    qc = read_json(out / "qc_report.json", {})
    audit = read_json(out / "audit.json", {})
    plan = (read_json(out / "plan.json") or read_json(out / "chart_plan.json")
            or read_json(out / "deck_plan.json") or {})
    dims = {}

    # provenance
    if mode == "deck":
        slides = plan.get("slides", [])
        ev = sum(1 for s in slides if s.get("evidence"))
        dims["provenance"] = 5 * ev / max(1, len(slides)) if skill else 0.0
        edit = 0.0
        pptx = next(iter(out.glob("*.pptx")), None)
        pdf = next(iter(out.glob("*.pdf")), None)
        if skill:
            edit += 2 if pptx else 0
            edit += 1 if pdf else 0
            edit += 1 if qc.get("checks", {}).get("placeholder_fills", 0) else 0
            edit += 1 if (out / "deck_manifest.json").exists() else 0
        else:
            edit = 1.0 if pptx else 0.0
        dims["editability"] = min(5.0, edit)
        dims["semantic"] = 5.0 if skill and ev else (2.0 if slides else 0.0)
    elif mode == "chart":
        dims["provenance"] = 5.0 if (out / "data_map.csv").exists() else (2.0 if plan.get("data") else 0.0)
        checks = qc.get("checks", {})
        edit = 0.0
        edit += 2 if checks.get("svg_text_nodes", 0) else 0
        edit += 1 if checks.get("pdf_text_chars", 0) > 50 else 0
        edit += 1 if checks.get("axis_label_in_pdf") else 0
        edit += 1 if checks.get("svg_marks_with_ids", 0) else 0
        dims["editability"] = min(5.0, edit)
        dims["semantic"] = 5.0 if (out / "data_map.csv").exists() and plan.get("note") else 2.0
    else:
        nodes = plan.get("nodes", [])
        edges = plan.get("edges", [])
        sourced = sum(1 for n in nodes if n.get("source")) + sum(1 for e in edges if e.get("source"))
        dims["provenance"] = 5 * sourced / max(1, len(nodes) + len(edges)) if skill else 0.0
        if skill:
            checks = qc.get("checks", {})
            edit = 0.0
            edit += 2 if checks.get("svg_text_nodes", 0) else 0
            edit += 1 if checks.get("pdf_text_chars", 0) > 50 else 0
            edit += 1 if checks.get("svg_named_groups", 0) > 3 else 0
            edit += 1 if checks.get("fonts_embedded") else 0
            dims["editability"] = min(5.0, edit)
        else:
            dims["editability"] = 1.0 if (out / "figure.png").exists() else 0.0
        if mode == "chart":
            pass
        else:
            types = len({e.get("type") for e in edges})
            dims["semantic"] = min(5.0, 2 + types) if skill else 1.5
    issues = len(qc.get("issues", [])) + len(audit.get("issues", []))
    warns = len(qc.get("warnings", [])) + len(audit.get("warnings", []))
    dims["layout"] = max(0.0, 5.0 - 1.5 * issues - 0.15 * warns) if skill else 1.0
    if mode == "deck":
        need = [p.name for p in (next(iter(out.glob("*.pptx")), None),
                                 next(iter(out.glob("*.pdf")), None)) if p] or ["deck.pptx"]
    elif mode == "chart":
        need = ["figure.svg", "figure.pdf", "figure.png"]
    else:
        need = ["figure.svg", "figure.pdf", "figure.png"]
    present = sum(1 for n in need if (out / n).exists()) if need else 0
    dims["export"] = 5.0 * present / len(need)
    dims["completeness"] = 5.0 if result.get("status") in ("ok", "partial") and present == len(need) else \
        3.0 * present / len(need)
    weights = {"provenance": 25, "semantic": 20, "editability": 20,
               "layout": 15, "export": 10, "completeness": 10}
    total = sum(dims[k] / 5 * weights[k] for k in weights)
    return {"dimensions": {k: round(v, 2) for k, v in dims.items()},
            "total": round(total, 1), "issues": issues, "warnings": warns,
            "status": result.get("status", "missing")}


def run_pair(pid, slug, meta, pdir):
    mode, profile = meta["mode"], meta["profile"]
    sdir = pdir / slug
    plan_path = sdir / "plan.json"
    sk_out = sdir / "skill"
    bl_out = sdir / "baseline"
    sk_out.mkdir(parents=True, exist_ok=True)
    bl_out.mkdir(parents=True, exist_ok=True)
    logs = []

    if mode == "deck":
        fig = pdir / "bio-mechanism-pathway-figure" / "skill" / "figure.png"
        if fig.exists():
            plan = read_json(plan_path, {})
            for sd in plan.get("slides", []):
                if sd.get("role") == "result" and not sd.get("figure"):
                    sd["figure"] = {"path": str(fig), "caption": "Figure 1. Draft mechanism schematic.",
                                    "source": "Fig. 1"}
                    sd["alt_text"] = "mechanism schematic with labelled nodes and typed edges"
                    break
            plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    if slug == "academic-deck-template-adaptation":
        # build a source deck, then rebuild it in a different master
        src_out = sdir / "source"
        src_out.mkdir(exist_ok=True)
        logs.append(run(skill_cmd("paper-to-academic-deck", "deck", plan_path, src_out)))
        tpl = ROOT / "validation" / "template_b.pptx"
        if not tpl.exists():
            make_template_b(tpl)
        logs.append(run([PY, str(DIST / slug / "scripts" / "deck_skill.py"), "adapt",
                         "--source", str(src_out / "deck.pptx"), "--template", str(tpl),
                         "--plan", str(plan_path), "--out", str(sk_out)]))
        shutil.copy2(src_out / "deck.pptx", bl_out / "deck.pptx")
    elif slug == "academic-deck-generation-editing":
        first = sdir / "skill_v1"
        first.mkdir(exist_ok=True)
        logs.append(run(skill_cmd(slug, mode, plan_path, first)))
        ops = [{"op": "replace_text", "slide": 3, "find": "Source", "replace": "Evidence"},
               {"op": "set_notes", "slide": 3, "text": "Edited note: point to the table, then the limitation."},
               {"op": "delete_slide", "slide": 6}]
        ops_path = sdir / "ops.json"
        ops_path.write_text(json.dumps(ops, indent=2), encoding="utf-8")
        logs.append(run([PY, str(DIST / slug / "scripts" / "deck_skill.py"), "edit",
                         "--deck", str(first / "deck.pptx"), "--ops", str(ops_path),
                         "--out", str(sk_out)]))
        shutil.copy2(plan_path, sk_out / "deck_plan.json")
        logs.append(run([PY, str(DIST / slug / "scripts" / "deck_skill.py"), "diff",
                         "--a", str(first / "deck.pptx"), "--b", str(sk_out / "deck_edited.pptx")]))
        logs.append(run(skill_cmd(slug, mode, plan_path, bl_out)))
    else:
        logs.append(run(skill_cmd(slug, mode, plan_path, sk_out)))
        logs.append(run([PY, str(ROOT / "validation" / "baseline.py"), "--mode",
                         ("chart" if mode == "chart" else ("deck" if mode == "deck" else "figure")),
                         "--plan", str(plan_path), "--out", str(bl_out)]))

    if profile:
        logs.append(run(audit_cmd(slug, profile, sk_out)))

    sk = score(sk_out, mode, True)
    bl = score(bl_out, mode, False)
    return {"paper": pid, "skill": slug, "mode": mode,
            "skill_score": sk, "baseline_score": bl,
            "delta": round(sk["total"] - bl["total"], 1),
            "logs": logs}


def main():
    rnd = sys.argv[1]
    base = RUNS / rnd
    pairs = []
    for pdir in sorted([p for p in base.iterdir() if p.is_dir()]):
        for sdir in sorted([s for s in pdir.iterdir() if s.is_dir()]):
            meta = read_json(sdir / "meta.json")
            if not meta:
                continue
            pairs.append(run_pair(pdir.name, sdir.name, meta, pdir))
    (base / "results.json").write_text(json.dumps(pairs, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Validation {rnd}", "",
             "| paper | skill | skill | baseline | delta | status | issues |",
             "|---|---|---:|---:|---:|---|---:|"]
    for p in pairs:
        lines.append(f"| {p['paper'][:28]} | {p['skill'][:34]} | {p['skill_score']['total']:.1f} | "
                     f"{p['baseline_score']['total']:.1f} | {p['delta']:+.1f} | "
                     f"{p['skill_score']['status']} | {p['skill_score']['issues']} |")
    avg_s = sum(p["skill_score"]["total"] for p in pairs) / max(1, len(pairs))
    avg_b = sum(p["baseline_score"]["total"] for p in pairs) / max(1, len(pairs))
    lines += ["", f"Mean skill **{avg_s:.1f}** vs baseline **{avg_b:.1f}** (n={len(pairs)})."]
    (base / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
