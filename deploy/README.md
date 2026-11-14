# 华为云 ECS 部署包（后端）

> 负责人：李丹阳　日期：2026-11-03
> 适用：Ubuntu 22.04 / 2C4G / Python 3.10+，**不需要安装任何第三方包**
> 目标：ECS 到手后 30 分钟内让 `/healthz` 可公网访问，并支持 AgentArts 工具调用。

---

## 1. 文件

| 文件 | 用途 |
|---|---|
| `deploy/weavetime.service` | systemd 单元，开机自启、崩溃重启 |
| `deploy/redeploy.sh` | **一键重部署**：拉代码、保留现有令牌、重启、自检（见 `docs/36`） |
| `deploy/weavetime.env.example` | 环境变量模板（**填写后的文件不进仓库**） |
| `backend/tools/check_remote.py` | 部署后自检脚本（健康 + 401 + 两个工具 + 契约） |
| `backend/tools/fingerprint_report.py` | 生成 fingerprint 一致性报告 |

## 1.1 依赖

| 项 | 要求 |
|---|---|
| Python | **3.10+**（使用了 `str \| None` 等新语法） |
| 第三方包 | **零**，无需 `pip install`；`backend/requirements.txt` 仅用于显式声明 |
| 系统服务 | systemd（Ubuntu 22.04 自带） |
| 磁盘 | 代码 < 5 MB，运行时数据为 JSON，< 1 MB |
| 网络 | 出站仅 proxy 模式需要访问上游；入站 8000（或 443 经 Nginx） |

验证：

```bash
python3 --version                 # >= 3.10
cd /opt/weavetime/backend && python3 -m unittest discover -s tests -t .
```

---

## 2. 部署步骤（复制粘贴即可）

```bash
# 1) 建运行用户与目录
sudo useradd --system --create-home --shell /usr/sbin/nologin weavetime
sudo mkdir -p /opt/weavetime /etc/weavetime
sudo chown -R weavetime:weavetime /opt/weavetime

# 2) 拉代码（改成实际仓库地址；私有仓库需部署密钥或临时 token）
sudo -u weavetime git clone <repo-url> /opt/weavetime
# 更新时：sudo -u weavetime git -C /opt/weavetime pull --ff-only

# 3) 工具令牌（首次部署生成；已部署则沿用现有，不要轮换）
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

# 4) 配置环境变量
sudo cp /opt/weavetime/deploy/weavetime.env.example /etc/weavetime/weavetime.env
sudo nano /etc/weavetime/weavetime.env       # 填 WEAVETIME_TOOL_TOKEN，先保持 PLAN_UPSTREAM_MODE=local
sudo chown root:weavetime /etc/weavetime/weavetime.env
sudo chmod 640 /etc/weavetime/weavetime.env

# 5) 安装 systemd 单元
sudo cp /opt/weavetime/deploy/weavetime.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now weavetime

# 6) 本机验证
curl -s http://127.0.0.1:8000/healthz
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/v1/schedule \
  -H "Content-Type: application/json" -d '{}'      # 期望 401（未带令牌）
```

---

## 3. 安全组与网络

| 端口 | 来源 | 说明 |
|---|---|---|
| 22 | 仅本人 IP | SSH |
| 8000 | AgentArts 出口 / 有限 IP | 工具调用；正式演示前可加 Nginx 走 443 |

- 不建议对 `0.0.0.0/0` 全开 8000；至少配合 `WEAVETIME_TOOL_TOKEN`。
- 有域名后建议 Nginx + HTTPS，`/api/*` 给前端、`/v1/*` 给工具，二者可分开限流。

---

## 4. 公网自检（在本地电脑跑，不在服务器）

```powershell
# PowerShell
$env:WEAVETIME_TOOL_TOKEN="<令牌>"
python backend/tools/check_remote.py --base http://<ECS公网IP>:8000
```

令牌支持两种传递方式（服务端等价）：

- `X-WeaveTime-Token: <token>`
- `Authorization: Bearer <token>`（部分平台的工具配置只提供这个字段）

期望：

```
工具令牌：已配置（不回显）

[PASS] /healthz           status=ok mode=local
[PASS] /v1/schedule       3 blocks, errors=0
[PASS] /api/plan          status=pass, blocks=3

结论：服务可供 AgentArts 调用（注册后用 docs/15 第 5 节步骤）
```

---

## 5. 切到 proxy（等 AgentArts 侧就绪）

```bash
sudo nano /etc/weavetime/weavetime.env
# PLAN_UPSTREAM_MODE=proxy
# PLAN_UPSTREAM_URL=http://<上游地址>/...
sudo systemctl restart weavetime
curl -s http://127.0.0.1:8000/healthz   # planApi.mode 应为 proxy
```

**重要**：`PLAN_UPSTREAM_URL` 必须是一个**返回契约 v1 的 HTTP 服务**。
如果上游是 AgentArts 运行时（WebSocket + AK/SK + V11-HMAC-SHA256 签名），
需要先有一个负责签名的 HTTP 桥（可直接复用 `private/tools/managed_agents_client.py` 的签名逻辑），
**不要把 AK/SK 写进本服务或环境变量模板**。

---

## 6. 运维

```bash
sudo systemctl status weavetime
sudo journalctl -u weavetime -n 100 --no-pager
sudo systemctl restart weavetime
```

- 日志走 journald，默认自动轮转；不需要额外配置 logrotate。
- 数据在 `/opt/weavetime/backend/data/runtime/store.json`，删除该目录即可重置演示数据。
- 更新：`sudo bash deploy/redeploy.sh`（推荐，含令牌检查与 401 自检）；或 `git pull` → `systemctl restart weavetime`；回滚：`git checkout <tag>` → 重启。
- 令牌策略：默认**不换密钥**，保留 env 里的现有令牌；只有 `GENERATE_TOKEN=1 sudo -E bash deploy/redeploy.sh` 才会生成新令牌（生成后必须同步 AgentArts 工具 Header）。

---

## 7. 故障排查

| 现象 | 检查 |
|---|---|
| 公网打不开 | 安全组 8000、`WEAVETIME_HOST=0.0.0.0`、`systemctl status` |
| 401 | 请求头 `X-WeaveTime-Token` 与 `WEAVETIME_TOOL_TOKEN` 不一致 |
| 502 | proxy 上游返回错误或非契约 JSON，看 `journalctl` |
| 503 | 上游地址空 / 连不上，或 `PLAN_UPSTREAM_MODE=proxy` 但没配 URL |
| 服务起不来 | `journalctl -u weavetime -n 50`；确认 `data/runtime` 可写 |
