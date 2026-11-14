# ECS 远程核查与工具注册状态（11/13 核查，11/14 更新）

> 负责人：李丹阳　日期：2026-11-14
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

### 2.2 配置令牌并重启（一键脚本，默认不换密钥）

> **队长决定：沿用现有令牌，不轮换。** 脚本默认不会生成新令牌；env 里没有令牌时
> 会提示输入现有令牌（不回显），非交互环境直接报错退出。

仓库里已提供 `deploy/redeploy.sh`，在 ECS 上执行：

```bash
cd /opt/weavetime
sudo bash deploy/redeploy.sh
```

脚本会：拉代码 → 检查/创建 env → 保留已有令牌（或提示输入现有令牌）→ 装 systemd →
重启 → 校验 `healthz` 字段 → 校验“无令牌 401、错误令牌 401”。任何一步失败会立即退出。

**不要**直接使用 `GENERATE_TOKEN=1`，除非确实要轮换；轮换后必须同步更新
AgentArts 两个工具的 Header，否则短调用会 401。

手动方式（等价）：

```bash
sudo nano /etc/weavetime/weavetime.env
# 填入现有令牌，保持与 AgentArts 工具 Header 一致
# WEAVETIME_TOOL_TOKEN=<现有令牌>
# WEAVETIME_HOST=0.0.0.0
sudo chown root:weavetime /etc/weavetime/weavetime.env
sudo chmod 640 /etc/weavetime/weavetime.env
sudo systemctl restart weavetime
sudo systemctl status weavetime --no-pager
```

> 令牌已在聊天里出现过，存在暴露风险；队长已知悉并决定不轮换。
> 注意：不要把它写进仓库、文档、截图或群聊，日志也不回显。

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
$env:WEAVETIME_TOOL_TOKEN="<令牌>"
python backend/tools/check_remote.py --base http://1.95.90.149:8000
```

期望五项全 PASS：

```
[PASS] /healthz           status=ok mode=local token=on
[PASS] 鉴权              无令牌返回 401
[PASS] /v1/schedule       3 blocks, errors=0
[PASS] /v1/validate       errorCount=0, hard=True
[PASS] /api/plan          status=pass, blocks=3
```

任意一项 FAIL 都不要注册；脚本会打印对应排查项。本地开发可加 `--allow-no-auth`。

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

第 2、4 项可直接用脚本生成（**不写令牌**）：

```powershell
$env:WEAVETIME_TOOL_TOKEN="<令牌>"
python backend/tools/capture_tool_call.py --base http://1.95.90.149:8000
```

输出 `docs/evidence/agentarts/YYYYMMDD-tool-call-schedule.json`，包含请求、响应、
HTTP 状态和 `latency_ms`。控制台里的 Trace 截图仍需人工保存。

归档到 `docs/evidence/agentarts/`，并在 `docs/35` 第 6 节填部署记录。
逐步操作（含截图位置、401 排查、工具未调用处理）见 `docs/37-one-short-call-and-trace.md`。

---

## 6. 官方语料收口（校历已完成，其余待材料）

已加“来源/更新时间/状态”强制字段，并新增审计脚本：

```bash
cd backend
python tools/knowledge_audit.py
```

当前审计结果：**3 个文件全部已核验**，脚本退出码 0。

| 文件 | 状态 | 来源 |
|---|---|---|
| `校历.md` | ✅ **官方（已核验）** | 陕西师范大学官网 2026–2027 第一学期校历；原图存 `docs/evidence/knowledge/20261114-snnu-calendar-2026-2027-1.png` |
| `课程规则.md` | ✅ **官方（已核验）** | 陕西师范大学《本科生学籍管理实施细则》摘录；PDF 存 `docs/evidence/knowledge/20261114-snnu-undergraduate-status-rules.pdf` |
| `比赛规则.md` | ✅ **官方（已核验）** | 第十一届华为 ICT 大赛创新赛赛题2官方说明截图（队长提供），按截图转录 |

校历来源：<https://www.snnu.edu.cn/info/1085/102944.htm>。官网原文是图片，`校历.md`
是结构化摘录，文件头已注明“日期以官网图片为准”。

课程规则来源：<https://jwc.snnu.edu.cn/info/1065/3209.htm>（陕师校发〔2019〕88号）。

比赛规则只收录官方截图中出现的内容；报名截止、材料清单等截图未出现的信息没有写入，
避免把团队内部整理当成官方原文。

以后更新语料时，用导入脚本统一补齐文件头（拒绝“示例/待替换/未核验”来源）：

```powershell
python backend/tools/import_corpus.py `
  --file D:\材料\课程大纲.md `
  --name 课程规则 `
  --origin "XX学院《XX课程》教学大纲 https://..." `
  --updated 2026-11-__ `
  --verifier 李丹阳
```

> PDF/Word 请先另存为文本；脚本只接受 `.md` / `.txt`，避免二进制进仓库。

替换后重启服务（语料有缓存），再跑：

```bash
python -m unittest tests.test_knowledge -v
python tools/knowledge_audit.py     # 期望退出码 0
```

> 当前三份语料审计已退出 0。以后替换文件后如果出现“未核验”，检索结果会带 `verified=false`，不会被当成正式数据。

---

## 7. 当前阻塞

| 项 | 需要谁 | 影响 |
|---|---|---|
| ECS 重新部署 + 配置工具令牌 | 队长（SSH）或有 SSH 的人 | 工具真实调用、Trace 证据（沿用现有令牌，不轮换） |
| AgentArts 注册两个工具 | ✅ 已完成（你已注册） | 待部署后做一次短调用验证 |
| 一次短调用 + Trace 截图 | 李丹阳/队长（控制台） | 工具编排证据 |
