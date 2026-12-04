# Worked patterns (examples, not case answers)

These patterns show how to translate a task into a plan. Copy the structure,
not the content. Every entity, number and citation must come from the actual
case input.

## A. Linear pathway with one feedback loop

- Nodes in causal order; let auto-layout rank them (`flow: "TB"`).
- Compartments as regions; membrane as a band; receptor `shape: "transmembrane"`.
- Feedback edge: `feedback: true`, `route: "orthogonal"`; the router takes it
  around the outside.
- Add one `modify` edge with `label: "P"` if the source states phosphorylation.

## B. Branched apparatus

- `panel a` for the physical rig, `panel b` for the technical route.
- Rig: explicit `x/y` in process order; the overlap resolver only nudges.
- Route: no coordinates; `sequence` edges; `step` nodes numbered 1..n.
- Every stream has a medium in `sub` or `label` (gas/liquid/heat/signal).

## C. Four-beat graphical abstract

- `beats.problem/method/result/conclusion` with one source each.
- Three panels left to right; result panel may be taller.
- Callouts `1..4` in `annotations`, each with `arrow_to` a key node.
- Total words on the figure ≤ 90; methods detail in the caption.

## D. Data chart with replicates

- Input table is long-format: `group`, `condition`, `value`.
- One series per condition using `aggregate` + `filter`; `error: "sd"`.
- `note` states "mean ± s.d., n = 3 independent runs".
- Significance only if the source reports the test; bracket `y` above the
  tallest error bar.

## E. Ten-minute group meeting deck

- 8–10 slides: title, question, method, 2–3 results, limitation, conclusion.
- Each result slide = one claim + one figure + ≤ 2 bullets.
- Notes: transition, emphasis, one defence.
- `seconds` sum ≈ 600; 10% buffer.

## F. Template re-skin

- `inspect` the new template first; note layout names and placeholder idx.
- `adapt` old deck into new template; read `adaptation_map`.
- Fix pages whose role was misclassified (e.g. a picture-only slide mapped to
  `Title and Content`); prefer `Title Only` + caption.
- Re-render; check PDF page count, fonts and image aspect.

## G. Defence deck with Q&A

- Brief: goal, audience, duration, likely challenges.
- Story: gap → approach → evidence → limitation → conclusion.
- Two backup slides: method detail/controls, and scope/limitations.
- `qa_map.json`: question, short answer, backup slide, evidence, strength.
- Never let an answer claim more than the corresponding slide's `strength`.
