# Deck QC codes and fixes

`deck_skill.py` produces `qc_report.json` after building and rendering. The PDF
is the ground truth for what an audience sees; the PPTX is the editable source.

## Blocking issues

| code | meaning | fix |
|---|---|---|
| `title_overflow` | title does not fit at 16 pt | shorten the title or split the slide |
| `body_overflow` | body does not fit at the 11 pt floor | remove bullets, split, or move detail to notes |
| `no_title_placeholder` | layout has no title | choose a layout with a title |
| `slide_limit` | deck exceeds `max_slides` | merge pages |
| `figure_missing` | role says figure but no image | add the image or change the role |
| `theme_fonts_changed` | theme fonts differ from template | rebuild from the template; do not override theme |
| `page_count_mismatch` | PDF pages ≠ PPTX slides | re-render; check hidden/empty slides |
| `font_not_embedded` | exported PDF loses a font | install/use a theme font present in the renderer |
| `pdf_text_missing` | little extractable text | text may be outlined or the slide is empty |
| `render_failed` | LibreOffice produced no PDF | check file lock/profile; retry once |
| `layout_not_in_template` | used layout absent from template | map to an existing layout |
| `slide_without_evidence` | content slide has no source anchor | add page/figure/table |
| `notes_repeat_bullets` | notes duplicate the page | rewrite as transition/defence |
| `figure_without_source` | image has no figure number/page | add source |

## Warnings

| code | meaning | action |
|---|---|---|
| `missing_notes` | no speaker notes | add 40–90 characters |
| `missing_evidence` | no evidence record | add anchor |
| `thin_notes` | notes < 15 chars | add substance |
| `png_count` | preview count differs | re-render |
| `figure_without_caption` | image without caption | add figure number + caption |

## Checks worth reading

- `placeholder_fills`: how many layout placeholders received content.
- `layouts_used`: proves which template layouts were actually used.
- `notes` / `evidence`: counts per deck.
- `pdf_pages`, `pdf_text_chars`, `fonts`, `fonts_embedded`.

## Text fitting policy

The builder measures every string with the theme font, wraps it at the
placeholder width, and steps the size down by 0.5 pt to the floor (11 pt body,
16 pt title). It does **not** go below the floor: an overflowing block is an
issue to fix by editing content, not by shrinking type.

## Rendering policy

`soffice --headless -env:UserInstallation=file://<temp>` converts to PDF so a
running office instance cannot lock the file. `pdftoppm -r 110` produces the
per-slide previews. A deck that renders but shows overflow in the PNG is still
a failure even if the PPTX opens.
