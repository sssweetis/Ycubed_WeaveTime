# WeaveTime v3 文档索引

> 更新日期：2026-11-27
> 用途：集中说明本轮体验修复、接口冻结、验收和演示材料的位置。

## 1. 核心文档

| 文档 | 用途 | 负责人 | 状态 |
|---|---|---|---|
| `docs/43-experience-v3-contract.md` | 删除、消息修改、文档转候选任务和前端接口契约 | 方可圆 | 待三方确认 |
| `docs/44-experience-v3-acceptance.md` | 本轮全部验收项和发布 Gate | 方可圆 | 待执行 |
| `docs/45-document-extraction-test-corpus.md` | 文档转候选任务测试方法和通过标准 | 方可圆/李丹阳 | 测试集已准备 |
| `docs/46-intent-rules-human-review.md` | 高频意图、标准回答和人工审核清单 | 方可圆 | 待审核 |
| `docs/47-demo-script-v3.md` | 覆盖主要功能的演示脚本 | 方可圆 | 待确认 |
| `docs/48-experience-v3-index.md` | 本文档索引 | 方可圆 | 已整理 |
| `docs/49-document-test-handoff.md` | 测试集交付、Git 分支和群通知模板 | 方可圆 | 已整理 |
| `docs/50-demo-shot-list-v3.md` | 25 个逐镜头分镜、讲稿重点和失败备用；任俊瑶录屏时拉取参考 | 方可圆/任俊瑶 | 待参考 |
| `docs/51-natural-language-acceptance-cases.md` | 自然语言、删除、消息、文档和前端验收输入 | 方可圆 | 可执行 |
| `docs/52-acceptance-issue-tracker.md` | 问题记录、严重程度和复测规则 | 方可圆 | 可执行 |
| docs/53-team-self-check-and-evidence.md | 队员上网站自检、截图命名和群消息模板 | 方可圆/李丹阳/任俊瑶 | 可执行 |
| `docs/acceptance-issue-tracker.csv` | 可直接填写的问题跟踪表 | 方可圆 | 可执行 |
| `backend/data/v3_acceptance_cases.json` | 机器可读验收用例 | 方可圆 | 可执行 |
| `backend/data/intent_rules.example.json` | 人工规则库机器可读草案 | 方可圆/李丹阳 | 待转正式实现 |

## 2. 文档测试文件

目录：

```text
docs/fixtures/document-extraction/
```

包含：

```text
case-01-course-notice.pdf
case-02-course-syllabus.docx
case-03-scanned-competition-notice.png
case-03-scanned-competition-notice.pdf
case-04-social-practice-no-duration.pdf
case-05-ambiguous-project-deadline.pdf
expected-results.json
generate_fixtures.py
sources/
```

说明：这些文件是匿名构造，不包含真实个人信息。

## 3. 推荐阅读顺序

1. `docs/43-experience-v3-contract.md`：先确认接口和业务规则。
2. `docs/44-experience-v3-acceptance.md`：确认什么算做完。
3. `docs/45-document-extraction-test-corpus.md`：测试 PDF/DOCX/图片。
4. `docs/46-intent-rules-human-review.md`：审核高频输入规则。
5. `docs/47-demo-script-v3.md` 和 `docs/50-demo-shot-list-v3.md`：验收通过后安排录屏。
6. `docs/51-natural-language-acceptance-cases.md`：逐项执行自然语言验收。
7. `docs/52-acceptance-issue-tracker.md`：记录未通过项并跟踪复测。`n8. `docs/53-team-self-check-and-evidence.md`：队员按步骤自检并截图到群。`n9. `docs/54-release-verification-20261129.md`：本次线上发布结果和证据索引。

## 4. 冻结状态说明

当前契约状态为 `team-review`。三方确认后：

- 将 `docs/43-experience-v3-contract.md` 的状态改为 `frozen`；
- 将 `docs/46-intent-rules-human-review.md` 和 `backend/data/intent_rules.example.json` 的状态改为 `approved`；
- 不再随意增加字段或功能；
- 验收失败项进入负责人修复队列，修复并复测通过后才能发布。