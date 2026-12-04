# Figure QC codes and fixes

`fig_skill.py` writes `qc_report.json` with `status`, `issues` (blocking),
`warnings` (review), `checks` (measured facts). Fix blocking issues before
delivery; unexplained warnings belong in `plan.uncertainties` and
`result.json.uncertainties`.

## Blocking issues

| code | meaning | fix |
|---|---|---|
| `missing_source` | element has neither `source` nor `inferred` | add page+quote, or mark inferred and disclose |
| `node_overlap` | two boxes intersect | move `x/y`, reduce `max_width_mm`, or split panel |
| `out_of_canvas` | box extends past the canvas | reduce size/count or enlarge canvas within journal limits |
| `edge_crosses_node` | routed line passes through an unrelated box | `route: "orthogonal"`, move nodes, or reroute manually |
| `pdf_text_not_extractable` | labels became outlines | keep `svg.fonttype=none`, `pdf.fonttype=42`; do not rasterise |
| `font_not_embedded` | PDF embeds no font | use the bundled Noto/DejaVu path; re-export |
| `svg_text_as_paths` | SVG has no `<text>` | do not convert text to paths before delivery |
| `empty_png` | PNG is blank or tiny | check canvas/axes and save call |
| `duplicate_id` | duplicate node id | rename |
| `too_few_entities` | audit: below task minimum | add the entities the task requires |

## Warnings

| code | meaning | action |
|---|---|---|
| `edge_crosses_node` | routing collision | move or reroute |
| `low_contrast` | text/fill ratio < 4.5 | darken text or lighten fill |
| `colour_confusion` | two legend colours collapse under deuteranopia | add shape/pattern redundancy |
| `legend_auto` | semantic legend generated automatically | expected; no action |
| `few_named_groups` | not every element has a stable id | add ids for editable layers |
| `naming_not_marked` | gene/protein italic flag missing | set `italic` |
| `no_compartments` | mechanism lacks regions | add extracellular/cytosol/nucleus |
| `flat_hierarchy` | all nodes on one level | set `level` or add intermediate entities |
| `isolated_entities` | node has no edge | connect or remove |
| `containment_as_edge` | containment drawn as an edge | use a region |
| `step_numbers_not_contiguous` | numbering skips | renumber from 1 |
| `disconnected_apparatus` | unit not reachable from main flow | add the missing connection or mark it absent |

## Measured checks worth reading

- `pdf_text_chars` / `labels_in_pdf`: confirms labels survive as text.
- `svg_text_nodes`: number of editable text elements.
- `svg_named_groups`: number of named layers.
- `fonts_embedded`: all PDF fonts embedded.
- `counts.sourced`: elements with provenance.

## Reproducibility

`plan.json` in the output directory contains the resolved coordinates written
back by the layout pass. Re-running `build` on that file must produce the same
geometry; if it does not, the plan is being mutated elsewhere and that is a bug.
