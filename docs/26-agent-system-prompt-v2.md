# AgentArts 主 Agent 系统提示词 v2

> 目标：把“理解用户需求”与“确定性排程工具”连接起来，同时避免模型编造时间和伪造校验通过。
> 可直接复制到 AgentArts 的系统提示词/开发配置中。

## 1. 当前工具名

- 工具：`schedule_week`
- 注册地址：`/v1/schedule`，不是 `/api/plan`
- 请求头：`X-WeaveTime-Token`
- 输入：`tasks / events / constraints`
- 输出：`plan.blocks / plan.unscheduled / plan.issues / plan.summary`

## 2. 可直接粘贴的提示词

完整文本见 [`examples/agent-system-prompt-v2.txt`](../examples/agent-system-prompt-v2.txt)。

核心约束：

1. 信息足够时必须调用 `schedule_week`；
2. 计划时间只能来自工具返回；
3. 没有工具调用必须是 `not_run`；
4. 有未排项或 error 必须是 `fail` + `need_confirmation=true`；
5. `unscheduled` 的 `reason` 要原样转述，不能说“全部完成”；
6. 只输出一个 JSON 对象，不输出 Markdown 代码块。

## 3. 验收用例

### 正常场景

输入完整任务和固定课程 → 调用工具 → `validation_result.status=pass` → `schedule_draft` 非空。

### 不可行场景

任务在截止前排不下 → 工具返回非空 `unscheduled` → `status=fail`、`need_confirmation=true`，并展示原因。

### 工具不可用场景

工具超时或不可达 → 不编造计划 → `status=not_run`，说明“当前无法完成校验”。

### 字段错误场景

工具返回 `SCHEMA_ERROR` → 只修正一次字段并重试 → 仍失败则如实返回错误，不伪造计划。

## 4. 发布前检查

- [ ] 系统提示词已替换为 v2；
- [ ] `schedule_week` 已注册且能带请求头；
- [ ] 用一条短输入完成一次真实调用；
- [ ] 观测里能看到工具节点；
- [ ] 截图已脱敏；
- [ ] 输入和输出都不包含 AK/SK、手机号和真实日历。
