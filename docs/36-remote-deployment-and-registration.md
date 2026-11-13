# ECS 远程核查与工具注册状态（11/13）

> 负责人：李丹阳　日期：2026-11-13
> 对象：`http://1.95.90.149:8000`
> 结论：**服务在线，但线上是旧版本、且工具令牌未生效。现在注册工具会把旧行为和未鉴权接口暴露给 AgentArts，必须先重新部署再注册。**

---

## 1. 实测结果

| 检查 | 结果 | 说明 |
|---|---|---|
| `GET /healthz` | ✅ 200 | 返回 `status=ok`、`mode=local` |
| `POST /v1/schedule`（正确令牌） | ✅ 200，1 个块 | 排程可用 |
| `POST /v1/validate`（正确令牌） | ✅ 200，返回校验结果 | 校验可用 |
| `GET /api/capabilities` | ❌ 404 | 线上没有 11/13 的接口 |
| `GET /api/chat` | ❌ 404 | 同上 |
| `POST /v1/knowledge/search` | ❌ 404 | 知识库未上线 |
| `healthz.week / knowledge / toolTokenEnabled` | ❌ 缺失 | 线上是 11/13 之前的构建 |
| **错误令牌调用** | ⚠️ **200** | **令牌没有生效**，任何人都能调 `/v1/*` |

### 为什么不能现在注册

1. **版本不对**：注册后 AgentArts 调的是旧排程器（无 90 分钟上限、无新接口），与仓库代码不一致，验收证据会自相矛盾；
2. **鉴权没开**：`WEAVETIME_TOOL_TOKEN` 未配置，`/v1/*` 对公网裸奔；一旦注册，等于把无鉴权接口暴露给平台；
3. **知识库不可用**：`/v1/knowledge/search` 404，第二个工具注册了也调不通。

---

## 2. 上线前必须做的两步（需要 ECS SSH）

### 2.1 拉最新代码

```bash
cd /opt/weavetime            # 或实际部署目录
sudo -u weavetime git pull --ff-only
sudo -u weavetime git rev-parse --short HEAD    # 记录这次部署的 commit
```

### 2.2 配置令牌并重启

```bash
sudo nano /etc/weavetime/weavetime.env
# 加入（建议重新生成，不要沿用聊天里发过的令牌）
# WEAVETIME_TOOL_TOKEN=<新令牌>
# WEAVETIME_HOST=0.0.0.0
sudo chown root:weavetime /etc/weavetime/weavetime.env
sudo chmod 640 /etc/weavetime/weavetime.env
sudo systemctl restart weavetime
sudo systemctl status weavetime --no-pager
```

生成新令牌：

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

> **安全提醒**：令牌已经在聊天里出现过，视为已泄露；请生成新的，旧的作废。

### 2.3 本机验证（在 ECS 上）

```bash
curl -s http://127.0.0.1:8000/healthz | python3 -m json.tool
# 期望包含 week / knowledge / toolTokenEnabled=true

curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/v1/schedule \
  -H "Content-Type: application/json" -d '{"tasks":[]}'
# 期望 401（未带令牌）
```

---

## 3. 重新部署后的公网自检（本地电脑）

```powershell
$env:WEAVETIME_TOOL_TOKEN="<新令牌>"
python backend/tools/check_remote.py --base http://1.95.90.149:8000
```

三项 PASS 才继续注册。

---

## 4. 两个工具的注册参数

### 4.1 `schedule_week`

| 项 | 值 |
|---|---|
| URL | `http://1.95.90.149:8000/v1/schedule` |
| 方法 | POST |
| 鉴权 | `X-WeaveTime-Token: <令牌>`（或 `Authorization: Bearer <令牌>`） |
| 参数 | `backend/schemas/request.schema.json` |
| 超时 | 20 秒 |

描述：

```
把结构化任务与固定安排排成一周计划，并校验冲突、依赖、截止与负荷。
输入 {tasks, events, constraints}；输出 {blocks, unscheduled, issues, summary}。
要求：
1. 相同输入结果相同，不要重试求不同结果；
2. 返回 SCHEMA_ERROR 时按 details[].path 修正，只重试一次；
3. unscheduled 非空必须原样转述 reason，不得自行改时间；
4. issues 里的 error 不得说成“已通过”。
```

### 4.2 `validate_plan`

| 项 | 值 |
|---|---|
| URL | `http://1.95.90.149:8000/v1/validate` |
| 方法 | POST |
| 鉴权 | 同上 |
| 参数 | 请求体 = `tasks + events + constraints + blocks`（`blocks` 必填） |
| 超时 | 15 秒 |

描述：

```
校验一份已存在的计划：检查时间重叠、依赖顺序、截止与每日负荷。
输入 {tasks, events, constraints, blocks}；
输出 {issues, summary:{errorCount, warningCount, hardConstraintSatisfied}}。
要求：只报告事实，不修改计划；有 error 时必须阻止“确认写入”。
```

> 仍然不要注册 `/api/plan`（那是前端入口，会形成 AgentArts 自调用回路）。

---

## 5. 注册后只做一次短调用（控制成本）

用下面这条输入（<200 字），只调一次：

```
本周五前交实验报告，预计 4 小时；周三 19:00-21:00 社团；每天最多学习 6 小时。请排本周计划。
```

保存四样东西：

1. AgentArts 工具配置页截图（两个工具）；
2. 一次 `schedule_week` 成功返回的 JSON（脱敏）；
3. 「观测」里的工具节点 / Trace 截图；
4. 本次调用 latency 与 token 用量。

归档到 `docs/evidence/agentarts/`，并在 `docs/35` 第 6 节填部署记录。

---

## 6. 官方语料收口（当前未完成，需材料）

已加“来源/更新时间/状态”强制字段，并新增审计脚本：

```bash
cd backend
python tools/knowledge_audit.py
```

当前审计结果：**3 个文件全部未核验**（示例数据 / 内部整理），脚本退出码 1，冻结前必须清零。

| 文件 | 状态 | 需要什么 |
|---|---|---|
| `校历.md` | 示例（未核验） | 学校官方校历：文件或官网链接 + 适用学年 |
| `课程规则.md` | 示例（未核验） | 1–3 门课的官方大纲/作业规则（PDF/截图） |
| `比赛规则.md` | 内部整理（未核验） | 官方赛题 PDF 或官网链接（用于核对） |

替换时文件头必须写：

```markdown
> 来源：<学校教务处 / 学院官网 URL>
> 更新时间：2026-11-__ 
> 状态：官方
> 核验人：<姓名>
```

替换后重启服务（语料有缓存），再跑：

```bash
python -m unittest tests.test_knowledge -v
python tools/knowledge_audit.py     # 期望退出码 0
```

> 在拿到官方材料前，系统会把这三份标注为“未核验”，检索结果带 `verified=false`，**不会被当成正式数据**。

---

## 7. 当前阻塞

| 项 | 需要谁 | 影响 |
|---|---|---|
| ECS 重新部署 + 配置新令牌 | 队长（SSH）或有 SSH 的人 | 注册工具、真实 Trace |
| AgentArts 控制台注册两个工具 | 队长/李丹阳（需登录） | 工具编排证据 |
| 官方校历/课程规则 | 队长/任俊瑶提供 | 语料核验、正式材料 |
