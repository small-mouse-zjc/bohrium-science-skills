---
name: apparatus-route-figure
description: Draw experimental apparatus, process flows and technical-route diagrams from component lists and protocol text, with reusable component glyphs, correct port-to-port connections, numbered steps and phase milestones, and automatic re-layout when the topology changes. Use when a case asks for 实验装置图, 技术路线图, flow rig, reactor schematic, or process workflow. Do not use for biological pathways or data charts.
---

# 实验装置与技术路线图

装置图不是"设备插画"，而是**拓扑 + 方向 + 编号**。本 Skill 用"组件—接口—连接—步骤—阶段"的结构化表示来布图：组件是复用的图元，连接由端口规则生成，输入变了就重新布图，而不是挪动一张固定死的老图。

## 1. 适用与不适用

适用：反应装置/台架、管路与物料流、单元操作序列、样品前处理流程、技术路线（阶段—任务—里程碑）、方法对比流程。

不适用：生物信号通路；纯概念关系图；需要数值映射的数据图。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、方法段落/装置清单/工艺描述。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`figure.svg/pdf/png`、`plan.json`、`provenance.json`、`qc_report.json`、`audit.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 两条硬规则

1. **连接必须来自材料**：每个接口/管路都要有原文依据；不能因为"看起来应该连"就补一条线。缺失的连接画成断头并标 `inferred`，在图注说明。
2. **方向必须成立**：`from` 是物料/能量/信息的来源，`to` 是去向。分流用一个源多条边，合流用多条边一个目标；回流用 `feedback: true` 并绕行。

## 4. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
# 编辑 plan.json：先组件与接口，再连接与编号
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile apparatus --plan /app/output/plan.json --out /app/output
```

1. 从方法段落抽取**组件清单**：名称、型号/参数（如有）、数量、来源句。
2. 抽取**连接**：A 出口 → B 入口，介质（气/液/固/热/信号），来源句。
3. 抽取**步骤**：编号、动作、条件（温度/时间/流量）、来源句；步骤与技术路线分开建模。
4. 选布局：装置用 `panel` + 手动 `x/y` 保持工艺顺序；技术路线用自动分层（不写坐标），阶段用 `phase` 节点。
5. 构建后检查：是否有孤立设备、断头箭头、编号跳号、参数与原文不符。
6. 输入变化时只改 `nodes`/`edges`，重新 `build`，布局与端口自动重算。

## 5. plan.json 要点

```json
{
  "kind": "apparatus",
  "canvas": {"width_mm": 180, "height_mm": 105, "font_pt": 7},
  "panel_arrangement": "row",
  "panels": [{"id": "a", "label": "a", "weight": 1.4}, {"id": "b", "label": "b", "weight": 1.0}],
  "regions": [{"id": "hot", "panel": "a", "rect": [0.3, 0.25, 0.34, 0.62], "label": "Heated zone"}],
  "nodes": [
    {"id": "mfc", "label": "MFC", "sub": "50 mL min⁻¹", "kind": "device", "icon": "sensor",
     "panel": "a", "x": 0.22, "y": 0.55, "source": {"page": 5, "quote": "mass-flow controller"}},
    {"id": "bed", "label": "Packed bed", "sub": "1.0 g, 5% Ni/Al2O3", "kind": "device",
     "shape": "cylinder", "panel": "a", "x": 0.45, "y": 0.55,
     "source": {"page": 5, "quote": "1.0 g of 5% Ni/Al2O3 was loaded"}}
  ],
  "edges": [
    {"id": "f1", "from": "mfc", "to": "bed", "type": "flow", "route": "orthogonal",
     "source": {"page": 5, "quote": "the gas mixture was fed to the reactor"}}
  ]
}
```

组件图元（`icon`）：`pump`、`valve`、`flask`、`furnace`、`reactor`、`sensor`、`balance`、`computer`、`cell`、`molecule`。外形（`shape`）：`rect`、`round`、`cylinder`、`vial`、`hexagon`、`diamond`、`chevron`。

- 装置：给 `x/y` 保持工艺顺序，引擎只做最小避让；不写坐标则按连接自动分层，适合路线图。
- 技术路线：`phase` 节点表示阶段，`step` 节点表示任务；`level` 控制阶段行。
- 参数写在 `sub`（温度、流量、装量），不要塞进标题。

## 6. 语义与编号

| 关系 | 类型 | 画法 |
|---|---|---|
| 物料流 | `flow` | 实线粗箭头 |
| 能量/热 | `signal` | 细实线箭头，标注 heat/cooling |
| 信号/控制 | `signal` | 细虚线或点线，标注 controller |
| 先后 | `sequence` | 实线箭头 + 编号 |
| 回流 | `feedback` | 从下游绕外侧回上游 |
| 分流/合流 | 多条 `flow` | 同一源/目标，避免交叉 |

步骤编号必须从 1 连续；正文用 "first/then/finally" 时，图上的编号要能逐条对照。技术路线的阶段用 I/II/III 或 1/2/3，不与步骤编号混用。

## 7. 质量闸门

引擎检查：重叠、越界、边穿节点、缺来源、文字对比度、PDF 文本、字体嵌入。

`audit.py --profile apparatus` 追加：步骤编号连续、序列边覆盖步骤、流向图连通、孤立单元、未知图标。

交付前：

- [ ] 每个组件在原文有名称/参数
- [ ] 每条管路有起点、终点、介质
- [ ] 编号连续且与正文顺序一致
- [ ] 分流/合流没有断头箭头
- [ ] 加热/冷却/控制线与物料流可区分
- [ ] 输入拓扑变化后能一键重绘（不依赖手工挪图）

## 8. 失败处置

| 现象 | 处置 |
|---|---|
| 只给文字没给连接 | 按工艺顺序画虚线并标 `inferred`，图注说明"connection inferred from sequence" |
| 接口冲突 | 以原文为准；冲突处在 `uncertainties` 列出两种说法 |
| 设备太多 | 分 panel（反应区/分离区/分析区），或把同类并联设备合并并标 ×n |
| 管路交叉 | 用 `route: "orthogonal"`；仍交叉则调整 `x/y` 留通道 |
| 画布溢出 | 减少单行设备数，改为两行或缩小字号（≥ 6 pt） |

## 9. 边界

不判断工艺是否合理、不计算物料/能量平衡、不补全缺失参数。图中数值只搬运来源；没有给出的温度/流量写"n.r."或不写。

## 10. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile apparatus --out /app/output
```

输出 `figure.svg/pdf/png` 与 `provenance.json`；示例仅说明接口，不代表正式案例结果。
