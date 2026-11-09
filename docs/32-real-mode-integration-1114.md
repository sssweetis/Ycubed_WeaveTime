# 2026-11-14 真实模式联调记录

> 负责人：任俊瑶  
> 环境：Windows + Vite 5173 + 本地后端 8000  
> 后端模式：`local`（未接 AgentArts proxy）  
> 结论：**前端已正确指向 `/api/plan`，契约兼容与错误兜底均验证通过；本地后端暂不支持自然语言直接排程。**

---

## 1. 启动方式

```text
前端：http://127.0.0.1:5173/
后端：http://127.0.0.1:8000/healthz
代理：/api -> http://127.0.0.1:8000
```

真实模式下，前端请求 `/api/plan`，由 Vite 开发代理转发到本地后端，不直接访问 AgentArts。

## 2. 本次代码调整

| 文件 | 调整 |
| :--- | :--- |
| `vite.config.ts` | 增加 `/api` 开发代理，指向 `127.0.0.1:8000` |
| `src/api/realPlanApi.ts` | 加深契约校验；后端错误解析为可读文案 |
| `src/App.tsx` | 真实模式 Trace 改为请求生命周期驱动；校验失败停在“校验” |
| `src/components/AgentTrace.tsx` | 请求失败显示「请求失败」，校验失败显示「校验失败」 |
| `src/App.css` | 补充 Trace 失败状态样式 |

无新增业务模块。

## 3. 测试结果

| 场景 | 操作 | 结果 |
| :--- | :--- | :--- |
| 真实模式请求路径 | 左下角切「真实」后发送 | ✅ 请求发往 `/api/plan`，经 Vite 代理到达后端 |
| 后端 local 契约限制 | 自然语言输入“安排周五的实验报告” | ⚠️ 后端返回 400：`缺少 horizonStart`；前端显示错误横幅、错误气泡和重试，不白屏 |
| 返回格式错误 | 构造缺少 `validation_result` 的 200 响应 | ✅ 显示「真实模式返回的数据不符合 PlanResponse 契约」，页面保持可用 |
| 合法契约数据 | 用后端真实契约响应验证 | ✅ 任务、计划块、计划卡片、`validation_result`、`reason / evidence` 均正常渲染 |
| 真实模式成功 Trace | 合法契约返回后 | ✅ 轨迹依次完成，停在「等待确认」 |
| 真实模式失败 Trace | 请求失败 | ✅ 停在「校验」并显示「请求失败」 |
| Mock 未排项 Trace | 输入“学习20小时” | ✅ 停在「校验」并显示「校验失败」 |

## 4. 测试截图

![真实模式错误兜底](./evidence/demo/20261114-real-mode-error.png)

路径：`docs/evidence/demo/20261114-real-mode-error.png`

截图说明：

- 模式开关处于「真实」；
- 顶部错误横幅显示契约错误；
- 对话内出现红色错误气泡与重试按钮；
- Agent Trace 停在「校验」并显示「请求失败」；
- 页面没有白屏，已有计划卡片仍在。

## 5. 当前限制

本地后端 `local` 模式需要结构化输入：

```json
{
  "week_start": "2026-11-16",
  "tasks": [{ "task_id": "T1", "title": "实验报告", "estimated_minutes": 120 }],
  "calendar_events": [],
  "constraints": { "horizonStart": "2026-11-16" }
}
```

前端真实模式发送的是自然语言 `{ "message": "..." }`，因此：

- 本地 `local` 模式会返回 400；
- 完整的自然语言排程需要后端切到 `proxy` 并接上 AgentArts 桥；
- 当前 Mock 模式仍用于完整演示，真实模式用于验证错误兜底与契约兼容。

## 6. 验证

```text
npm.cmd run build  -> 通过
npm.cmd run lint   -> 0 error / 0 warning
```
