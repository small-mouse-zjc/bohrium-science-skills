---
name: academic-talk-organization
description: Plan and deliver a talk for a specified audience, goal and duration: choose what earns a slide, order the narrative, set one claim per page with matched evidence strength, allocate speaking time, and prepare Q&A backup slides with consistent answers. Use when a case asks for 学术汇报内容组织, talk structure, audience adaptation, or a defence-ready deck. Do not use when the task is purely visual template adaptation or figure drawing.
---

# 学术汇报内容组织

同一份研究，组会讲进度、答辩讲创新、评审讲证据强度。内容组织的核心是**取舍**：给定听众、目标、时长，决定哪些内容上页、按什么顺序、每页只留一句什么话，以及被追问时拿什么出来。

## 1. 适用与不适用

适用：组会/开题/中期/答辩/项目评审/基金答辩的汇报组织；听众适配；时长与页数匹配；问答准备；备份页。

不适用：只换模板；只做科研绘图；论文全文翻译。

## 2. 运行契约

- 输入：`/input/task.md`、`/input/case.json`、论文/材料、可选的听众与时长约束、模板。
- 工作区 `/app/work`，交付 `/app/output`。
- 输出：`deck.pptx`、`deck.pdf`、`slide-*.png`、`talk_plan.json`（即 `deck_plan.json`）、`evidence_map.json`、`qa_map.json`、`qc_report.json`、`result.json`。
- 预算 64 次请求 / 900 秒。

## 3. 先写汇报简报（Brief）

```json
{
  "goal": "让评审认可方法的新颖性与边界",
  "audience": "同一领域但不熟悉本体系的评审",
  "duration_min": 12,
  "decisions": ["记住一个核心主张", "相信证据链", "知道局限"],
  "prior_knowledge": ["催化", "表征"],
  "likely_challenges": ["稳定性", "对照是否充分", "外推范围"]
}
```

没有 brief 不排页。听众的先验知识决定背景铺垫比例；目标决定结论强度；时长决定页数与每页秒数。

## 4. 叙事骨架

默认"问题—缺口—做法—证据—结论"，但按场合调整：

| 场合 | 重心 | 页序调整 |
|---|---|---|
| 组会 | 方法与进度 | 方法/时间线前置，结果按周次 |
| 答辩 | 创新与边界 | 缺口→方法创新→证据→局限→结论 |
| 评审 | 结论与证据强度 | 结论前置，证据逐条压缩，限制单列 |
| 合作 | 接口与风险 | 目标→接口→数据→风险→下一步 |

每页只承担一个叙事角色；角色重复就合并。页与页之间写一句过渡（进备注），否则就是目录搬运。

## 5. 页级主张与证据强度

每页写：

```json
{"role": "result", "claim": "Ni/Al2O3 reaches 63% CO selectivity at 450 °C",
 "strength": "moderate", "evidence": [{"type": "figure", "source": "Fig. 2b", "n": 3}],
 "seconds": 90, "notes": "过渡…… 强调…… 防守……"}
```

`strength` 取值：

- `strong`：多组独立证据/对照完整/统计支持 → 可以直接下结论。
- `moderate`：单一实验/单中心/趋势一致但机制未定 → "under these conditions"。
- `limited`：相关性/个案/外推 → "associated with"，不能写因果。

页面措辞必须与 `strength` 一致；`limited` 却写"证明"是最常见的失分点。

## 6. 时长分配

- 总时长 = 页数 × 平均秒数 + 缓冲（10–15%）。
- 标题页 15–30 s；问题/缺口 60–90 s；方法 90–120 s；每个结果 60–120 s；结论 60 s。
- `seconds` 写进每页；`audit` 会检查总和与 `duration_min` 的偏差 ≤ 25%。
- 超时优先删"背景细节/方法细节"，不删结论、限制与对照。

## 7. 问答准备

- 至少 2 页 `backup`：一页方法细节/对照，一页局限与外推。
- `qa_map.json` 每条形如：

```json
{"question": "稳定性是否支持工业应用？",
 "short_answer": "24 h 内选择性下降 < 5%，但未做加压长周期，不能外推。",
 "backup_slide": 11, "evidence": ["Fig. S3"], "strength": "limited"}
```

- 回答口径与正文一致；不承诺未做的实验。
- 预判问题按"机制/数据/对照/局限"四类各准备 1–2 条。

## 8. 工作流

```bash
cd /app/work
python /skills/weekly-skill/scripts/ingest.py brief --input /input --work /app/work
# 写 brief + talk_plan.json（slides 带 role/claim/strength/seconds/notes）
python /skills/weekly-skill/scripts/deck_skill.py build --plan /app/work/deck_plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck-talk --out /app/output
```

## 9. 质量闸门

`audit.py --profile deck-talk` 追加：goal/audience/duration 是否齐全、故事角色是否齐全、时长总和、Q&A/备份页数量、每页证据、备注是否重复页面。

人工复核：

- [ ] 每页能用一句话说出"这页让听众记住什么"
- [ ] 结论强度与证据类型匹配
- [ ] 页序有过渡，不是论文目录
- [ ] 时长按 `seconds` 能讲完
- [ ] 每个预判问题都有短答 + 备份页 + 来源
- [ ] 备份页不放进主线页数

## 10. 失败处置

| 现象 | 处置 |
|---|---|
| 页数不够讲 | 合并背景与方法；结果不合并 |
| 页数太多 | 按 `seconds` 砍细节页；保留对照与限制 |
| 听众背景未知 | 默认"同领域不同方向"，术语首次解释 |
| 结论过强 | 降 `strength`，改写措辞，补限制页 |
| 问题答不上 | 明确说"未做/未测"，给下一步，不编数据 |

## 11. 边界

不做论文精读结论的再创造、不改作者数据、不替作者承诺未做的实验。内容组织只改变"讲什么、按什么顺序、说到什么程度"。

## 12. 最小调用示例（示例，不是正式答案）

```bash
python /skills/weekly-skill/scripts/deck_skill.py build --plan /app/work/deck_plan.json --out /app/output
python /skills/weekly-skill/scripts/audit.py --profile deck-talk --out /app/output
```

示例仅说明接口，不代表正式案例结果。
