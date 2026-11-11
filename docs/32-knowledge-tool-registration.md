# 知识库工具注册包（AgentArts）

> 负责人：李丹阳　日期：2026-11-11
> 对应任务：接入知识库 / RAG 工具（接口本地已通，等公网地址后注册）
> 前置：`docs/15-agentarts-tool-registration.md` 的通用步骤；本文只写知识库工具

---

## 1. 先决条件

| 项 | 状态 |
|---|---|
| 接口 | ✅ `POST /v1/knowledge/search`（本地已测） |
| 令牌 | ✅ 与 `/v1/schedule` 共用 `WEAVETIME_TOOL_TOKEN` |
| 语料 | 🟡 3 份示例材料；需替换为官方校历/课程大纲（见 `docs/33`） |
| 公网地址 | ❌ 等 ECS |

---

## 2. 工具定义（可直接粘贴）

**名称**：`knowledge_search`

**描述**：

```
在织时知识库中检索校历、课程规则、比赛规则等资料，返回可引用的原文片段。

输入：{"query": "自然语言问题", "top_k": 3}
输出：{"found": true/false, "results": [{"source", "snippet_id", "heading", "text", "score"}]}

硬性要求：
1. 只能引用 results 里的原文，不得自行补充或改写；
2. found=false 时必须回答“知识库中没有找到依据”，不得用常识编造；
3. 引用时保留 source 与 snippet_id，便于前端展示来源。
```

**参数**：

```json
{
  "type": "object",
  "required": ["query"],
  "properties": {
    "query": { "type": "string", "description": "要检索的问题，建议包含关键词" },
    "top_k": { "type": "integer", "minimum": 1, "maximum": 5, "default": 3 }
  }
}
```

**调用设置**：超时 15 秒；失败不重试（检索是只读操作，失败直接如实告知）。

---

## 3. 调用示例

```json
POST /v1/knowledge/search
X-WeaveTime-Token: <token>

{ "query": "期中考试周是哪一周", "top_k": 2 }
```

```json
{
  "found": true,
  "query": "期中考试周是哪一周",
  "results": [
    {
      "source": "校历.md",
      "snippet_id": "校历#01",
      "heading": "2026–2027 学年秋季学期",
      "text": "期中考试周：2026-10-26 至 2026-10-30",
      "score": 0.71
    }
  ]
}
```

无依据：

```json
{ "found": false, "query": "量子纠缠", "reason": "知识库中没有找到足够相关的依据", "results": [] }
```

---

## 4. 注册步骤

1. 智能体管理 → `weavetime-planner-v0` → 工具/Skill → 新增 HTTP 工具；
2. 名称 `knowledge_search`，描述复制第 2 节；
3. URL：`http://<公网IP>:8000/v1/knowledge/search`；
4. 鉴权：`X-WeaveTime-Token` 或 `Authorization: Bearer`（与排程工具一致）；
5. 参数粘贴第 2 节 JSON；
6. **发布新版本**；
7. 用“期中考试周是什么时候”试跑一次，确认返回带 `source/snippet_id`；
8. 在「观测」里截图，归档为 `A-12`。

---

## 5. 接到 Agent 的提示词片段

```
当用户问到校历、课程要求、比赛规则时，先调用 knowledge_search。
- 有结果：引用原文，并注明来源（source + snippet_id）。
- 无结果：明确说“知识库里没有这条依据”，可以给建议，但不得伪装成规则。
- 涉及日期/截止时间时，必须引用原文，不得改写。
```

---

## 6. 验收标准

- [ ] 工具在 AgentArts 中注册成功并已发布；
- [ ] “期中考试周”能返回 `校历.md` 的片段；
- [ ] 无关问题返回 `found=false`，模型如实说“没有依据”；
- [ ] 观测中有一次工具调用记录；
- [ ] 截图归档（A-12）。

---

## 7. 风险

| 风险 | 处理 |
|---|---|
| 语料仍是示例，演示时被误认为真实校历 | 演示前替换；页面标注“示例数据” |
| 同义词召回差（如“DDL” vs “截止时间”） | MVP 接受；正式版可换向量检索，接口不变 |
| 语料含个人信息 | 入库前脱敏；`knowledge/` 只放公开资料 |
