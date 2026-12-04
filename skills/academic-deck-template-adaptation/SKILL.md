---
name: academic-deck-template-adaptation
description: Rebuild an existing academic deck inside a different master template by inheriting its layouts and placeholders, remapping every slide, scaling type and figures to the new grid, and verifying master/layout/theme/export consistency page by page. Use when a case asks for 学术PPT模板与格式适配, template re-skin, master/layout compliance, or fixing a deck that only changed its background. Do not use when no template is supplied or when the task is content generation from scratch.
---

# 学术 PPT 模板与格式适配

"换模板"不是换背景图。真正要做的是：读清新模板的**母版—版式—占位符—主题字体/色**，把每一页的内容重新放进正确的版式，并让字号、位置、页脚、图注按新网格重新计算。只改背景、字体不继承、图表拉伸，都是没套上。

## 1. 适用与不适用

适用：把旧稿/初稿套进单位或会议模板；检查母版继承；统一字号阶梯与页脚；批量修版式；导出 PDF/PNG 与 PPTX 一致性核查。

不适用：没有模板文件、需要从论文生成内容（用 `paper-to-academic-deck`）；单页内容改写（用 `academic-deck-generation-editing`）。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、源稿 `source.pptx`、目标模板 `template.pptx`。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`deck_adapted.pptx`、`deck_adapted.pdf`、`slide-*.png`、`deck_manifest.json`、`adaptation_map`（在 manifest 内）、`qc_report.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 先读模板，不要先动内容

```bash
python /skills/weekly-skill/scripts/deck_skill.py inspect --template /input/template.pptx
```

记录：

- 画布尺寸与版心（`slide_size_mm`）。
- 每个 layout 的名称、占位符 `idx`/类型/几何。
- 主题字体（`majorFont`/`minorFont`）与主题色。
- 哪些 layout 用于封面、章节、图文、纯图、结尾。

把 layout 名称抄进 `adapt` 的映射表；名称对不上时用最接近的，不要新建版式。

## 4. 自适应重排

```bash
python /skills/weekly-skill/scripts/deck_skill.py adapt \
  --source /input/source.pptx --template /input/template.pptx --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck-template --out /app/output
```

`adapt` 做四件事：

1. 逐页抽取标题、正文段落、图片、备注。
2. 判定页角色（title/section/figure/content），选目标 layout。
3. 在新模板中新建页，内容写入占位符；图片按版心等比缩放。
4. 输出 `adaptation_map`：源页→目标 layout、角色、图片数、标题摘要。

它不是"把源页截图贴过去"：新页的母版、版式、占位符继承关系都来自目标模板，可在 PowerPoint 的"版式"里查到。

## 5. 字号、间距与批量一致性

- 字号阶梯：标题 28–32 pt、正文 16–20 pt、图注 10–12 pt、页脚 9–10 pt；同一层级全册一致。
- 标题位置由版式决定；不要逐页拖动标题框。
- 正文与图片同页时，先量文字所需高度，再把剩余空间给图片；不靠压缩字号硬塞。
- 图片等比缩放；图注在图下方 1.5 mm；图号与正文引用统一。
- 页脚/页码用版式占位符，不手写文本框。
- 中英混排时，中文用主题中文字体，英文用主题西文字体；缺字体时记录替换。

## 6. 逐页偏差记录

`deck_manifest.json` 每页记录：`layout`、`placeholders`（idx/role/pt/fits）、`figure`（尺寸/比例/来源）、`notes`。另写 `adaptation_map` 记录源页→目标页。

交付时给出：

- 哪些页使用了哪个版式；
- 哪些页发生溢出/降字号；
- 哪些图片被缩放、比例是否保持；
- 哪些字体在导出时被替换。

## 7. 导出与一致性

- `soffice --headless --convert-to pdf` 渲染；`pdftoppm` 出逐页 PNG。
- 检查：PDF 页数 = PPTX 页数；`pdftotext` 能读出标题/正文；`pdffonts` 全部 `emb yes`；图片无裁切。
- PPTX 与 PDF 不一致时，以 PDF 为准排查字体/占位符；不要把 PDF 当唯一交付。

## 8. 质量闸门

`audit.py --profile deck-template` 追加：使用的 layout 是否都在目标模板中、主题字体是否被改、占位符填充数、页数与页脚一致性。

交付前：

- [ ] 每页 layout 名称存在于目标模板
- [ ] 母版/主题未被替换（主题字体与模板一致）
- [ ] 标题/正文/图注字号在全册同一层级一致
- [ ] 图片无拉伸，图注跟随
- [ ] PDF 与 PPTX 页页对应，字体嵌入
- [ ] `adaptation_map` 能解释每一页的去向

## 9. 失败处置

| 现象 | 处置 |
|---|---|
| 模板缺图文版式 | 用"Title and Content"+图片，或"Title Only"+图注；记录替代 |
| 源页内容过多 | 拆成两页；不缩到 11 pt 以下 |
| 占位符缺失 | 用最接近版式，保留母版；不要新建全屏框 |
| 字体缺失 | 用主题字体；导出后记录替换字体 |
| 图片变形 | 按原纵横比重算容器，必要时裁切但保留坐标轴/图例 |
| 导出丢图 | 检查图片是否链接外部文件；嵌入后重试 |

## 10. 边界

不改科学内容与结论；不把源页的临时排版习惯带进新模板；不做艺术设计。模板的版式规则优先于个人审美。

## 11. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/deck_skill.py inspect --template /input/template.pptx
python /skills/weekly-skill/scripts/deck_skill.py adapt --source /input/source.pptx --template /input/template.pptx --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck-template --out /app/output
```

示例仅说明接口，不代表正式案例结果。
