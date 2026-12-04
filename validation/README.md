# Validation: three rounds on real papers

The goal was not to prove that an automatically drafted plan is publication-ready. It was to check, on real source material, that each skill **produces a complete, traceable, editable artefact under its own contract**, and that the no-skill baseline does not. Defects found this way were fixed in the engines, not papered over in the report.

## Protocol

- **Rounds.** Three rounds, three papers each, three skills each (27 skill runs + 27 baseline runs).
- **Papers.** Eight unique open-access arXiv PDFs, downloaded by `fetch_papers.py`. One paper (perovskite) is reused across R2 and R3 with a different skill; this is deliberate and disclosed, not a claim of nine independent papers.
- **Skill-on.** The plan is built from the paper's abstract and tables (`make_round.py`), then rendered by the bundled engine exactly as a user would: `fig_skill.py build`, `chart_skill.py build` or `deck_skill.py build/edit/adapt`.
- **Skill-off.** `baseline.py` draws the same entities with no schema, no provenance, no semantic edges, no QC and no editable source. It is a competent one-shot generator, not a strawman: it produces a PNG/PPTX that opens.
- **Scoring.** A fixed structural rubric (0–100) computed from `result.json`, `qc_report.json`, `audit.json` and the files on disk: provenance 25, semantic typing 20, editability 20, layout/QC 15, exports 10, completeness 10. Baseline cannot earn provenance or editability points by construction.
- **Visual review.** Representative outputs were opened and described image by image; layout and overlap defects found this way were fixed before the final run. The numeric score is *not* a substitute for that review.

Reproduce:

```bash
python validation/make_round.py R1
python validation/run_validation.py R1
python validation/make_round.py R2 && python validation/run_validation.py R2
python validation/make_round.py R3 && python validation/run_validation.py R3
```

## Results

| round | papers | skills | mean skill | mean baseline | delta |
|---|---|---|---:|---:|---:|
| R1 biology | EGFR signalling, synaptic plasticity, CAR-T | schematic, mechanism, paper→deck | 96.7 | 21.2 | +75.5 |
| R2 materials/geo | perovskite, groundwater, (Ga,Mn)As shells | apparatus, graphical abstract, template adaptation | 95.7 | 19.9 | +75.8 |
| R3 energy | CO₂ hydrogenation, Li-ion pack, perovskite | chart, deck editing, talk organisation | 97.0 | 26.1 | +70.9 |

Per-run tables: [`reports/R1-summary.md`](reports/R1-summary.md), [`reports/R2-summary.md`](reports/R2-summary.md), [`reports/R3-summary.md`](reports/R3-summary.md). Raw scores and logs are in each `results.json` (not committed: they contain absolute sandbox paths).

All 27 skill runs ended `ok`; the weakest dimension is the schematic (91.5), where the plan is a four-node chain and the engine has little topology to reward. Deck editing is 92.0 because the edited deck has fewer evidence-bearing pages after the requested deletion; that is the edit, not a failure.

## Defects found and fixed

These were real failures exposed by the rounds, not cosmetic changes.

1. **Vertical layouts ran bottom-up.** Auto-layout put rank 0 at the bottom, so a top-to-bottom sequence rendered with upward arrows. Fixed rank order; re-rendered.
2. **Deck audit rejected `question` as a problem statement.** The story-role check only accepted `problem`, while the schema and skills use `question`. Normalised the two.
3. **Template adaptation crashed on its own output.** `adapt` wrote a PPTX but no `result.json`, no plan and no manifest fields; `qc()` then raised `KeyError` on `records`, `theme_after` and `slide_size_mm`. Added a real plan, records, theme/size metadata, PDF render and result contract.
4. **Adaptation lost page roles and evidence.** Every page became `content`, so evidence and the story audit failed. Added role inference (title/section/method/result/limitation/conclusion), optional source-plan merge, and evidence extraction from notes.
5. **Adaptation mapped only four roles.** `method`/`result` roles raised `KeyError` in the layout map. All roles now map to a template layout with a content fallback.
6. **Apparatus audit misread a two-panel figure.** Route steps were counted as unnumbered apparatus steps, and the two panels were merged into one connectivity graph, producing false `step_without_number` and `disconnected_apparatus`. Scope is now per panel; only explicitly numbered steps are checked.
7. **Apparatus plans duplicated themselves.** The validation generator drew the same five units as both apparatus and route, and truncated labels at 14 characters. Replaced with distinct per-paper routes, full labels and auto-layout with per-panel orientation.
8. **Long apparatus labels overlapped.** Five 30–40 mm boxes cannot fit in a 105 mm panel, and pinned coordinates defeated relaxation. Removed pinning and let the layered layout distribute them; the overlap resolver now has room to work.
9. **A line chart with categorical x rendered empty.** `fresh`, `66 h`, … were parsed as NaN, the axes fell back to ±0.04, and QC still said `ok`. Added categorical x support and an `empty_series` issue when no finite value reaches the canvas.
10. **Graphical-abstract annotations collided.** Plan callouts duplicated the band numbers, and the take-home line sat under the legend. Removed duplicate numbers, reserved vertical space, and skip the take-home banner when it repeats the conclusion node.
11. **Deck editing deleted the wrong page and reported success.** The test op targeted slide 8 of a 7-slide deck; `edit` logged `missing_slide` but returned `ok`, and the manifest lost all records. Invalid ops now make the result `partial`, and the manifest is rebuilt from the edited deck.
12. **Result slides had no visual.** A text-only result page passed QC. Added a `result_without_figure` audit warning and a validation case that inserts a generated mechanism figure.

## Limits

- **The plans are draft-grade.** Entities and quotes come from abstracts and tables, not from a domain expert reading the full paper. The score certifies contract compliance (traceability, typing, editability, QC, exports), not that the science of every drafted node is right.
- **Structural score, not the official rubric.** The human rubric weights scientific correctness and gain; this harness cannot judge those. Identical per-skill scores across papers reflect identical plan topology, not identical scientific difficulty.
- **Small sample.** Eight unique papers, one reused; one template; one machine. No claim of statistical significance.
- **Source-file mismatch.** `shale_pore_structure_gas.pdf` is, by content, a paper on wurtzite (Ga,Mn)As shells, not shale gas. The validation uses its actual content and labels it as the GaMnAs case; the file name is retained only to keep the download manifest reproducible.
- **No gold figures.** Correctness is checked against quotations in the source, not against an author-produced gold standard. A wrong relation that is quoted consistently would pass.
- **Platform cases are hidden.** The three fixed cases per challenge may stress topologies not covered here (dense pathways, multi-panel apparatus, 30-slide decks).
