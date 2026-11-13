# 最小知识库（RAG）说明

> 负责人：李丹阳　日期：2026-11-09
> 对应任务：最小知识库准备（校历、课程规则、比赛规则 3 份材料，能引用即可）
> 代码：`backend/weavetime/knowledge.py`、语料 `backend/knowledge/*.md`、接口 `POST /v1/knowledge/search`

---

## 1. 交付范围

| 项 | 内容 |
|---|---|
| 语料 | 校历、课程规则、比赛规则 3 份 Markdown |
| 切块 | 按二级标题/段落切分，每块有稳定编号 |
| 检索 | 关键词 + IDF 加权，支持中文二元组 |
| 引用 | 每条结果带 `source`（文件名）、`snippet_id`（片段号）、`heading`、`text`、`score` |
| 拒答 | 低于阈值返回 `found=false`，不编造依据 |
| 接口 | `POST /v1/knowledge/search`（需要 `X-WeaveTime-Token`） |

---

## 2. 语料

| 文件 | 内容 | 状态 |
|---|---|---|
| `knowledge/校历.md` | 学期起止、期中/期末、调课规则 | **示例数据**，需替换为学校官方校历 |
| `knowledge/课程规则.md` | 作业提交、实验报告格式、补交与缓考 | **示例规则**，需替换为本校规定 |
| `knowledge/比赛规则.md` | 赛题要求、提交截止、材料清单、合规要求 | 来自赛题说明的整理，正式材料以官网为准 |

> 三份文件开头都标了来源与"示例/待替换"字样，避免演示时被误认为官方文件。替换语料不需要改代码。

---

## 3. 检索与引用

```bash
POST /v1/knowledge/search
X-WeaveTime-Token: <token>

{ "query": "比赛提交材料截止时间", "top_k": 3 }
```

```json
{
  "found": true,
  "query": "比赛提交材料截止时间",
  "results": [
    {
      "source": "比赛规则.md",
      "snippet_id": "比赛规则#02",
      "heading": "提交与截止",
      "text": "报名与材料提交以大赛官网后台为准；11 月 30 日为官方报名截止日……",
      "score": 0.62
    }
  ]
}
```

无依据时：

```json
{ "found": false, "query": "量子纠缠与超导材料", "reason": "知识库中没有找到足够相关的依据", "results": [] }
```

**前端展示**：直接渲染 `text`，在下方标注 `source · snippet_id`，点击可展开；`found=false` 时显示"无知识库依据"，**不允许**用模型常识补一段。

---

## 4. 实现要点（答辩可讲）

1. **不引入向量库**：零依赖，评委电脑也能跑；
2. **切块可追溯**：`snippet_id` 固定为 `文件名#序号`，替换语料后编号仍稳定；
3. **IDF 加权**：常见词权重低，减少"材料/时间"这类词造成的误召回；
4. **双阈值**：分数 < 0.15 或长查询命中词 < 2 个 → 判为无依据；
5. **拒答可测**：`tests/test_knowledge.py` 覆盖 3 类命中 + 无依据 + 空查询 + 令牌。

已知限制：同义词（"DDL" vs "截止时间"）覆盖不足；正式版可换向量检索，接口不变。

---

## 5. 测试

```
python -m unittest tests.test_knowledge -v
```

覆盖：

- 三份材料各自命中；
- 引用字段完整、分数区间合法；
- 无关问题返回 `found=false`；
- 空查询、`top_k` 生效；
- 接口 401（无令牌）、200（有令牌）、400（缺 query）；
- **语料核验状态**：示例数据返回 `verified=false`，审计脚本退出码 1。

---

## 5.1 来源与核验（11/13 新增）

每个语料文件必须在头部声明：

```markdown
> 来源：<学校教务处 / 学院官网 URL>
> 更新时间：YYYY-MM-DD
> 状态：官方
> 核验人：<姓名>
```

- 检索结果新增 `verified` / `source_note` / `updated_at`；
- `GET /healthz` 的 `knowledge.sources[]` 会列出每个文件的核验状态；
- `python tools/knowledge_audit.py` 在存在示例/未核验语料时退出码为 1；
- 当前三份仍是示例/内部整理，**不能当正式材料**，替换清单见 `docs/36` 第 6 节。

---

## 6. 后续（不阻塞 MVP）

| 事项 | 说明 |
|---|---|
| 替换真实校历 | 由队长/任俊瑶提供官方 PDF，转 Markdown 后覆盖同名文件 |
| 增加课程大纲 | 1–3 门课，按同样格式放入 `knowledge/` |
| 引用进计划块 | 11/12 把 `source/snippet_id` 写入 `schedule_draft[].evidence` |
| 评测 | 用 20 条问题测命中率与拒答率，写入 11/15 报告 |
