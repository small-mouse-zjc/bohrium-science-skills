# Scientific Figure & Deck Skills for Agents

Nine task skills that turn paper material into **traceable, editable scientific artefacts**: schematic figures, mechanism/pathway diagrams, apparatus and technical-route figures, graphical abstracts, data charts, academic decks, template adaptation, deck editing, and talk organisation.

The skills were built for the *Playground — Agentic Science* skill-authoring challenges, but the engines are generic. A skill is a `SKILL.md` plus a small Python rendering engine; the agent writes a JSON plan, the engine lays out, routes, renders, exports and audits it.

## Why this exists

Agent-generated figures usually fail in the same places:

- a raster picture with no editable text or layers;
- arrows whose direction and semantics are guessed (activation drawn as inhibition);
- labels, concentrations or time points that do not occur in the source;
- legends that do not match the data table;
- no record of which sentence or table cell produced which element.

These skills make those failures visible and checkable. Every element carries a source (file, page, quote); edge types are semantic; the output is SVG/PDF with live text plus a named-layer structure; QC blocks overlapping nodes, out-of-canvas elements, unsourced elements, legend mismatch and missing exports. A plan that cannot be verified returns `partial`, not `ok`.

## Repository layout

```
skills/<slug>/SKILL.md      nine agent-facing skills (workflow, schema, gates, failure handling)
shared/fig_skill.py         plan → layout → orthogonal routing → render → QC
shared/chart_skill.py       CSV/XLSX → typed chart → QC
shared/deck_skill.py        deck plan → PPTX → PDF/PNG, edit, adapt, diff
shared/ingest.py            PDF/image/data ingestion and provenance
shared/audit.py             rubric-oriented structural audit
shared/references/          schemas and QC rules used by the skills
shared/examples/            labelled EXAMPLE plans (not answers)
tools/build_skills.py       builds self-contained dist/<slug>/ bundles
validation/                 three-round harness on real open-access papers
```

## The nine skills

| Skill | Task |
|---|---|
| `sci-schematic-figure` | editable relationship schematics with sourced entities |
| `sci-data-chart` | charts bound to a data table, with units and mappings |
| `bio-mechanism-pathway-figure` | mechanism/pathway diagrams with typed edges and compartments |
| `apparatus-route-figure` | apparatus plus numbered technical route |
| `graphical-abstract-figure` | four-beat graphical abstract with a take-home line |
| `paper-to-academic-deck` | paper → evidence-backed deck |
| `academic-deck-generation-editing` | deck generation plus page-scoped edits |
| `academic-deck-template-adaptation` | re-layout an existing deck into another master |
| `academic-talk-organization` | talk storyline, timing and backup slides |

## Install

Python 3.10+, `matplotlib`, `numpy`, `python-pptx`, `Pillow`, `openpyxl`, `pypdf`.
For PDF rendering: LibreOffice (`soffice`), `pdftoppm`, `pdftotext`.
CJK text uses `Noto Sans CJK JP`; install `fonts-noto-cjk` or point `FONT` in `fig_skill.py` at an available CJK family.

```bash
python -m pip install matplotlib numpy python-pptx pillow openpyxl pypdf
python tools/build_skills.py          # produces dist/<slug>/
```

Each `dist/<slug>/` is self-contained: `SKILL.md`, `scripts/`, `references/`, `examples/`, `GITHUB_URL.txt`. Install it as `/skills/weekly-skill` (the evaluator path) or copy `scripts/` next to your working directory.

## Use

```bash
# schematic
python scripts/fig_skill.py build --plan plan.json --out out/
python scripts/fig_skill.py check --plan plan.json

# chart
python scripts/chart_skill.py inspect --data table.csv
python scripts/chart_skill.py build --plan chart.json --out out/

# deck
python scripts/deck_skill.py inspect --template template.pptx
python scripts/deck_skill.py build --plan deck.json --out out/
python scripts/deck_skill.py edit --deck out/deck.pptx --ops ops.json --out out2/
python scripts/deck_skill.py adapt --source out/deck.pptx --template other.pptx --out out3/
```

Every command writes `result.json` with `status`, outputs, checks and issues. Exit code `0` = ok, `2` = partial (deliverables exist but a gate failed), `1` = error.

## Design rules the engines enforce

- **Coordinates in millimetres**, fonts in points; no inches in plans.
- **Semantic edge types** (`activate`, `inhibit`, `bind`, `transport`, `flow`, `sequence`, `contain`, `modify`, …); arrowheads come from the type, not from decoration.
- **Provenance** per node/edge/beat: file, page, quote. Unsourced elements are an issue, not a warning.
- **Layout is computed**: layered DAG, per-panel orientation, A* orthogonal routing with bend penalty, overlap relaxation, collision-aware labels. Plans may pin coordinates, but the engine still separates collisions.
- **Editable output**: SVG text stays text (`svg.fonttype='none'`), PDF fonts are embedded (`pdf.fonttype=42`), layers are named `<g>` groups, and a `<metadata>` block records the plan.
- **Deck re-layout, not restyling**: placeholders are mapped by role, text is measured before writing, overflow is shrunk or flagged, and adaptation preserves page roles and evidence.

## Validation

Three rounds × three real open-access papers × three skills, skill-on versus a no-skill baseline. See [`validation/README.md`](validation/README.md) for the protocol, per-round tables, the defects found and fixed, and the limits of the measurement.

Headline: the structural/QC score rises from ~20/100 (baseline) to ~96/100 (skill), with all 27 skill runs producing editable SVG/PDF/PNG or PPTX/PDF. The score measures contract compliance and traceability, not scientific correctness of an auto-drafted plan; visual inspection was manual and is reported separately.

## License

MIT. Third-party papers used in validation remain under their own licences and are not redistributed.
