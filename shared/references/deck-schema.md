# Deck plan schema (`scideck/plan/v1`)

The plan describes slides, not PowerPoint XML. The builder adds each slide with
a layout from the supplied template, fills its placeholders, measures text
before writing, then renders and checks the result.

## Top level

| key | type | meaning |
|---|---|---|
| `case_id` | str | copied into `result.json` |
| `title` | str | deck title (metadata) |
| `template` | path | `.pptx` master template; if absent a default blank deck is used |
| `audience` | str | who listens; drives background depth |
| `goal` | str | what the talk must achieve |
| `duration_min` | float | speaking time |
| `max_slides` | int | hard limit from the task |
| `mainline` | object | `question`, `gap`, `approach`, `evidence`, `claim` |
| `claims` | list | optional claim ledger: `{claim, strength, evidence}` |
| `uncertainties` | list | caveats copied to `result.json` |
| `changes` | list | change log |

## Slide

```json
{
  "layout": "Title and Content",
  "role": "result",
  "title": "Ni/Al2O3 reaches 63% CO selectivity at 450 °C",
  "bullets": ["Mean ± s.d., n = 3", "Co and Cu controls lower"],
  "body_pt": 18,
  "title_pt": 28,
  "figure": {"path": "/app/work/fig2b.png", "caption": "Figure 2b. ...", "source": "Fig. 2b"},
  "notes": "transition / emphasis / defence",
  "alt_text": "grouped bar chart ...",
  "seconds": 90,
  "evidence": [{"claim": "63% at 450 °C", "source": "p.6, Fig. 2b"}],
  "role_group": "backup"
}
```

| field | meaning |
|---|---|
| `layout` | exact or substring match against template layout names |
| `role` | `title`, `question`, `gap`, `method`, `result`, `comparison`, `limitation`, `conclusion`, `section`, `qa`, `backup` |
| `bullets` | ≤ 4 short lines; the builder steps the font down to fit, floor 11 pt |
| `figure.path` | local image; scaled to preserve aspect ratio |
| `figure.caption` | drawn under the image, italic 10 pt |
| `notes` | speaker notes; must add transition/defence, not repeat bullets |
| `seconds` | used by the time-budget audit |
| `evidence` | page/figure/table anchors for this slide |

## Layout selection

`choose_layout` tries: exact name → substring → first layout with a title
placeholder → layout 0. The chosen name and placeholder idx are written to
`deck_manifest.json`. Slides are always added from a layout; the builder never
replaces the master or paints a full-slide background.

## Placeholder handling

- Title: `slide.shapes.title` (excluding subtitle).
- Body: first placeholder whose type contains `BODY`, `OBJECT` or `SUBTITLE`.
- Empty body placeholders are removed from that slide only.
- When text and a figure share a slide, the body is resized to the measured
  text height and the image gets the remaining area.

## Adaptation mode

`deck_skill.py adapt --source old.pptx --template new.pptx` extracts title,
body, pictures and notes from each source slide, classifies a role, chooses a
target layout, rebuilds the slide in the new master and writes
`adaptation_map` (source slide → target layout/role/pictures). This is a
layout-level rebuild, not a background swap.

## Editing operations

```json
[{"op": "replace_text", "slide": 4, "find": "62%", "replace": "63%"},
 {"op": "set_title", "slide": 4, "text": "..."},
 {"op": "replace_bullets", "slide": 4, "bullets": ["..."]},
 {"op": "set_notes", "slide": 4, "text": "..."},
 {"op": "delete_slide", "slide": 9}]
```

`diff --a v1.pptx --b v2.pptx` reports per-slide `same/changed/added/removed`
with field-level changes, so an edit can be proven to touch only intended pages.

## Outputs

`deck.pptx`, `deck.pdf`, `slide-*.png`, `deck_plan.json`, `evidence_map.json`,
`qa_map.json` (talk profile), `deck_manifest.json`, `version_diff.json`,
`qc_report.json`, `result.json`.
