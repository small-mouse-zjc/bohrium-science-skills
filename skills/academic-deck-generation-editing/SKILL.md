---
name: academic-deck-generation-editing
description: Generate and iteratively edit academic slide decks with page-scoped operations (compress, expand, change audience or language, replace a figure, rewrite notes), preserving the template and producing a verifiable page-level diff and version history. Use when a case asks for 学术PPT生成与编辑, multi-round slide revision, or a deck that must be edited without breaking the master. Do not use for paper-to-deck conversion only or template re-skinning only.
---

# 学术 PPT 生成与编辑

真实汇报都是改出来的。这里把"改"做成**页级、可回退、可对比**的操作：每次只动指定页的指定对象，母版与其余页保持不变，并留下 diff 与版本记录。

## 1. 适用与不适用

适用：从提纲/论文生成初稿；按指令压缩、扩写、换受众、换语言；插入/替换图表；改讲稿；多轮迭代与版本对比。

不适用：只把旧稿换一套模板（用 `academic-deck-template-adaptation`）；只做叙事规划不出稿（用 `academic-talk-organization`）。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、论文/材料、模板、可选的起始稿。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`deck.pptx`、`deck.pdf`、`slide-*.png`、`deck_plan.json`、`evidence_map.json`、`version_diff.json`、`qc_report.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 生成：先页级主张，再模板

- 每页写 `role`（title/question/method/result/limitation/conclusion）与一句**结论式标题**。
- 正文 ≤ 4 条，每条 ≤ 18 字；细节进备注。
- 数字、单位、术语从来源复制，不改写、不四舍五入。
- 先 `deck_plan.json`，再 `build`；不要直接改 PPTX 的 XML。

## 4. 编辑：页级操作

`ops.json` 支持的操作：

```json
[
  {"op": "replace_text", "slide": 4, "find": "62%", "replace": "63%"},
  {"op": "set_title", "slide": 4, "text": "Ni/Al2O3 reaches 63% CO selectivity"},
  {"op": "replace_bullets", "slide": 4, "bullets": ["Mean ± s.d., n = 3"], "pt": 16},
  {"op": "set_notes", "slide": 4, "text": "过渡：…… 强调：…… 防守：……"},
  {"op": "delete_slide", "slide": 9}
]
```

```bash
python /skills/weekly-skill/scripts/deck_skill.py edit --deck /app/output/deck.pptx \
  --ops /app/work/ops.json --out /app/output/v2
```

编辑规则：

1. 只改 `slide` 指定页；不重建整册，不替换母版。
2. 文字替换必须带上下文（`find` 至少 4 个字符），避免误改其他页。
3. 改数字后回来源核对，并在 `ops` 旁记录 `reason` 与 `source`。
4. 删除页前确认没有后续页引用该页图表编号。
5. 每轮保存为 `v1/`、`v2/`，用 `diff` 对比。

## 5. 版本与 diff

```bash
cp -r /app/output /app/output/v1
python /skills/weekly-skill/scripts/deck_skill.py diff --a /app/output/v1/deck.pptx --b /app/output/v2/deck.pptx
```

`version_diff.json` 记录每页 `same/changed/added/removed` 与字段级变化。交付时说明：

- 本轮改了哪几页、为什么改；
- 哪些页**没有**改（证明没有顺手改坏）；
- 回退方式（保留上一版路径）。

## 6. 内容改写规则

| 指令 | 做法 | 禁止 |
|---|---|---|
| 压缩 | 合并同义 bullet，删修饰语，保留数字与单位 | 删掉限定条件 |
| 扩写 | 加一条证据或一个对比，不重复原句 | 编造新数据 |
| 换受众 | 调整背景比例与术语解释深度 | 改变结论强度 |
| 换语言 | 术语按领域惯例翻译，首次给英文 | 逐字直译导致术语漂移 |
| 换重点 | 重排页序，保留证据链 | 删掉限制页来"显得更好" |

## 7. 模板与版面

- 始终用模板的 layout 与 placeholder；缺槽位时用最接近的版式，不新建全屏文本框覆盖母版。
- 文本按版心测量后定字号，低于 11 pt 视为溢出，必须拆页或删字。
- 图片等比缩放，图注跟图走；替换图后更新图号与引用。
- 页脚、页码、标题位置由版式继承，不逐页手调。

## 8. 质量闸门

`deck_skill.py` 检查：占位符、字号适配、主题字体、PDF 页数/文本/字体嵌入、图片比例。

`audit.py --profile deck` 追加：故事角色、页级证据、备注质量、图表来源。

交付前：

- [ ] 每页标题是结论句
- [ ] `version_diff.json` 只包含本轮 intended 的页
- [ ] 母版/版式名称与模板一致
- [ ] 备注不重复页面文字，且给出防守点
- [ ] 导出 PDF 与 PPTX 页页对应
- [ ] 修改过的数字有来源与原因记录

## 9. 失败处置

| 现象 | 处置 |
|---|---|
| 替换误伤其他页 | 用更长 `find` 上下文；回退到上一版重做 |
| 改字后溢出 | 先删字/拆页，不缩到 11 pt 以下 |
| 图表替换后比例不对 | 保持原图纵横比，重新计算容器 |
| 模板无合适版式 | 用最接近版式 + 备注；在 `uncertainties` 说明 |
| 多轮后不知哪版 | 每轮独立目录 + `diff`；交付目录只放最终版 |

## 10. 边界

不改作者结论、不补实验、不把示意图当数据。编辑只改变表达与组织，不改变科学内容；需要改变科学内容时，回到来源并说明。

## 11. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/deck_skill.py build --plan /app/work/deck_plan.json --out /app/output
python /skills/weekly-skill/scripts/deck_skill.py edit --deck /app/output/deck.pptx --ops /app/work/ops.json --out /app/output/v2
python /skills/weekly-skill/scripts/deck_skill.py diff --a /app/output/deck.pptx --b /app/output/v2/deck_edited.pptx
```

示例仅说明接口，不代表正式案例结果。
