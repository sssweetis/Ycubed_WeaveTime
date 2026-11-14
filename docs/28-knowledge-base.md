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
| `knowledge/校历.md` | 报到/上课、考试周、实践周、节假日 | **已核验**：陕西师范大学官网 2026–2027 第一学期校历（图片摘录） |
| `knowledge/课程规则.md` | 作业/实验报告、成绩构成、考试与缓考 | **已核验**：陕西师范大学《本科生学籍管理实施细则》官方摘录 |
| `knowledge/比赛规则.md` | 赛题2 官方说明、任务要求、分享要求、云资源 | **已核验**：官方赛题截图转录（队长提供） |

> 校历来源：<https://www.snnu.edu.cn/info/1085/102944.htm>，原图存于
> `docs/evidence/knowledge/20261114-snnu-calendar-2026-2027-1.png`。
> 课程规则来源：<https://jwc.snnu.edu.cn/info/1065/3209.htm>，PDF 存于
> `docs/evidence/knowledge/20261114-snnu-undergraduate-status-rules.pdf`。
> 比赛规则来源：第十一届华为 ICT 大赛创新赛赛题2官方说明（队长提供的官方截图），
> 已按截图转录；截图中未出现的报名截止、材料清单等内容没有写入语料。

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
- **语料核验状态**：官方语料返回 `verified=true`，未核验语料返回 `false`，审计脚本在存在未核验语料时退出码 1。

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
- 当前状态：**三份语料全部已核验**，`knowledge_audit.py` 退出码 0；
- 具体课程的作业比例/实验报告格式不在校级规则内，回答时必须提示以教学大纲为准。

---

## 6. 后续（不阻塞 MVP）

| 事项 | 说明 |
|---|---|
| 替换真实校历 | 由队长/任俊瑶提供官方 PDF，转 Markdown 后覆盖同名文件 |
| 增加课程大纲 | 1–3 门课，按同样格式放入 `knowledge/` |
| 引用进计划块 | 11/12 把 `source/snippet_id` 写入 `schedule_draft[].evidence` |
| 评测 | 用 20 条问题测命中率与拒答率，写入 11/15 报告 |
