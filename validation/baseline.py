#!/usr/bin/env python3
"""No-skill baselines used as the control condition in validation.

These mimic a competent general agent that has the same tools but no schema,
no provenance discipline and no QC: one shot, fixed layout, PNG only, default
template, no evidence map. They are deliberately not strawmen in content (they
read the same paper text) but they do not measure, route, cite or verify.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.util import Pt


def figure_baseline(plan: dict, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    nodes = [n.get("label", "Step") for n in plan.get("nodes", [])][:4] or ["Input", "Process", "Output"]
    fig, ax = plt.subplots(figsize=(7, 2.6))
    ax.axis("off")
    for i, lab in enumerate(nodes):
        x = i / max(1, len(nodes) - 1) if len(nodes) > 1 else 0.5
        ax.add_patch(plt.Rectangle((x - 0.08, 0.4), 0.16, 0.2, fc="#DDDDDD", ec="black"))
        ax.text(x, 0.5, lab[:18], ha="center", va="center", fontsize=8)
        if i:
            ax.annotate("", xy=(x - 0.08, 0.5), xytext=(x - 0.19, 0.5),
                        arrowprops=dict(arrowstyle="->", color="black"))
    ax.set_title(plan.get("title", "Figure")[:60], fontsize=9)
    fig.savefig(out / "figure.png", dpi=300)
    plt.close(fig)
    (out / "result.json").write_text(json.dumps(
        {"status": "ok", "task": "figure", "outputs": {"figure_png": str(out / "figure.png")}},
        ensure_ascii=False), encoding="utf-8")


def deck_baseline(plan: dict, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    slides = plan.get("slides", [])
    for s in slides[:8]:
        lay = prs.slide_layouts[1]
        sl = prs.slides.add_slide(lay)
        sl.shapes.title.text = s.get("title", "")[:60]
        body = sl.placeholders[1].text_frame
        body.text = (s.get("bullets") or ["(content)"])[0][:120]
        for p in s.get("bullets", [])[1:3]:
            body.add_paragraph().text = p[:120]
    out_pptx = out / "deck.pptx"
    prs.save(out_pptx)
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{out}/lo",
                    "--convert-to", "pdf", "--outdir", str(out), str(out_pptx)],
                   capture_output=True, timeout=240)
    (out / "result.json").write_text(json.dumps(
        {"status": "ok", "task": "deck", "outputs": {"deck_pptx": str(out_pptx)}},
        ensure_ascii=False), encoding="utf-8")


def chart_baseline(plan: dict, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    import csv
    spec = plan if "data" in plan else (plan.get("panels") or [{}])[0].get("spec", plan)
    rows = list(csv.reader(open(spec["data"]["path"], encoding="utf-8")))
    header, body = rows[0], rows[1:]
    nums = []
    for j in range(1, len(header)):
        try:
            nums.append((header[j], [float(r[j]) for r in body]))
        except Exception:
            continue
    fig, ax = plt.subplots(figsize=(4, 3))
    if nums:
        vals = nums[0][1]
        ax.bar(range(len(vals)), vals)
        ax.set_title(spec.get("title", "Chart"))
    fig.savefig(out / "figure.png", dpi=300)
    plt.close(fig)
    (out / "result.json").write_text(json.dumps(
        {"status": "ok", "task": "chart", "outputs": {"figure_png": str(out / "figure.png")}},
        ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["figure", "deck", "chart"])
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    {"figure": figure_baseline, "deck": deck_baseline, "chart": chart_baseline}[args.mode](
        plan, Path(args.out))


if __name__ == "__main__":
    main()
