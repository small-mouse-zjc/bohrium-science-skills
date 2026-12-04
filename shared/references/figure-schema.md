# Figure plan schema (`scifig/plan/v1`)

The plan is the single source of truth. The renderer reads it, resolves layout,
draws, exports and writes the resolved coordinates back. A reviewer can edit the
plan and re-run to obtain the same figure.

## Top level

| key | type | default | meaning |
|---|---|---|---|
| `schema` | str | `scifig/plan/v1` | schema id |
| `case_id` | str | `""` | copied into `result.json` |
| `kind` | str | `schematic` | `schematic`, `mechanism`, `apparatus`, `route`, `graphical_abstract` |
| `title` | str | `""` | internal title, also used as fallback caption |
| `caption` | str | `""` | figure caption written to `result.json` |
| `canvas.width_mm` | float | 180 | physical width |
| `canvas.height_mm` | float | 110 | physical height |
| `canvas.dpi` | int | 600 | PNG resolution |
| `canvas.font_pt` | float | 7 | base type size; other sizes derive from it |
| `flow` | `TB`/`LR` | `TB` | auto-layout direction |
| `panel_arrangement` | `column`/`row` | `column` | how multiple panels stack |
| `style.edge_width` | float | 0.9 | default stroke width (pt) |
| `style.font` | str | `Noto Sans CJK JP` | resolved font family |
| `beats` | object | – | graphical abstract only: problem/method/result/conclusion |
| `uncertainties` | list | `[]` | human-readable caveats copied to `result.json` |
| `changes` | list | `[]` | change log copied to `result.json` |

## Panels

```json
{"id": "a", "label": "a", "title": "Apparatus", "weight": 1.4, "frame": false}
```

`weight` controls relative size. `label` is drawn bold at the top-left. `frame`
draws a light border (off by default).

## Regions and membranes

```json
{"id": "cyto", "panel": "a", "rect": [0.02, 0.10, 0.96, 0.58],
 "label": "Cytosol", "style": {"fill": "cytosol", "stroke": "#B8C4CE", "alpha": 0.75}}
```

`rect` is `[x, y, w, h]` in 0–1 panel coordinates. Regions are drawn behind
nodes and do not participate in collision checks. Membranes:

```json
{"panel": "a", "rect": [0.02, 0.66, 0.96, 0.035]}
```

## Nodes

| key | type | meaning |
|---|---|---|
| `id` | str | unique, referenced by edges |
| `label` | str | primary text, wrapped to `max_width_mm` |
| `sub` | str | secondary line (conditions, full name) |
| `kind` | str | `protein`, `gene`, `complex`, `cell`, `material`, `device`, `sample`, `step`, `phase`, `concept`, `molecule`, `ion`, `data`, `note` |
| `shape` | str | `rect`, `round`, `stadium`, `ellipse`, `circle`, `diamond`, `hexagon`, `document`, `note`, `chevron`, `vial`, `cylinder`, `transmembrane`, `membrane` |
| `icon` | str | apparatus pictogram: `pump`, `valve`, `flask`, `furnace`, `reactor`, `sensor`, `balance`, `computer`, `cell`, `molecule` |
| `panel` | str | panel id; defaults to first panel |
| `x`, `y` | float 0–1 | explicit centre; if absent, auto layout is used |
| `level` | int | override the computed layer |
| `max_width_mm` | float | wrap width (default 40) |
| `min_width_mm` | float | minimum box width |
| `italic` | bool | gene symbols italic, proteins not |
| `fill` | str | palette name or `#RRGGBB` |
| `source` | object | `{file, page, quote, table, panel}` |
| `inferred` | bool | explicitly marked as not stated by the source |

Any node with `shape == "region"` is treated as a background region.

## Edges

| key | type | meaning |
|---|---|---|
| `id` | str | unique |
| `from`, `to` | str | node ids |
| `type` | str | `activate`, `inhibit`, `bind`, `modify`, `transport`, `flow`, `sequence`, `signal`, `contain`, `feedback`, `catalyze`, `express` |
| `label` | str | short label (`P`, `Ub`, `heat`, `50 mL min⁻¹`) |
| `route` | str | `orthogonal`, `straight`, `curve` |
| `bend` | float | curvature for `curve` (default 0.18) |
| `feedback` | bool | excluded from layer ranking and routed around |
| `head` | str | override: `triangle`, `open`, `bar`, `circle`, `circle_filled`, `none` |
| `linewidth` | float | stroke width |
| `source`, `inferred` | – | as for nodes |

Semantic defaults (colour, dash, head) are defined once in `fig_skill.py` and
mirrored in `references/semantics.md`. Do not override them per edge unless the
legend documents the deviation.

## Legend

```json
{"items": [{"channel": "fill", "label": "Ni", "color": "#0072B2"},
           {"channel": "size", "label": "high expression"}]}
```

Semantic edge entries are generated automatically from the edge types actually
used, so the legend cannot drift from the drawing. Explicit items are for data
encodings (colour/size/line width categories).

## Annotations and values

```json
{"text": "1", "x": 0.08, "y": 0.9, "panel": "a", "box": true, "arrow_to": "n1"}
{"id": "v1", "label": "63%", "value": 63, "unit": "%", "source": {"page": 6}}
```

Annotations draw callouts or panel notes. `values` is the authoritative list of
numbers shown on the figure; each must carry a source.

## Outputs

`figure.svg` (text as `<text>`, named `<g id="...">` groups with
`inkscape:groupmode="layer"`), `figure.pdf` (Type 42 embedded fonts, selectable
text), `figure.png` (600 dpi), `plan.json` (resolved coordinates), 
`provenance.json`, `qc_report.json`, `qc_report.md`, `result.json`.

## Exit codes

`0` all hard checks pass · `2` at least one blocking issue · `1` bad invocation.
A non-zero exit still leaves all artefacts on disk so a partial result can be
delivered honestly.
