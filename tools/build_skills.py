#!/usr/bin/env python3
"""
Build self-contained submission bundles from the source skills.

The repository keeps one shared engine and nine thin skill folders (SKILL.md +
metadata).  The evaluator expects each skill to be a standalone folder at
/skills/weekly-skill, so this script copies exactly the engine and references
each skill needs into dist/<slug>/ and validates the packaging limits:
at most 50 UTF-8 files, 500 KB each, 2 MB total, no symlinks, no absolute
workspace paths in text.

Usage:
  python tools/build_skills.py --repo https://github.com/USER/REPO
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SKILLS = ROOT / "skills"
SHARED = ROOT / "shared"

COMMON_REFS = ["worked-patterns.md"]
FAMILY = {
    "figure": {
        "scripts": ["ingest.py", "fig_skill.py", "audit.py"],
        "refs": ["figure-schema.md", "figure-qc.md", "semantics.md"],
        "examples": ["figure-example.json"],
    },
    "chart": {
        "scripts": ["ingest.py", "chart_skill.py", "audit.py"],
        "refs": ["chart-schema.md", "figure-qc.md", "semantics.md"],
        "examples": ["chart-example.json", "chart-example.csv"],
    },
    "deck": {
        "scripts": ["ingest.py", "deck_skill.py", "audit.py"],
        "refs": ["deck-schema.md", "deck-qc.md"],
        "examples": ["deck-example.json"],
    },
}

INDEX = [
    {"slug": "sci-schematic-figure", "challenge": "challenge-98e5a474",
     "title": "科研示意图生成与编辑", "family": "figure"},
    {"slug": "sci-data-chart", "challenge": "challenge-1bd90d8a",
     "title": "科研数据图表生成与编辑", "family": "chart"},
    {"slug": "bio-mechanism-pathway-figure", "challenge": "challenge-83d4f050",
     "title": "生物机制图与通路图", "family": "figure"},
    {"slug": "apparatus-route-figure", "challenge": "challenge-9034312d",
     "title": "实验装置与技术路线图", "family": "figure"},
    {"slug": "graphical-abstract-figure", "challenge": "graphical-abstract-7030fff2",
     "title": "Graphical Abstract（图形摘要）", "family": "figure"},
    {"slug": "paper-to-academic-deck", "challenge": "ppt-c7b80f0d",
     "title": "论文转学术 PPT", "family": "deck"},
    {"slug": "academic-deck-generation-editing", "challenge": "ppt-6ad93034",
     "title": "学术 PPT 生成与编辑", "family": "deck"},
    {"slug": "academic-deck-template-adaptation", "challenge": "ppt-710fbc72",
     "title": "学术 PPT 模板与格式适配", "family": "deck"},
    {"slug": "academic-talk-organization", "challenge": "challenge-20870c35",
     "title": "学术汇报内容组织", "family": "deck"},
]


def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        raise ValueError("SKILL.md must start with YAML frontmatter")
    block = text.split("---", 2)[1]
    out = {}
    for line in block.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def check_text(path: Path) -> None:
    txt = path.read_text(encoding="utf-8")
    if "/bohr-workspace/" in txt or "/session-files/" in txt:
        raise ValueError(f"{path}: absolute workspace path leaked into the skill")
    if re.search(r"ghp_[A-Za-z0-9]{20,}", txt):
        raise ValueError(f"{path}: looks like a GitHub token")


def build_one(entry: dict, repo_url: str) -> dict:
    slug = entry["slug"]
    src = SKILLS / slug
    dst = DIST / slug
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "scripts").mkdir(parents=True)
    (dst / "references").mkdir()
    (dst / "examples").mkdir()

    skill_md = (src / "SKILL.md").read_text(encoding="utf-8")
    fm = parse_frontmatter(skill_md)
    if fm.get("name") != slug:
        raise ValueError(f"{slug}: frontmatter name {fm.get('name')!r} != folder")
    if not fm.get("description"):
        raise ValueError(f"{slug}: missing description")
    (dst / "SKILL.md").write_text(skill_md, encoding="utf-8")
    check_text(dst / "SKILL.md")

    fam = FAMILY[entry["family"]]
    for name in fam["scripts"]:
        shutil.copy2(SHARED / name, dst / "scripts" / name)
        check_text(dst / "scripts" / name)
    for name in fam["refs"] + COMMON_REFS:
        shutil.copy2(SHARED / "references" / name, dst / "references" / name)
        check_text(dst / "references" / name)
    for name in fam["examples"]:
        shutil.copy2(SHARED / "examples" / name, dst / "examples" / name)
        if name.endswith((".json", ".md", ".csv")):
            check_text(dst / "examples" / name)

    # repository link points at this skill's folder
    (dst / "GITHUB_URL.txt").write_text(
        f"{repo_url.rstrip('/')}/tree/main/skills/{slug}\n", encoding="utf-8")

    files = [p for p in dst.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    for p in files:
        if p.is_symlink():
            raise ValueError(f"{slug}: symlink {p}")
        if p.stat().st_size > 500_000:
            raise ValueError(f"{slug}: {p.name} exceeds 500 KB")
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", str(p.relative_to(dst))):
            raise ValueError(f"{slug}: non-UTF8-safe file name {p}")
    if len(files) > 50:
        raise ValueError(f"{slug}: {len(files)} files > 50")
    if total > 2_000_000:
        raise ValueError(f"{slug}: {total} bytes > 2 MB")
    return {"slug": slug, "challenge": entry["challenge"], "title": entry["title"],
            "family": entry["family"], "files": len(files), "bytes": total,
            "dir": str(dst)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="https://github.com/small-mouse-zjc/bohrium-science-skills")
    args = ap.parse_args()
    DIST.mkdir(exist_ok=True)
    manifest = []
    for entry in INDEX:
        info = build_one(entry, args.repo)
        manifest.append(info)
        print(f"{info['slug']:42s} {info['files']:3d} files {info['bytes'] / 1024:7.1f} KB")
    (DIST / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    print(f"\n{len(manifest)} bundles -> {DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
