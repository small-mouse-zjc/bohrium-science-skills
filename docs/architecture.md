# Architecture

The repository separates **agent judgement** from **mechanical guarantees**. The agent reads the source, decides the entities, relations, claims and figure type, and writes a JSON plan. The engine owns geometry, routing, typography, export and checks. That split is what makes the result reproducible: two runs of the same plan produce the same figure, and an element that cannot be traced back to a source fails a gate instead of being silently drawn.

## Pipeline

```
source (PDF/CSV/images)
  │  ingest.py: pdftotext / pdfimages / pdfinfo, or csv/xlsx
  ▼
work/brief.md + extracted assets + page-indexed quotes
  │  agent: entity/relation extraction, chart binding, storyline
  ▼
plan.json  ──►  engine  ──►  SVG + PDF + PNG / PPTX + PDF + PNG
  │                              │
  │                              ├─ provenance.json / evidence_map.json
  └─ validation                  ├─ qc_report.json
                                 └─ result.json  (status, outputs, issues, uncertainty)
```

`result.json` is the contract with the caller. `status` is `ok`, `partial` or `error`. A partial result still contains usable artefacts and names exactly which gate failed.

## Figure engine (`shared/fig_skill.py`)

1. **Plan validation.** Canvas in millimetres, panel definitions, nodes (id, label, kind, optional panel/x/y, source), edges (from, to, semantic type, source), legends, annotations.
2. **Text measurement.** Labels are wrapped to a maximum width using the actual font metrics; box size follows text, never the reverse.
3. **Layout.** Per-panel layered DAG. Ranks from longest-path; barycentre ordering over two sweeps; orientation `TB` or `LR` per panel. Nodes without coordinates are placed by rank; pinned nodes are still passed through overlap relaxation.
4. **Overlap relaxation.** In-place minimum separation, bounded by the panel, with a small gap. The resolved coordinates are written back into the plan so the exported source matches the picture.
5. **Routing.** A* on a sparse orthogonal grid with a bend penalty; obstacles are inflated by a clearance; endpoint boxes are excluded from their own obstacle set. Ports are chosen by relative position.
6. **Semantics.** Edge type selects colour, dash and arrowhead: `activate` → arrow, `inhibit` → bar, `bind` → open circle, `transport` → cargo arrow, `contain` → enclosure, `modify` → labelled modifier. The legend is generated from the types actually used.
7. **Render.** Matplotlib in millimetres; fonts and colours are constants; panes and nodes are drawn in named groups.
8. **SVG post-process.** `svg.fonttype='none'` keeps text as text; the post-processor injects `<g id="layer-…">` wrappers and a `<metadata>` block with the plan hash and provenance summary.
9. **QC.** Out-of-canvas, overlaps, edge–node collisions, missing source, dangling edges, unlabelled modifications, unsourced legends, export presence, embedded fonts, live text. Issues block `ok`; warnings do not.

`graphical_abstract` adds four reading bands (problem / method / result / conclusion), numbered badges, a headline and a take-home line, with reserved vertical space so text never collides with the legend.

## Chart engine (`shared/chart_skill.py`)

- Reads CSV/TSV/XLSX, preserving column order and raw strings.
- Chart types: bar (grouped/stacked), line, scatter, box, heatmap, combo.
- `aggregate` groups rows by a categorical column, computes mean and error, and records which rows produced each mark.
- Categorical x is supported: non-numeric ticks become evenly spaced categories with their original labels.
- Every mark gets an SVG id; `data_map.csv` maps each mark to row, column, value and category.
- QC: empty series, missing units, legend/series mismatch, unaddressable marks, PDF text, axis labels in the exported PDF.

## Deck engine (`shared/deck_skill.py`)

- `inspect`: template layouts, placeholders, theme fonts/colours, slide size.
- `build`: maps each plan slide to a layout by role, measures text with PIL before writing, shrinks or flags overflow, fills title/body/notes, inserts figures with alt text and captions, renders PDF and per-slide PNG.
- `edit`: page-scoped operations (`replace_text`, `set_title`, `set_notes`, `replace_bullets`, `delete_slide`); every operation is logged; a failed operation makes the result partial.
- `adapt`: extracts each source slide's title, body, notes and pictures, infers its role, maps it to the target master, re-flows content into the new placeholders and preserves evidence (from an optional source plan or from citations in notes).
- `diff`: structural comparison of two decks (slide count, titles, text, pictures) for verifying that an edit stayed local.
- QC: placeholder overflow, fill failures, notes/evidence coverage, PDF page count, embedded fonts, slide size.

## Provenance model

Every plan element may carry:

```json
{"file": "paper.pdf", "page": 3, "quote": "a sentence from the source", "inferred": false}
```

`inferred: true` is allowed, but it is reported in `result.json` under `uncertainty` and counted by the audit. A missing source is an issue. Quotes are kept short (≤140 characters) so the source can be located without reproducing the paper.

## Audit (`shared/audit.py`)

Profiles encode task-specific expectations:

- `schematic`: connected graph, typed edges, sourced nodes, legend coverage.
- `mechanism`: compartments, directional edges, labelled modifications, no isolated nodes.
- `apparatus`: numbered route, per-panel connectivity, apparatus units present.
- `graphical`: four beats, a take-home claim, a callout per beat.
- `deck` / `deck-talk`: story roles, evidence per content slide, notes not repeating bullets, time budget, Q&A/backup slides.
- `deck-template`: layout mapping coverage, preserved roles, no flattened text.

The audit is deliberately separate from rendering QC: rendering asks “is the picture well formed?”, the audit asks “does the picture satisfy the task?”.

## Determinism and failure behaviour

- No random seeds, no timestamps in geometry, no LLM calls inside the engines.
- Missing font → fallback family plus a warning; missing LibreOffice → PPTX is still valid, PDF is reported missing, status partial.
- Missing data column → issue naming the column and the available columns; no silent zero-fill.
- A plan that fails validation raises before writing a partial artefact, so a malformed plan cannot look like a finished figure.

## Extension points

- New edge semantics: add an entry to `SEMANTIC` in `fig_skill.py`; legend and QC pick it up.
- New chart type: add a plot function and a branch in `render_chart`; keep the `mapping` records so `data_map.csv` stays complete.
- New deck operation: add a branch in `edit()` and a log entry; the audit and diff already consume the log.
- New audit profile: add a function and register it in `audit.py`; skills reference the profile by name.
