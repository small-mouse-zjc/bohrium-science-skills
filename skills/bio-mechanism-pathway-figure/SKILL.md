---
name: bio-mechanism-pathway-figure
description: Draw publication-grade biological mechanism and pathway diagrams from text, with correct entity naming (gene vs protein), activation/inhibition/modification/transport semantics, compartment and membrane localisation, feedback loops, and editable SVG/PDF. Use when a case asks for 生物机制图, 通路图, signalling cascade, regulatory network, or a mechanism schematic judged on scientific correctness. Do not use for non-biological flowcharts or data charts.
---

# 生物机制图与通路图

机制图是一份可以被逐条质疑的陈述。一个箭头画反，图就变成错误论断。本 Skill 把"文字里的机制"先变成**实体—边—区室**三元组，再布图；所有判断以来源句子为准，不以常识补全。

## 1. 适用与不适用

适用：信号通路、基因调控网络、代谢/转运、免疫细胞互作、受体—胞内—核内层级、反馈环、多区室机制。

不适用：非生物的流程/装置图；需要真实数值映射的表达量统计图；纯概念示意图。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、论文 PDF/图注/机制段落。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`figure.svg/pdf/png`、`plan.json`、`provenance.json`、`qc_report.json`、`audit.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 三条硬规则

1. **命名**：基因符号斜体（`italic: true`），蛋白正体（`italic: false`）；物种前缀（human/mouse）在首次出现时写清；复合物用冒号（`CDK4:CCND1`），家族用"family"而不是单个成员。来源没写的基因名不补。
2. **方向**：边的 `from` 是上游/施加者，`to` 是下游/被作用者。抑制是 `inhibit`（端部横杠），不是带箭头的 `activate`；结合是 `bind`（空心圆端点）；磷酸化/泛素化是 `modify` 并在 `label` 写 `P`/`Ub`。
3. **定位**：跨膜受体必须用 `shape: "transmembrane"` 且图中有 `membranes` 带；胞外、胞质、核内用 `regions` 明确包住；受体不能画在膜内，核内事件不能画在胞质。

## 4. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/ingest.py scaffold --input /input --work /app/work --kind mechanism
# 读机制段落与图注，编辑 plan.json
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile mechanism --plan /app/output/plan.json --out /app/output
```

1. 在原文中定位机制段落（Results 的机制小节、图注、讨论）。逐句抽取"谁作用于谁、做什么、在哪"。
2. 先写实体清单：名称、类型（gene/protein/complex/cell/organelle/ion）、区室、来源句。
3. 再写边清单：类型、方向、证据强度（`strong`/`genetic`/`inferred`）、来源句。
4. 布置区室与膜，再放节点；线性通路用自动分层，分支/反馈用手动坐标或 `level`。
5. 构建后逐条对照 §6 的"审稿人检查表"。
6. 任何无法确定的方向/区室，标 `inferred: true` 并在 `uncertainties` 写"需实验确认"。

## 5. plan.json 要点

```json
{
  "kind": "mechanism",
  "canvas": {"width_mm": 180, "height_mm": 120, "font_pt": 7},
  "flow": "TB",
  "regions": [
    {"id": "ext", "rect": [0.02, 0.72, 0.96, 0.25], "label": "Extracellular", "style": {"fill": "extracellular"}},
    {"id": "cyto", "rect": [0.02, 0.12, 0.96, 0.56], "label": "Cytosol", "style": {"fill": "cytosol"}},
    {"id": "nuc", "rect": [0.22, 0.14, 0.56, 0.22], "label": "Nucleus", "style": {"fill": "nucleus"}}
  ],
  "membranes": [{"rect": [0.02, 0.68, 0.96, 0.035]}],
  "nodes": [
    {"id": "egfr", "label": "EGFR", "kind": "protein", "italic": false,
     "shape": "transmembrane", "x": 0.5, "y": 0.695,
     "source": {"page": 3, "quote": "EGFR dimerises upon EGF binding"}}
  ],
  "edges": [
    {"id": "e1", "from": "egfr", "to": "ras", "type": "activate", "route": "orthogonal",
     "source": {"page": 3, "quote": "EGFR activation recruits SOS and activates RAS"}}
  ]
}
```

- 自动分层：不写 `x/y`，按最长路径排层；`feedback: true` 的边反向绕行。
- 手动定位：`x/y` 为面板内 0–1 坐标；引擎会自动消除重叠并把实际坐标写回计划。
- 节点大小：`max_width_mm` 控制换行宽度；复合物/长名称给 34–40 mm。
- 证据强度：`"evidence": "genetic"` / `"biochemical"` / `"inferred"`，渲染不显示，但写入 provenance，供复核。

## 6. 审稿人检查表

| 检查 | 错误示例 | 正确做法 |
|---|---|---|
| 基因/蛋白 | 蛋白名写成斜体 | 基因斜体、蛋白正体 |
| 同义名 | 同一实体两个名字两个框 | 合并，注同义名 |
| 复合物 | 把 CDK4 与 CCND1 画成上下游 | 画成一个复合物节点 |
| 激活/抑制 | 抑制用箭头 | 端部横杠 |
| 修饰 | 只写"regulates" | `modify` + `P`/`Ub`/`Me` |
| 方向 | 配体在下游 | 配体→受体→胞内→核 |
| 跨膜 | 受体整个在胞内 | 跨膜形态 + 膜带 |
| 区室 | 核内转录画在胞质 | 核区包住核内事件 |
| 反馈 | 反馈线穿过中间节点 | 从下游绕外侧回上游 |
| 证据 | 图中出现原文没有的浓度/时间 | 删除或标 inferred |

## 7. 图例与数据编码

- 语义边图例由引擎按实际使用的类型自动生成，不能手写一套、图上画另一套。
- 如果颜色/线宽/节点大小编码表达量、显著性、置信度或时间点，必须在 `legends` 中给出来源与分档；没有数据就改用形状/位置编码，不用颜色暗示数值。
- 通路方向用布局表达（上→下或左→右），不要只靠箭头图例。

## 8. 质量闸门

引擎检查：重叠、越界、边穿节点、缺来源、文字对比度、色盲区分、PDF 文本、字体嵌入、SVG 命名分组。

`audit.py --profile mechanism` 追加：边类型合法性、修饰边是否有标签、区室是否缺失、跨膜蛋白是否有膜、基因/蛋白斜体是否标注、孤立实体。

交付前：

- [ ] 每个实体能在原文找到名称与定位句
- [ ] 每条边能回答"谁、对谁、做什么、在哪"
- [ ] 抑制/结合/修饰三类端点样式可区分
- [ ] 受体跨膜、核内事件在核区
- [ ] `result.json` 的 `uncertainties` 列出所有 inferred 边

## 9. 失败处置

| 现象 | 处置 |
|---|---|
| 原文只说"crosstalk" | 不猜方向；画成无箭头虚线并标 `inferred`，或省略 |
| 同一蛋白多个别名 | 统一为一个主名，`sub` 写别名 |
| 区室信息缺失 | 只画实体与边，不画膜/区室，并在图注说明"localisation not specified" |
| 节点过多 | 按区室分 panel，或把同一复合物成员合并 |
| 反馈线穿框 | `route: "orthogonal"`，必要时手动 `x/y` 留出外侧通道 |
| 文字溢出 | 缩短 label，把全名放 `sub` |

## 10. 边界

不判断机制是否成立、不补做实验、不把相关性写成因果。来源中的"may/possibly"对应 `inferred` 或虚线；不要把推测画成实线激活。

## 11. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile mechanism --out /app/output
```

输出 `figure.svg/pdf/png` 与逐元素 `provenance.json`；示例仅说明接口，不代表正式案例结果。
