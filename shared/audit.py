#!/usr/bin/env python3
"""
audit.py — task-specific scientific audit that sits on top of the generic QC.

`fig_skill.py`/`chart_skill.py`/`deck_skill.py` check geometry, exports and
text.  This module checks whether the *content* obeys the rules of the
particular challenge: pathway semantics, apparatus step order, the four beats
of a graphical abstract, the narrative arc of a talk, template inheritance.

Usage
-----
  python audit.py --profile mechanism --plan plan.json --out /app/output
  python audit.py --profile deck-template --out /app/output

Exit code 0 = pass, 2 = blocking findings, 1 = bad invocation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MIN_NODES = {"schematic": 4, "mechanism": 5, "apparatus": 4, "graphical": 4, "chart": 1}
ALLOWED_EDGE = {
    "schematic": {"contain", "sequence", "flow", "signal", "activate", "inhibit", "bind", "feedback"},
    "mechanism": {"activate", "inhibit", "bind", "modify", "transport", "express", "catalyze", "feedback"},
    "apparatus": {"flow", "sequence", "signal", "feedback"},
    "graphical": {"activate", "inhibit", "bind", "modify", "transport", "flow", "sequence", "signal"},
}
ICONS = {"pump", "valve", "flask", "furnace", "reactor", "sensor", "balance", "computer", "cell", "molecule"}


def load(path: Path, default=None):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def src(el):
    s = el.get("source")
    if isinstance(s, list) and s:
        s = s[0]
    return s if isinstance(s, dict) and (s.get("page") or s.get("quote") or s.get("file")) else None


def add(res, level, code, detail):
    res[level].append({"code": code, "detail": detail})


# --------------------------------------------------------------------------
def audit_figure(plan: dict, profile: str, res: dict):
    nodes, edges = plan.get("nodes", []), plan.get("edges", [])
    if len(nodes) < MIN_NODES.get(profile, 3):
        add(res, "issues", "too_few_entities",
            f"{len(nodes)} entities; this task needs at least {MIN_NODES.get(profile, 3)}")
    if not plan.get("title") and not plan.get("caption"):
        add(res, "warnings", "no_caption", "figure has no title or caption")

    # provenance and inferred flags
    missing = [n["id"] for n in nodes if n.get("kind") != "region" and not src(n) and not n.get("inferred")]
    missing += [e["id"] for e in edges if not src(e) and not e.get("inferred")]
    if missing:
        add(res, "issues", "unsourced_elements", ", ".join(missing[:12]))
    inferred = [n["id"] for n in nodes if n.get("inferred")] + [e["id"] for e in edges if e.get("inferred")]
    if inferred:
        add(res, "warnings", "inferred_elements",
            f"{len(inferred)} elements are marked inferred and must be disclosed in result.json")

    # isolated nodes
    deg = {n["id"]: 0 for n in nodes}
    for e in edges:
        deg[e["from"]] = deg.get(e["from"], 0) + 1
        deg[e["to"]] = deg.get(e["to"], 0) + 1
    isolated = [k for k, v in deg.items() if v == 0 and
                next(n for n in nodes if n["id"] == k).get("kind") not in ("region", "note")]
    if isolated:
        add(res, "warnings", "isolated_entities", ", ".join(isolated))

    allowed = ALLOWED_EDGE.get(profile)
    if allowed:
        bad = sorted({e.get("type", "signal") for e in edges} - allowed)
        if bad:
            add(res, "issues", "edge_type_not_allowed", ", ".join(bad))

    if profile == "mechanism":
        types = {e.get("type") for e in edges}
        if not ({"inhibit", "modify", "transport"} & types):
            add(res, "warnings", "flat_mechanism",
                "only activation-like edges; confirm the source really has no inhibition/modification")
        for e in edges:
            if e.get("type") in ("modify", "transport") and not e.get("label"):
                add(res, "issues", "unlabelled_modification",
                    f"{e['id']}: state the modification (P, Ub, ...) or cargo")
        if len(nodes) >= 6 and not plan.get("regions"):
            add(res, "warnings", "no_compartments",
                "mechanism has no compartment regions; localisation is part of the claim")
        transmembrane = [n for n in nodes if n.get("shape") == "transmembrane"]
        if transmembrane and not plan.get("membranes"):
            add(res, "issues", "receptor_without_membrane",
                "transmembrane protein is drawn without a membrane band")
        for n in nodes:
            if n.get("kind") in ("gene", "protein") and n.get("italic") is None:
                add(res, "warnings", "naming_not_marked",
                    f"{n['id']}: set italic=true for gene symbols, false for proteins")

    if profile == "apparatus":
        steps = [n for n in nodes if n.get("kind") == "step"
                 and (n.get("step") is not None or re.match(r"\s*\d+", str(n.get("label", ""))))]
        nums = []
        for n in steps:
            m = re.match(r"\s*(\d+)", str(n.get("label", "")))
            nums.append(int(m.group(1)) if m else int(n["step"]))
        if nums and sorted(nums) != list(range(1, len(nums) + 1)):
            add(res, "issues", "step_numbers_not_contiguous", str(sorted(nums)))
        seq = [e for e in edges if e.get("type") == "sequence"]
        if steps and len(seq) < len(steps) - 1:
            add(res, "warnings", "sequence_incomplete",
                f"{len(steps)} steps but {len(seq)} sequence edges")
        # flow graph connectivity (undirected), restricted to non-step units of the
        # same panel; the route panel is a separate chain and must not be merged.
        panel0 = nodes[0].get("panel") if nodes else None
        dev = [n for n in nodes if n.get("panel") == panel0 and n.get("kind") != "phase"]
        dev_ids = {n["id"] for n in dev}
        adj = {n["id"]: set() for n in dev}
        for e in edges:
            if e["from"] in dev_ids and e["to"] in dev_ids:
                adj[e["from"]].add(e["to"]); adj[e["to"]].add(e["from"])
        seen, stack = set(), [dev[0]["id"]] if dev else []
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u); stack.extend(adj[u] - seen)
        if dev and len(seen) < len(dev):
            add(res, "issues", "disconnected_apparatus",
                f"{len(dev) - len(seen)} units are not connected to the main flow")
        for n in nodes:
            if n.get("icon") and n["icon"] not in ICONS:
                add(res, "warnings", "unknown_icon", f"{n['id']}: {n['icon']}")

    if profile == "schematic":
        for e in edges:
            if e.get("type") == "contain":
                add(res, "warnings", "containment_as_edge",
                    f"{e['id']}: use a region for containment so the enclosure is visible")
        levels = [n.get("level") for n in nodes if n.get("level") is not None]
        if levels and len(set(levels)) < 2:
            add(res, "warnings", "flat_hierarchy", "all entities sit on one level")
        for e in edges:
            a = next((n for n in nodes if n["id"] == e["from"]), None)
            b = next((n for n in nodes if n["id"] == e["to"]), None)
            if a and b and a.get("level") is not None and b.get("level") is not None:
                if b["level"] <= a["level"] and e.get("type") not in ("feedback", "inhibit"):
                    add(res, "issues", "hierarchy_direction",
                        f"{e['id']}: target level {b['level']} is not below source {a['level']}")

    if profile == "graphical":
        beats = plan.get("beats", {})
        for b in ("problem", "method", "result", "conclusion"):
            if not beats.get(b):
                add(res, "issues", "missing_beat", b)
        if len(plan.get("panels", [])) > 4:
            add(res, "warnings", "too_many_panels", "graphical abstract should stay at 3–4 panels")
        words = sum(len(re.findall(r"\w+", str(n.get("label", "")) + " " + str(n.get("sub", ""))))
                    for n in nodes)
        if words > 90:
            add(res, "warnings", "too_much_text",
                f"{words} words on the figure; move detail to the caption")


def audit_deck(plan: dict, profile: str, res: dict, out: Path):
    slides = plan.get("slides", [])
    if not slides:
        add(res, "issues", "no_slides", "deck plan is empty")
        return
    roles = [s.get("role", "") for s in slides]
    if profile in ("deck", "deck-talk"):
        present = set(roles)
        if "question" in present:
            present.add("problem")
        for need in ("problem", "method", "result"):
            if need not in present:
                add(res, "issues", "missing_story_role", need)
    if profile == "deck-talk":
        for key in ("audience", "duration_min", "goal"):
            if not plan.get(key):
                add(res, "issues", "missing_audience_brief", key)
        qa = [s for s in slides if s.get("role") in ("qa", "backup")]
        if len(qa) < 2:
            add(res, "issues", "thin_qa", f"{len(qa)} Q&A/backup slides; prepare at least 2")
        total = sum(float(s.get("seconds", 0)) for s in slides)
        if plan.get("duration_min") and total:
            budget = float(plan["duration_min"]) * 60
            if abs(total - budget) > 0.25 * budget:
                add(res, "issues", "time_budget_mismatch",
                    f"slide seconds sum to {total:.0f}, talk is {budget:.0f}")
    for si, s in enumerate(slides):
        n = s.get("index") or (si + 1)
        if not s.get("evidence") and s.get("role") not in ("title", "section", "qa"):
            add(res, "issues", "slide_without_evidence", f"slide {n} ({s.get('role')})")
        notes = (s.get("notes") or "").strip()
        bullets = " ".join(s.get("bullets", []))
        if s.get("role") not in ("title", "section") and len(notes) < 15:
            add(res, "warnings", "thin_notes", f"slide {n}")
        if notes and notes == bullets:
            add(res, "issues", "notes_repeat_bullets", f"slide {n}")
        if s.get("role") == "result" and not s.get("figure"):
            add(res, "warnings", "result_without_figure",
                f"slide {n}: a result page without a figure/table loses the evidence")
        if s.get("figure") and not s["figure"].get("source"):
            add(res, "issues", "figure_without_source", f"slide {n}")
        if s.get("figure") and not s["figure"].get("caption"):
            add(res, "warnings", "figure_without_caption", f"slide {n}")
    if profile == "deck-template":
        manifest = load(out / "deck_manifest.json", {}) or {}
        tpl = plan.get("template")
        if tpl and Path(tpl).exists():
            try:
                from pptx import Presentation
                names = {l.name for l in Presentation(tpl).slide_layouts}
            except Exception:
                names = set()
            used = {r.get("layout") for r in manifest.get("slides", [])}
            if names and not used <= names:
                add(res, "issues", "layout_not_in_template", ", ".join(sorted(used - names)))


# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True,
                    choices=["schematic", "chart", "mechanism", "apparatus", "graphical",
                             "deck", "deck-template", "deck-talk"])
    ap.add_argument("--plan")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args()
    out = Path(args.out)
    res = {"profile": args.profile, "issues": [], "warnings": []}
    if args.profile == "chart":
        qc = load(out / "qc_report.json", {}) or {}
        res["issues"] = qc.get("issues", [])
        res["warnings"] = qc.get("warnings", [])
        plan = load(Path(args.plan), {}) or load(out / "chart_plan.json", {}) or {}
        if plan and not plan.get("note"):
            add(res, "warnings", "no_sample_note", "state n / error-bar meaning in a note")
    else:
        plan = load(Path(args.plan)) if args.plan else load(out / "plan.json") or load(out / "deck_plan.json")
        if not plan:
            print(json.dumps({"status": "error", "detail": "plan not found"}))
            return 1
        if args.profile.startswith("deck"):
            audit_deck(plan, args.profile, res, out)
        else:
            audit_figure(plan, args.profile, res)
    res["status"] = "ok" if not res["issues"] else "partial"
    (out / "audit.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
