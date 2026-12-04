# Edge semantics, glyphs and naming

One visual grammar for every figure produced by these skills. Deviations are
allowed only if the legend states them and the plan records why.

## Edge types

| type | meaning | stroke | head | typical use |
|---|---|---|---|---|
| `activate` | promotes / increases activity | solid, blue `#0072B2` | filled triangle | kinase cascade, positive regulation |
| `inhibit` | suppresses / blocks | solid, vermillion `#D55E00` | perpendicular bar | negative regulation, checkpoint |
| `bind` | physical binding / recruitment | solid, green `#009E73` | open circle at target | ligand–receptor, cofactor |
| `modify` | covalent modification | dashed, purple `#CC79A7` | filled circle | phosphorylation (`P`), ubiquitination (`Ub`), methylation (`Me`) |
| `transport` | movement between compartments | dashed, sky `#56B4E9` | open triangle | nuclear import, efflux |
| `express` | transcription / translation | solid, purple | filled triangle | gene → protein |
| `catalyze` | enzymatic conversion | solid, green | open triangle | substrate → product |
| `flow` | material / energy flow | solid, near-black | filled triangle | apparatus, process |
| `sequence` | temporal order | solid, grey | filled triangle | protocol steps |
| `signal` | control / influence | solid, grey | filled triangle | sensor → controller, heat |
| `feedback` | downstream → upstream | solid, orange | filled triangle | negative/positive feedback |
| `contain` | enclosure | dotted, grey | none | avoid; use a region instead |

Rules:

- One edge expresses one relation. "Activates and binds" is two edges.
- The direction is causal, not layout-driven: `from` acts on `to`.
- A dashed line never means "uncertain" unless the legend says so; uncertainty
  is carried by `inferred` in the plan and by the caption.
- Do not use colour alone to distinguish activation from inhibition; the head
  shape is the primary channel.

## Node shapes

| shape | use |
|---|---|
| `round` | protein, concept, generic entity |
| `rect` | gene, device, document |
| `stadium` | process step |
| `ellipse` / `circle` | cell, ion, small molecule |
| `hexagon` | material, molecule |
| `diamond` | decision / branch |
| `cylinder` | reactor, vessel, column |
| `vial` | sample, aliquot |
| `chevron` | phase / stage |
| `transmembrane` | receptor spanning a membrane |
| `note` | caveat or annotation |

## Compartments

- Draw regions first (extracellular, cytosol, nucleus, organelle), then the
  membrane band, then nodes.
- A transmembrane protein must overlap the membrane band and use
  `shape: "transmembrane"`.
- Nuclear events must sit inside the nucleus region; do not put a transcription
  factor in the cytosol unless the source says it is cytoplasmic.
- If localisation is unknown, omit regions rather than guessing.

## Naming

- Genes: italic (`italic: true`), e.g. *EGFR*.
- Proteins: roman (`italic: false`), e.g. EGFR.
- Complexes: colon-separated subunits, e.g. `CDK4:CCND1`.
- Families: `X family`, not a single member.
- Species: prefix on first use (`human EGFR`, `mouse Egfr`).
- Small molecules and ions: chemical formula or accepted abbreviation, with the
  full name in `sub` on first occurrence.

## Numbers and units

- Every number on a figure comes from a `values` entry or a node/edge `label`
  with a `source`.
- Units follow the source; do not silently convert (e.g. 25 °C → 298 K).
- Relative sizes in a schematic are not quantitative; state "schematic, not to
  scale" in the caption when size carries no data.
