---
name: paper-to-academic-deck
description: Turn a paper into a defensible academic slide deck: extract the paper's own mainline, give every slide one claim with a page/figure citation, write speaker notes that add transition and defence, and build inside a template with rendered PDF/PNG checks. Use when a case asks for 论文转学术PPT, paper-to-slides, conference/group-meeting deck, or page-level evidence mapping. Do not use for template re-skinning only (use academic-deck-template-adaptation) or pure content planning without slides (use academic-talk-organization).
---

# 论文转学术 PPT

论文是连续的，幻灯片是页级离散的。转换不是把段落切块，而是重建一条可讲的主线：**每页一个主张，主张背后挂着一张图、一张表或一段结论**。

## 1. 适用与不适用

适用：论文→组会/答辩/会议/评审 PPT；需要页级证据映射、讲稿备注、模板内成稿。

不适用：只换模板不改内容（用 `academic-deck-template-adaptation`）；只做汇报内容组织、不要求成稿（用 `academic-talk-organization`）；科研绘图本身。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、论文 PDF、可选模板/起始稿。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`deck.pptx`、`deck.pdf`、`slide-*.png`、`deck_plan.json`、`evidence_map.json`、`deck_manifest.json`、`qc_report.json`、`result.json`。
- 预算 64 次请求 / 900 秒；页数上限以 `task.md` 为准。

## 3. 主线提取（先写五句话，再做页）

1. **问题**：论文要解决什么，为什么现在重要。
2. **缺口**：已有工作缺什么（不是"研究较少"）。
3. **做法**：一句话方法 + 一个关键条件。
4. **证据**：2–4 组结果，每组一个数字/图。
5. **主张**：作者结论，强度与证据匹配（相关/因果/外推）。

这五句话写不出来，不要开始排版。写进 `deck_plan.mainline`，每句带 `source`。

## 4. 页序模板（可按任务裁剪）

| 页角色 | 内容 | 证据 |
|---|---|---|
| `title` | 题目、作者、场合 | 首页 |
| `question` | 问题 + 一张情境图 | 摘要/引言 |
| `gap` | 已有方法的局限 | 引言段 |
| `method` | 方法主线，≤ 3 条 | 方法节 + 流程图 |
| `result` ×2–4 | 每页一个主张 + 主图 | 对应 Fig./Table |
| `comparison` | 与基线/文献对比 | 对比图/表 |
| `limitation` | 边界与未解释现象 | 讨论 |
| `conclusion` | 结论 + 下一步 | 结论节 |

一页只回答一个问题；标题写成**结论句**（"Ni/Al2O3 reaches 63% CO selectivity at 450 °C"），不要写"结果 2"。

## 5. 图表引用规则

- 每页 `figure.source` 写清 `Fig. 3b` / `Table 1` / `p.6`；图注保留原编号与单位。
- 图号与正文引用必须对得上；不确定时回 PDF 核对，不凭记忆。
- 示意图不能当实验数据展示；在图注写"scheme"或"illustration"。
- 图片按容器等比缩放，不拉伸；分辨率不足时在 `uncertainties` 说明。
- 能从数据重绘的图用 `sci-data-chart` 重绘；不能重绘的引用原图。

## 6. 讲稿备注

每页备注包含三件事，且**不重复页面文字**：

1. 过渡：上一页到这一页为什么跳。
2. 强调：这页最容易被记住的一句话。
3. 防守：最可能被问的一个问题 + 一句回答。

备注 40–90 字；结论页备注给出"能说到什么程度、不能说什么"。

## 7. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
python /skills/weekly-skill/scripts/deck_skill.py inspect --template /input/template.pptx
# 写 deck_plan.json（mainline + slides）
python /skills/weekly-skill/scripts/deck_skill.py build --plan /app/work/deck_plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck --out /app/output
```

`deck_plan.json` 片段：

```json
{
  "case_id": "case-06", "template": "/input/template.pptx",
  "audience": "group meeting", "duration_min": 10, "max_slides": 10,
  "mainline": {"question": "...", "gap": "...", "approach": "...", "evidence": "...", "claim": "..."},
  "slides": [
    {"layout": "Title and Content", "role": "result",
     "title": "Ni/Al2O3 reaches 63% CO selectivity at 450 °C",
     "bullets": ["Mean ± s.d., n = 3", "Co and Cu controls lower"],
     "figure": {"path": "/app/work/fig2b.png", "caption": "Figure 2b. CO selectivity versus temperature.", "source": "Fig. 2b"},
     "notes": "过渡：从方法转到性能。强调 450 °C 的差距。若被问稳定性，指向补充图 S3。",
     "evidence": [{"claim": "63% at 450 °C", "source": "p.6, Fig. 2b"}]}
  ]
}
```

## 8. 质量闸门

`deck_skill.py` 检查：占位符填充、字号适配、模板主题字体未变、PDF 页数与 PPTX 一致、PDF 文本可提取、字体嵌入、图片等比。

`audit.py --profile deck` 追加：主线角色是否齐全、每页是否有证据、备注是否缺失/重复、图表是否有来源与图注。

交付前：

- [ ] 每页标题是结论句，不是"方法/结果"
- [ ] 每个数字能在 PDF 中找到（页码 + 图/表）
- [ ] 图号、图注、正文引用三者一致
- [ ] 备注不重复页面文字，且每页都有
- [ ] 页数 ≤ 上限，按 `seconds` 估算能讲完
- [ ] 导出 PDF 打开无字体替换、无图片裁切

## 9. 失败处置

| 现象 | 处置 |
|---|---|
| 论文无图/图不可提取 | 用表格重绘或文字要点；图注写"data not shown in source" |
| 图表是位图、无法取数 | 引用原图并标分辨率；不重绘假曲线 |
| 模板版式不足 | 用最接近的版式 + 备注说明；不要新建全屏文本框替代母版 |
| 页数超限 | 合并结果页、把方法压到一页；不删结论与限制 |
| 字体缺失 | 用模板主题字体；导出后 `pdffonts` 检查嵌入 |
| 讲稿超时 | 按每页 `seconds` 重排，删细节页而不是加快语速 |

## 10. 边界

不做论文精读结论的再创造、不改作者结论的强度、不做统计重算。论文没有的图不补，论文没有的数字不写。多篇文献对比时，明确区分"本文结果"与"他人结果"。

## 11. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/deck_skill.py build --plan /app/work/deck_plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck --out /app/output
```

输出可编辑 `deck.pptx`、渲染 `deck.pdf`、逐页 `slide-*.png` 与 `evidence_map.json`；示例仅说明接口，不代表正式案例结果。
