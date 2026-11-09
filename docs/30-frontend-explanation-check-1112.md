# 2026-11-12 解释区「依据 / 来源」展示检查

> 负责人：任俊瑶  
> 范围：解释区（`src/components/ExplanationPanel.tsx`）对 `reason / evidence / confidence` 的展示  
> 原则：只检查与修复展示问题，不新增模块或功能。  
> 结论：**核心展示已具备；本次只补空值兜底和图标语义，其余能力标记为 MVP 外。**

---

## 1. 检查结果

| 检查项 | 契约字段 | 页面位置 | 结果 |
| :--- | :--- | :--- | :--- |
| 排程理由 | `schedule_draft[].reason` | 解释区「为什么排在这里」 | ✅ 直接渲染，未改写 |
| 依据来源 | `schedule_draft[].evidence[]` | 解释区「依据来源」 | ✅ 逐条渲染，未写死 |
| 置信度 | `schedule_draft[].confidence` | 解释区顶部标签 | ✅ `high / medium / low` 映射展示 |
| 校验状态 | `validation_result` + `unscheduled` | 解释区「校验结果」 | ✅ 按 `not_run / pass / fail` 展示 |
| 任务元信息 | `tasks[]` | 解释区「任务信息」 | ✅ 任务、优先级、依赖、截止时间等 |

代码路径：

- 数据适配：`src/api/contractAdapter.ts`
- 展示组件：`src/components/ExplanationPanel.tsx`
- 契约样例：`examples/demo-response-1031.json`
- Schema：`schemas/plan.schema.json`

补充说明：

- 「依据来源」没有硬编码内容，直接遍历 `block.evidence`；
- Mock 新增任务的 `evidence` 由 `src/api/mockPlanApi.ts` 生成，例如 `用户输入：安排周五的实验报告`；
- 真实模式直接使用 `/api/plan` 返回的 `evidence`，前端不改写。

## 2. 本次修复

1. `evidence` 为空数组时，原页面会留下一个空的「依据来源」列表；现改为显示「未提供依据来源。」；
2. `reason` 为空时，原页面会留下空白段落；现改为显示「未提供排程说明。」；
3. 证据条目 key 从单纯使用文本改为 `index + 文本`，避免重复来源导致 React key 冲突；
4. 「依据来源」前的链接图标改为文档图标，避免让用户误以为证据可以点击跳转。

以上均为展示兜底，不涉及新模块或新交互。

## 3. MVP 外

以下能力当前契约没有提供对应字段，或不属于本次范围，**标记为 MVP 外，不新增实现**：

- 点击证据条目跳转到原始来源 / 知识库片段；
- 按来源类型（用户输入、课程规则、校历、比赛规则）分组或筛选；
- 证据条目展示 `source` / `snippet_id` 并可回溯引用；
- 用户在前端编辑或补充 evidence；
- 证据冲突检测与自动排序。

如后续后端在 `evidence` 中补充结构化来源字段，再单独评估展示方式。

## 4. 验证

```text
npm.cmd run build  -> 通过
npm.cmd run lint   -> 0 error / 0 warning
```

页面实测：Mock 计划块的「依据来源」可正常显示 `用户输入：...`，理由、置信度和校验状态均来自契约字段。
