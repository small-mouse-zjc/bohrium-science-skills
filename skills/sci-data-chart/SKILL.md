---
name: sci-data-chart
description: Generate publication-quality data charts from real tables, binding every bar, point, error bar and heatmap cell to a source row/column, with editable SVG/PDF and a machine-readable data map. Use when a case asks for 科研数据图表, bar/line/scatter/box/heatmap/combo figures, style adaptation, axis and annotation checks, or redrawing a chart from supplied data. Do not use for conceptual schematics, pathway diagrams, or slide decks.
---

# 科研数据图表生成与编辑

图表的价值在**映射**：每一根柱高、每一个点、每一段误差线都能回到源表的某一行某一列。这里不靠"看图差不多"，而是让渲染器直接读表，并输出 `data_map.csv` 作为逐图元证据。

## 1. 适用与不适用

适用：柱状/分组柱/堆叠柱、折线、散点（含拟合）、箱线、热图、柱+线组合、多面板；期刊样式适配；轴标签/单位/图例/显著性标注核查；从 CSV/TSV/XLSX 重绘。

不适用：示意图、机制图、装置图、图形摘要（用对应绘图 Skill）；统计方法选择与因果推断；没有数据表、只有位图时的"精确还原"。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、数据表（CSV/TSV/XLSX）、可选的样式模板或目标图。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`figure.svg/pdf/png`、`chart_plan.json`、`data_map.csv`、`qc_report.json`、`result.json`。
- 预算 64 次请求 / 900 秒。先出图，再修标注。

## 3. 铁律：数字只从表里来

- 计划里**不写数值**，只写列名。`series[].column`、`error_column`、`x.column` 都必须存在于表头。
- 需要均值/误差时，用 `aggregate` 从原始重复测量计算，不手填均值。
- 图注中的 n、误差线含义（s.d./s.e.m./95% CI）必须与计算方式一致；不确定就写"as reported in the source"。
- 显著性标记只在来源给出检验与水平时添加；不自行计算 p 值，不把"看起来高"标成 `*`。

## 4. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/ingest.py data  --input /input --work /app/work
python /skills/weekly-skill/scripts/chart_skill.py inspect --data /input/data.csv
# 编辑 chart_plan.json
python /skills/weekly-skill/scripts/chart_skill.py build --plan /app/work/chart_plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile chart --plan /app/output/chart_plan.json --out /app/output
```

1. 读 `task.md`：图型、面板数、尺寸、目标期刊样式、必须标注的统计量。
2. `inspect` 看清表头、行数、缺失值、单位列；把"列名→图元"写成映射表再画。
3. 选图型（见 §5），写 `chart_plan.json`。
4. 构建后打开 PNG，检查柱高与源表首行/末行、误差线长度、图例顺序、刻度范围。
5. 用 `data_map.csv` 抽查 3 个图元的值与源表一致。
6. 交付前确认 `result.json.status == "ok"`。

## 5. 图型选择

| 数据形态 | 图型 | 要点 |
|---|---|---|
| 类别 + 1–3 组均值 ± 误差 | 分组柱 | 零基线；误差线含义写进图注 |
| 类别 + 多组构成比 | 堆叠柱 | 总和为 100% 时标出；颜色顺序固定 |
| 连续 x + 连续 y | 折线/散点 | 折线只用于有序 x；散点可加拟合与 R² |
| 分布/重复测量 | 箱线 + 散点 | 箱线须说明中位数/四分位；n 写图注 |
| 矩阵/多条件 | 热图 | 色阶范围、色条单位、缺失值颜色要说明 |
| 两个量级不同的指标 | 柱+线（双轴） | 双轴必须颜色对应，避免误导 |

## 6. chart_plan.json 要点

```json
{
  "case_id": "case-02",
  "chart_type": "bar",
  "width_mm": 90, "height_mm": 70, "font_pt": 7, "dpi": 600,
  "data": {"path": "/input/data.csv", "sheet": ""},
  "x": {"column": "Catalyst", "label": ""},
  "y": {"label": "CO selectivity", "unit": "%"},
  "series": [
    {"column": "S_400", "error_column": "S_400_err", "label": "400 °C"},
    {"aggregate": {"group_column": "Catalyst", "value_column": "Selectivity",
                   "error": "sd", "filter": {"Condition": "400"}},
     "label": "400 °C (mean ± s.d.)"}
  ],
  "annotations": [{"type": "significance", "x1": "Ni", "x2": "Co", "y": 72, "text": "**"}],
  "note": "Mean ± s.d. (n = 3 independent runs)."
}
```

- `error` 取值 `sd`、`sem`、`none`；`filter` 用列名→值限定子集。
- 多面板：顶层 `panels: [{"id":"a","label":"a","spec":{...}}, ...]`，`grid: [1,2]`。
- 热图：`series[].column` 为列，`row_column` 为行；`cmap`、`vmin`、`vmax`、`colorbar_label`。
- 组合图：`line_series` 指定右轴列。

## 7. 标注核查

- 轴：量、单位、量级（`×10³`）、对数轴是否与数据范围匹配；单位不要只写在图注。
- 图例：系列数 = 图例项数；颜色/标记与系列一一对应；堆叠顺序与图例顺序一致。
- 误差线：长度非零、含义明确、上下对称性说明（不对称要写）。
- 显著性：括号端点落在对应类别上；星号数量与检验水平一致。
- 样本量：每个均值组的 n 写进图注；缺失值不参与均值。
- 可读性：最终印刷宽度下字号 ≥ 6 pt，类别标签不重叠（旋转或换行）。

## 8. 质量闸门

`chart_skill.py` 检查：列存在、轴标签、单位、图元绑定数、SVG 文字、PDF 文本、导出文件。

`audit.py --profile chart` 追加：是否有 n/误差线说明、是否有未绑定的图元。

交付前：

- [ ] `data_map.csv` 至少 3 行与源表逐一核对
- [ ] `pdftotext figure.pdf` 能读出轴标签与图例
- [ ] 颜色在灰度打印下仍可区分（必要时应任务要求改为图案/线型编码）
- [ ] 图注说明 n、误差线、显著性来源
- [ ] 画布 ≤ 目标期刊栏宽（单栏 85 mm，双栏 180 mm）

## 9. 失败处置

| 现象 | 处置 |
|---|---|
| 列名不存在 | 回看 `inspect` 的真实表头；不要猜同义词 |
| 只有图片、没有表 | 不伪造数值；可重绘"结构示意"并标 `values_read_from_image: true`，或说明无法定量 |
| 缺失值 | 保留 NaN，图注说明缺失数量；不要用 0 代替 |
| 误差线全零 | 检查是否选错误差列；若源表只有 1 次重复，去掉误差线并写明 |
| 标签重叠 | 旋转 30–45°、换行、或改为横向条形图 |
| 导出字体缺失 | 引擎嵌入 Noto/DejaVu；若期刊要求特定字体，记录替换 |

## 10. 边界

不做统计检验、不选统计模型、不补做缺失实验。图上的拟合线仅在任务要求时添加，并报告斜率/截距/R² 与 n；不得把拟合外推到数据范围之外。

## 11. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/chart_skill.py inspect --data /input/data.csv
python /skills/weekly-skill/scripts/chart_skill.py build --plan /app/work/chart_plan.json --out /app/output
```

输出 `figure.svg/pdf/png` 与逐图元 `data_map.csv`；示例仅说明接口，不代表正式案例结果。
