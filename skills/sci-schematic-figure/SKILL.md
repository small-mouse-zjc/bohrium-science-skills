---
name: sci-schematic-figure
description: Build source-bound, editable scientific schematics (concept, workflow, structure and relationship diagrams) from a paper, methods text or sketch, with SVG/PDF/PNG export and per-element provenance. Use when a case asks for a 科研示意图, relationship schematic, workflow/concept diagram, or an editable figure regenerated from source material. Do not use for data charts (use sci-data-chart), pathway/mechanism biology (use bio-mechanism-pathway-figure), apparatus/technical routes (use apparatus-route-figure), or slide decks.
---

# 科研示意图生成与编辑

把来源材料变成一张**每个元素都能追溯、每个关系都有语义、交付后可继续编辑**的示意图。判断标准不是"画得像"，而是：实体与关系能否回到原文，层级与方向是否成立，别人能否打开源文件改一个标签再导出。

## 1. 适用与不适用

适用：研究流程、概念关系、结构组成、实验步骤示意、材料/器件结构、方法对比、因果链。

不适用：需要真实数值映射的统计图（用 `sci-data-chart`）、生物通路机制（用 `bio-mechanism-pathway-figure`）、装置管路与技术路线（用 `apparatus-route-figure`）、以单页叙事为目标的图形摘要（用 `graphical-abstract-figure`）。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`，以及 PDF/表格/草图等实际文件。**以文件字节为准，不以文件名或领域标签推断内容。**
- 工作区：`/app/work`；交付：`/app/output`。
- 预算：64 次模型请求、900 秒、单次回复 16k tokens。先产出可交付的部分，再迭代。
- 资源：最多 50 个 UTF-8 文本文件、单文件 500 KB、总计 2 MB，无符号链接。
- 输出至少包含：`figure.svg`（分层、文字可编辑）、`figure.pdf`（矢量、字体嵌入）、`figure.png`（600 dpi）、`plan.json`、`provenance.json`、`qc_report.json`、`result.json`。

## 3. 铁律：没有来源的墨迹不画

每个 `node`/`edge` 必须带 `source`（`file`、`page`、`quote`），或显式 `"inferred": true` 并在 `plan.uncertainties` 与 `result.json` 中说明。来源材料没有的基因名、浓度、时间点、单位、箭头，一律不补。宁可少一个装饰元素，不可多一个错误论断。

## 4. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/ingest.py scaffold --input /input --work /app/work --kind schematic
# 读 brief.md，核对每页文本与图注；然后编辑 plan.json
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile schematic --plan /app/output/plan.json --out /app/output
```

1. **读题**：先完整读 `task.md`，记下要求的图型、画布、导出格式、必须出现的元素和 `case.json` 的 `output_contract` 字段。
2. **取证**：`ingest.py brief` 生成 `brief.md`，含逐页文本、图注、章节锚点。对每个要画的实体，在 PDF 中定位到页码与一句原文；写入 `source.quote`（≤120 字符）。
3. **列清单**：先写 `entities`（实体、类型、所属层级）和 `relations`（from、to、语义、方向、证据），再决定布局。**先关系后图形**，不要先摆框再补线。
4. **定布局**：层次关系用自动分层（不写 `x/y`）；需要精确对位的结构/流程用 `x/y`（0–1 面板坐标）。节点数 > 8 时用 `panel` 分区或 `regions` 分组。
5. **画**：`fig_skill.py build` 一次生成 SVG/PDF/PNG，并把解析后的实际坐标写回 `plan.json`。
6. **查**：读 `qc_report.json` 与 `audit.json`；打开 `figure.png` 目视检查重叠、断头箭头、文字溢出、图例与语义是否一致。
7. **交付**：`result.json` 已由脚本写入；确认 `outputs` 路径存在，`issues` 为空或已在 `uncertainties` 中说明。

## 5. plan.json 要点

```json
{
  "case_id": "case-01",
  "kind": "schematic",
  "title": "Workflow for catalyst screening",
  "canvas": {"width_mm": 180, "height_mm": 100, "dpi": 600, "font_pt": 7},
  "panels": [{"id": "a", "label": "a", "title": ""}],
  "regions": [{"id": "stage1", "rect": [0.02, 0.55, 0.45, 0.4], "label": "Stage I"}],
  "nodes": [
    {"id": "prep", "label": "Precursor synthesis", "kind": "step", "panel": "a",
     "source": {"file": "paper.pdf", "page": 4, "quote": "The precursor was synthesised by ..."}}
  ],
  "edges": [
    {"id": "e1", "from": "prep", "to": "calc", "type": "sequence", "label": "350 °C, 2 h",
     "source": {"page": 4, "quote": "calcined at 350 °C for 2 h"}}
  ],
  "legends": [],
  "annotations": []
}
```

- `kind` 取值：`step`、`phase`、`device`、`material`、`sample`、`concept`、`data`、`note`。
- `shape` 取值：`rect`、`round`、`stadium`、`ellipse`、`diamond`、`hexagon`、`document`、`cylinder`、`vial`、`chevron`、`note`。
- 语义边：`sequence`（先后）、`flow`（物料/能量流）、`contain`（包含）、`signal`（影响/信号）、`activate`/`inhibit`（促进/抑制）、`bind`（结合）、`feedback`（反馈）。
- 层级：给节点写 `level`（0 为顶层），自动布局按最长路径分层；`feedback: true` 的边不参与分层。
- 图例：`legends[].items[]` 只放数据编码（颜色/形状/线宽的含义）；语义边图例由引擎按实际使用的边类型自动生成。
- 中文标签直接用 UTF-8；引擎使用 Noto Sans CJK，PDF 会嵌入字体。

## 6. 语义规则

| 关系 | 画法 | 常见错误 |
|---|---|---|
| 先后/流程 | 实线箭头 + 序号 | 箭头反向、编号与正文不符 |
| 包含 | 区域边框包住子元素 | 画成并列节点 |
| 促进 | 实线箭头 | 与"结合"混用 |
| 抑制 | 实线 + 端部横杠 | 画成普通箭头 |
| 结合 | 实线 + 空心圆端点 | 画成激活 |
| 反馈 | 从下游回到上游，绕行不穿框 | 直接穿过中间节点 |

同一条边只表达一种语义；复合关系拆成两条边并分别给证据。

## 7. 质量闸门

`fig_skill.py` 已检查：节点重叠、越界、边穿节点、缺来源、文字对比度、色盲可分辨性、PDF 文字可提取、字体嵌入、SVG 文字节点与命名分组、PNG 非空。

`audit.py --profile schematic` 追加检查：实体数量、层级方向、包含关系是否误画成边、孤立实体、边类型是否属于本任务。

交付前逐条确认：

- [ ] `result.json.status == "ok"`（或 `partial` 且 `issues` 全部有解释）
- [ ] 每个实体/关系在 `provenance.json` 中有页码与引文
- [ ] `figure.svg` 中标签是 `<text>`，可在 Inkscape/Illustrator 中改字
- [ ] `pdftotext figure.pdf` 能读出主要标签；`pdffonts` 显示 `emb yes`
- [ ] 图例项与实际使用的颜色/线型/箭头一一对应
- [ ] 画布尺寸与 `task.md` 要求一致（默认 180 mm 双栏）

## 8. 失败处置

| 现象 | 处置 |
|---|---|
| 缺来源 | 标 `inferred: true`，在 `uncertainties` 写明"来源未给出，按常识补全，需作者确认"；不要伪造页码 |
| 文字溢出 | 缩短标签（≤ 3 行）或增大 `max_width_mm`；不要缩到 6 pt 以下 |
| 节点重叠 | 手动布局时改 `x/y`；自动布局时减少同层节点或拆 panel |
| 边穿节点 | 改 `route: "orthogonal"`；仍失败则调整节点位置 |
| 字体缺失 | 引擎自动用 Noto Sans CJK；若目标期刊要求 Times，导出后在说明中注明替换字体 |
| 导出失败 | 保留 `figure.svg` 与 `plan.json`，在 `result.json` 写 `status: partial` 并给出错误原文 |

## 9. 边界

不判断实验方案是否科学、不重算统计量、不做艺术插画。示意图里的数值只搬运来源，不推导新数值。无法从材料确定的相对大小/距离用等距布局，并在图注说明"示意，非按比例"。

## 10. 最小调用示例（示例，不是正式答案）

输入：一段方法描述 + 一张流程图任务。

```bash
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
```

`plan.json` 片段：

```json
{"nodes":[{"id":"a","label":"Drying","kind":"step","source":{"page":2,"quote":"dried at 80 °C"}},
          {"id":"b","label":"Calcination","kind":"step","source":{"page":2,"quote":"calcined at 500 °C"}}],
 "edges":[{"id":"e1","from":"a","to":"b","type":"sequence","source":{"page":2,"quote":"then calcined"}}]}
```

输出：`figure.svg/pdf/png`、`plan.json`、`provenance.json`、`qc_report.json`、`result.json`。示例输出仅用于说明接口，不代表任何正式案例结果。
