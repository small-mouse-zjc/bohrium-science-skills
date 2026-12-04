---
name: graphical-abstract-figure
description: Compose a single-page graphical abstract that carries problem, method, core result and conclusion with a deliberate reading order, source-bound entities, data encoding and a legend, exported as editable SVG/PDF/PNG at journal size. Use when a case asks for Graphical Abstract, 图形摘要, visual abstract, or a one-page summary figure. Do not use for full slide decks or multi-page posters.
---

# Graphical Abstract（图形摘要）

图形摘要是一页**论证**，不是信息图。读者应在 10 秒内按"问题→方法→结果→结论"读完主线，并且每个实体、每条箭头、每个数字都能回到来源。版式服务于这条阅读路径，而不是反过来。

## 1. 适用与不适用

适用：论文/基金/汇报的单页图形摘要；需要把研究问题、方法、核心结果、结论压缩成一套视觉语言；需要稳定复现同一版式。

不适用：多页 PPT（用 deck Skills）；完整机制图（用 mechanism）；数据图（用 chart）。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、论文 PDF/摘要/图注。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`figure.svg/pdf/png`、`plan.json`、`provenance.json`、`qc_report.json`、`audit.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 四拍结构（必须齐全）

在 `plan.beats` 中显式写出，每拍至少一句来源：

```json
"beats": {
  "problem":  {"text": "CO selectivity collapses at high conversion", "source": {"page": 1}},
  "method":   {"text": "Ni/Al2O3 packed bed, 350–450 °C", "source": {"page": 5}},
  "result":   {"text": "63% CO selectivity at 450 °C", "source": {"page": 6, "quote": "63%"}},
  "conclusion": {"text": "Support acidity controls the competing pathway", "source": {"page": 8}}
}
```

- 问题：一句话，不超过 12 个词。
- 方法：一张装置/流程缩略图或 2–3 个关键条件，不铺完整方法。
- 结果：一个主数值或一条主趋势，必须带单位与 n。
- 结论：一句话，强度与证据匹配（相关不能说成因果）。

## 4. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/ingest.py scaffold --input /input --work /app/work --kind graphical_abstract
# 写 beats 与 3–4 个 panel，再填实体
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile graphical --plan /app/output/plan.json --out /app/output
```

1. 从摘要、图注、结论中各取一句，填 `beats`；没有的拍不要编，标 `inferred` 或删。
2. 定阅读顺序：默认左→右 3–4 栏（问题 | 方法 | 结果 | 结论），纵向堆叠只用于结果需要高度时。
3. 每个 panel 只放一个主张；panel 内实体 ≤ 5 个，边 ≤ 6 条。
4. 结果拍用一个真实图表或一个主数值 + 误差，不用装饰性曲线。
5. 加 1–4 号 callout 串起阅读顺序；callout 不遮挡实体。
6. 构建后缩小到 50% 目视检查：主线是否仍可读，字号是否 ≥ 5 pt。

## 5. 版式规则

- 画布：期刊常见 180 × 120 mm（双栏）或 1200 × 675 px（16:9 汇报）；以 `task.md` 为准。
- 视觉层级：结论/主数值最大（≥ 9 pt 等效），panel 标题次之，注释最小；不超过 3 级。
- 留白：panel 间距 ≥ 4 mm；不要把画布填满。
- 颜色：最多 5 个分类色；通过色盲与灰度检查；颜色必须对应图例。
- 文字：图上总词数 ≤ 90；句子改成名词短语；方法细节进图注。
- 比例：示意图标 "schematic, not to scale"；有比例尺时必须标单位。

## 6. 数据编码

- 主结果若是数值，写成 `values` 并给 `source`；图上显示的数字与 `values` 完全一致。
- 颜色/面积/长度编码时，`legends` 给出分档与来源；没有分档数据就不要用连续色阶。
- 误差线/置信区间必须说明含义；只有一个重复时不要画误差线。

## 7. 质量闸门

引擎检查：重叠、越界、边穿节点、缺来源、对比度、色盲、PDF 文本、字体嵌入。

`audit.py --profile graphical` 追加：四拍是否齐全、panel 数、图上词数、实体是否过多。

交付前：

- [ ] 四拍齐全，且每拍有来源
- [ ] 10 秒测试：遮住细节只看大标题与主数值，仍能说出结论
- [ ] 50% 缩放后无重叠、无小于 5 pt 的文字
- [ ] 颜色在灰度下仍能区分（至少靠形状/位置冗余）
- [ ] 图注给出 n、误差含义、示意图声明
- [ ] 同一 plan 重复构建得到同一版式（确定性）

## 8. 失败处置

| 现象 | 处置 |
|---|---|
| 材料没有明确结论 | 用"结果"拍代替"结论"拍，并在 `uncertainties` 说明 |
| 四拍放不下 | 合并方法与问题为一栏，结论独立；不要删结果 |
| 文字太多 | 把条件/样本量移入图注，图上只留主数值 |
| 主结果不是数值 | 用一条趋势箭头 + 定性描述，不给伪数字 |
| 颜色不够用 | 改用形状/位置编码，不增加色相 |

## 9. 边界

不写论文摘要、不做统计分析、不把相关性升级为因果。图形摘要是索引，不是证据本身；所有定量声明必须能回到正文/图表。

## 10. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/fig_skill.py build --plan /app/work/plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile graphical --out /app/output
```

输出单页 `figure.svg/pdf/png` 与 `beats` 证据映射；示例仅说明接口，不代表正式案例结果。
