# 2026-10-31 异步评审群通知（修订稿）

@李丹阳 @任俊瑶

丹阳指出的三套字段写法问题、俊瑶指出的 `unscheduled` 缺失问题均已采纳，评审文档已修订。今天不开语音会，请大家把以下修订点分别问一下自己的 AI，确认后在群里回复“同意”；有异议请回复具体条目。

修订后的核心结论：

1. 对外只冻结一套契约：`docs/05-data-contract.md` + `schemas/plan.schema.json`，使用 snake_case；前端 Mock 使用 `examples/demo-response-1031.json`。`backend/schemas/*` 只约束工具内部，使用 camelCase，由适配层转换，不要求前端直接认。
2. 前端只认顶层字段：`assistant_message / clarifying_questions / tasks / schedule_draft / unscheduled / validation_result / need_confirmation`。`unscheduled` 为兼容性新增，适配层始终显式返回，空时给 `[]`；前端不能只靠任务与排程差值反推。计划块 key 使用 `${task_id}#${date}#${start_time}`，不使用 `chunkIndex`。
3. 校验状态统一为 `not_run / pass / fail`，不是 `passed / failed`。没有 error 且 `unscheduled=[]` 才是 `pass`；有未排任务也算 `fail`；未调用工具为 `not_run`；`unscheduled` 非空时 `need_confirmation=true`。
4. 主链路是“前端 → 后端适配层 → AgentArts → 工具”。`POST /v1/schedule` 和 `POST /v1/validate` 是工具接口，不是前端直接入口；指纹稳定性只承诺工具层。
5. 前端、浏览器和截图都不碰 AK/SK；AK/SK 只保存在后端环境变量或本机 `private/`，不提交、不共享主账号密码。
6. 11 月 15 日前接口只增不改；破坏性变更提前一天在群里说明，并同步更新对外 Schema、适配层、golden 和前端类型。
7. 开发期以本地排程、校验、71 个单测和 golden 快照为主，不为普通调试或截图反复调用真实模型；真实调用只在关键联调和最终演示时发生。
8. 下周按修订排期执行：11/1 接通适配层和工具，11/2 日历与任务接口，11/3 重验，11/4 知识库，11/5 完整联调，11/6 扩到 15 条场景，11/7 复盘；11/8 重规划与多 Agent 并行，多 Agent 不能被挤掉。

评审文件已更新为 `docs/reviews/2026-10-31-review.md`。请对最终修订稿确认后在群里回复：

**同意**

如不同意，请回复：

**不同意：第 X 条｜原因：……｜建议：……**

收到两人对最终修订稿的“同意”后，我会直接提交评审文档。
