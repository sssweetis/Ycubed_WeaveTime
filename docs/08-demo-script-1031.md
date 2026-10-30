# 10 月 31 日完整演示与验收脚本

> 目标：在不重复消耗模型费用的前提下，跑通一次“文字需求 → 结构化任务 → 一周计划”。

## 1. 本次唯一测试目标

使用一条信息完整的短输入，确认 Agent 能够：

- 生成 2 个任务；
- 生成一周日程；
- 任务包含预计时长和优先级；
- 日程块包含日期、开始时间和结束时间；
- 没有伪造 `validate_schedule`；
- 正确返回 `validation_result.status = "not_run"`；
- 生成计划后请求用户确认。

## 2. 测试前检查

- [ ] 华为云欠费已处理；
- [ ] AgentArts 智能体配置已保存；
- [ ] 运行时状态为“正常”；
- [ ] 访问方式 `Latest` 已指向当前版本；
- [ ] `$env:HW_AK` 和 `$env:HW_SK` 已临时设置；
- [ ] 本次只运行一次，不连续重试；
- [ ] 终端输出将保存到本地私有目录。

## 3. 执行

在脚本目录：

```powershell
cd "C:\Users\34683\Desktop\Ycubed\private\tools"
```

设置 UTF-8 输出：

```powershell
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
```

如果没有 AK/SK，请重新输入：

```powershell
$env:HW_AK = Read-Host "请输入 Access Key ID"
$env:HW_SK = Read-Host "请输入 Secret Access Key"
```

读取完整演示输入：

```powershell
$message = Get-Content "C:\Users\34683\Desktop\Ycubed\examples\demo-request-1031.txt" -Raw
```

执行一次真实调用：

```powershell
python managed_agents_client.py `
  --url "ws://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0/ws" `
  --auth-type iam `
  --ak $env:HW_AK `
  --sk $env:HW_SK `
  --session-id "test-20261031-plan" `
  --message $message *> plan-test-1031.log
```

完成后查看最终结果：

```powershell
Get-Content .\plan-test-1031.log | Select-String -Pattern '^回复:|"assistant_message"|"tasks"|"schedule_draft"|"validation_result"|"need_confirmation"'
```

## 4. 验收标准

### 通过

- 不再追问；
- 返回两个任务；
- 至少包含两个日程块；
- 实验报告排在 11 月 1 日 23:59 前；
- 比赛材料排在 11 月 6 日 18:00 前；
- 不安排 23:30–07:00；
- 每天不超过 6 小时任务；
- `validation_result.status = "not_run"`；
- `need_confirmation = true`。

### 不通过

- 返回 Markdown 而不是 JSON；
- 编造固定课程；
- 声称已调用 `validate_schedule`；
- 返回空任务；
- 任务或日程缺少开始/结束时间；
- 输出包含 AK/SK；
- 需要再次运行才能判断是否成功。

## 5. 截图清单

只截最终结果和必要配置，避免重复调用：

1. 智能体基本信息：模型、提示词摘要、工具与 Skill；
2. 运行时详情：版本 `v2`、状态正常、访问方式 `Latest`；
3. 终端最终 `回复:` 和 JSON 计划；
4. AgentArts 运行轨迹或日志摘要。

保存到：

```text
docs/evidence/agentarts/20261031-a01-agent-config.png
docs/evidence/agentarts/20261031-a02-runtime.png
docs/evidence/agentarts/20261031-a03-full-plan.png
docs/evidence/agentarts/20261031-a04-run-trace.png
```

截图中不得出现 AK/SK、手机号或完整账号信息。

## 6. 如果失败

不要马上重复调用。先检查日志并判断：

- 模型没有输出 JSON → 修提示词；
- Agent 仍在追问 → 检查输入是否完整；
- 工具调用失败 → 确认当前没有强制调用 `validate_schedule`；
- 超时 → 降低输出范围，缩短输入；
- IAM 签名失败 → 检查 AK/SK 和系统时间；
- 费用问题 → 停止调用，检查余额。

修正后每天最多再运行一次。

## 7. 成功后更新

- 将结果摘要写入 `docs/logs/2026-10-31.md`；
- 把真实响应保存为本地 Mock；
- 通知任俊瑶按真实 JSON 调整前端；
- 通知李丹阳按真实字段实现校验器；
- 完成架构图和 30 分钟评审。
