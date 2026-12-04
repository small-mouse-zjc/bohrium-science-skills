# Final submissions

Each challenge has one final attempt below. All bundles are ARM v1.1, `bundleStatus = ready`, and were uploaded before `POST /api/attempts/{id}/submit`.

| Challenge | Attempt | Bundle | State |
|---|---:|---|---|
| `challenge-98e5a474` 科研示意图生成与编辑 | 142281 | ready | submitted / queued |
| `challenge-1bd90d8a` 科研数据图表生成与编辑 | 142292 | ready | submitted / queued |
| `challenge-83d4f050` 生物机制图与通路图 | 142293 | ready | submitted / queued |
| `challenge-9034312d` 实验装置与技术路线图 | 142294 | ready | submitted / queued |
| `graphical-abstract-7030fff2` Graphical Abstract | 142295 | ready | submitted / queued |
| `ppt-c7b80f0d` 论文转学术 PPT | 142296 | ready | submitted / queued |
| `ppt-6ad93034` 学术 PPT 生成与编辑 | 142297 | ready | submitted / queued |
| `ppt-710fbc72` 学术 PPT 模板与格式适配 | 142298 | ready | submitted / queued |
| `challenge-20870c35` 学术汇报内容组织 | 142299 | ready | submitted / queued |

The earlier attempts (141900, 141903, 141905–141912) were packaged without an execution block and trace, so the platform held them at `incomplete` and never scored them. They are superseded by the table above.

## Why the score is not immediate

`GET /api/challenges/{id}` returns:

```json
{"strategy": "human_review_only",
 "formula_summary": "No automated scoring; reviewers grade attempts manually."}
```

and `figureData.figures` is empty, so there is no target figure for the automatic comparison path either. The platform has no grader that can be triggered by the submitter; a submitted attempt waits in `queued` until an organiser reviews it. The bundles are complete and reviewable now; no further submission is possible or useful.

Check with:

```bash
PLAYGROUND_TOKEN=... playground status --attempt-id 142281
```
