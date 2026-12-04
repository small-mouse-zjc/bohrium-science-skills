# Chart plan schema (`scichart/plan/v1`)

Charts are rendered from the table, not from numbers typed into the plan. The
plan names columns; the engine computes values and writes `data_map.csv`.

## Top level

| key | type | default | meaning |
|---|---|---|---|
| `case_id` | str | `""` | copied to `result.json` |
| `title` | str | `""` | metadata; panel titles are separate |
| `chart_type` | str | `bar` | `bar`, `line`, `scatter`, `box`, `heatmap`, `combo` |
| `width_mm`, `height_mm` | float | 90 / 70 | physical size |
| `font_pt` | float | 7 | base type size |
| `dpi` | int | 600 | PNG resolution |
| `data.path` | path | – | CSV/TSV/XLSX |
| `data.sheet` | str | first | XLSX sheet |
| `x` | object | – | `{column, label, unit}` |
| `y` | object | – | `{label, unit}` |
| `series` | list | – | see below |
| `line_series` | object | – | combo right axis |
| `annotations` | list | `[]` | significance brackets |
| `note` | str | `""` | n / error-bar meaning |
| `legend` | bool | true | show legend when > 1 series |
| `grid` | [r,c] | [1, n_panels] | multi-panel grid |
| `panels` | list | – | `{id, label, spec}` for multi-panel |

## Series

```json
{"column": "S_400", "error_column": "S_400_err", "label": "400 °C",
 "color": "#0072B2", "marker": "o"}
```

or aggregated from replicates:

```json
{"aggregate": {"group_column": "Catalyst", "value_column": "Selectivity",
               "error": "sd", "filter": {"Condition": "400"}},
 "label": "400 °C (mean ± s.d.)"}
```

`error`: `sd`, `sem`, `none`. The filter is applied before aggregation. `n` per
group is written to the data map; `note` must state it.

## Type-specific keys

| type | keys |
|---|---|
| `bar` | `stacked`, `value_labels`, `value_format`, `xtick_rotation` |
| `line` | `error_column` per series, `marker`, `log_y` |
| `scatter` | `x_column`, `y_column`, `size_column`, `fit` |
| `box` | `group_column`, `value_column`, `show_points`, `show_outliers` |
| `heatmap` | `row_column`, `series[].column`, `cmap`, `vmin`, `vmax`, `colorbar_label`, `annotate` |
| `combo` | bar series + `line_series.column` |

## Outputs

`figure.svg/pdf/png`, `chart_plan.json`, `data_map.csv` (element → series, row,
column, value, category, n), `qc_report.json`, `result.json`.

## Data-map contract

Each row of `data_map.csv` answers: which mark, which series, which source row
and column, what value. Aggregated marks point to the first contributing row and
carry `n`; the note states the aggregation. A reviewer can re-open the table and
recompute any mark.
