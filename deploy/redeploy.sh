#!/usr/bin/env bash
# 织时 WeaveTime：ECS 一键重部署（拉代码 → 确保令牌 → 重启 → 自检）
#
# 用法（在 ECS 上，sudo 执行）：
#   cd /opt/weavetime && sudo bash deploy/redeploy.sh
#   APP_DIR=/srv/weavetime SERVICE=weavetime sudo -E bash deploy/redeploy.sh
#
# 特点：
# - 已有 WEAVETIME_TOOL_TOKEN 时不会覆盖；缺失时自动生成并写入（不打印令牌）；
# - 部署后自动检查 /healthz 字段与“无令牌必须 401”；
# - 任何一步失败立即退出，不会留下半启动状态。

set -euo pipefail

APP_DIR="${APP_DIR:-/opt/weavetime}"
ENV_FILE="${ENV_FILE:-/etc/weavetime/weavetime.env}"
SERVICE="${SERVICE:-weavetime}"
PORT="${PORT:-8000}"

log() { printf '\n[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
fail() { printf '\n[FAIL] %s\n' "$*" >&2; exit 1; }

[ -d "$APP_DIR/.git" ] || fail "找不到 git 仓库：$APP_DIR"
cd "$APP_DIR"

log "1/6 拉取最新代码"
sudo -u weavetime git pull --ff-only
COMMIT="$(sudo -u weavetime git rev-parse --short HEAD)"
echo "当前 commit：$COMMIT"

log "2/6 检查环境变量文件"
sudo mkdir -p "$(dirname "$ENV_FILE")"
if [ ! -f "$ENV_FILE" ]; then
  sudo cp "$APP_DIR/deploy/weavetime.env.example" "$ENV_FILE"
  echo "已从模板创建 $ENV_FILE"
fi

if grep -Eq '^WEAVETIME_HOST=.+' "$ENV_FILE"; then
  :
else
  echo 'WEAVETIME_HOST=0.0.0.0' | sudo tee -a "$ENV_FILE" >/dev/null
fi

log "3/6 确保工具令牌存在"
if grep -Eq '^WEAVETIME_TOOL_TOKEN=.+' "$ENV_FILE"; then
  echo "已存在 WEAVETIME_TOOL_TOKEN，保持不变"
else
  NEW_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  printf 'WEAVETIME_TOOL_TOKEN=%s\n' "$NEW_TOKEN" | sudo tee -a "$ENV_FILE" >/dev/null
  echo "已生成新令牌并写入 $ENV_FILE（不在此处显示）"
  echo "稍后在服务器执行：sudo grep '^WEAVETIME_TOOL_TOKEN=' $ENV_FILE"
fi

sudo chown root:weavetime "$ENV_FILE" 2>/dev/null || true
sudo chmod 640 "$ENV_FILE"

log "4/6 重启服务"
sudo cp "$APP_DIR/deploy/weavetime.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart "$SERVICE"
sleep 2
sudo systemctl is-active "$SERVICE" >/dev/null || fail "服务未启动，查看：journalctl -u $SERVICE -n 50"
echo "服务状态：active"

log "5/6 健康检查"
HEALTH="$(curl -fsS "http://127.0.0.1:${PORT}/healthz")" || fail "健康检查失败"
echo "$HEALTH" | python3 -m json.tool
python3 - "$HEALTH" <<'PY'
import json, sys
h = json.loads(sys.argv[1])
missing = [k for k in ("week", "knowledge", "toolTokenEnabled", "store") if k not in h]
if missing:
    raise SystemExit(f"[FAIL] healthz 缺少字段：{missing}（线上仍是旧构建？）")
if not h.get("toolTokenEnabled"):
    raise SystemExit("[FAIL] toolTokenEnabled=false，令牌未生效")
print("healthz 字段完整，令牌已启用")
PY

log "6/6 鉴权检查（无令牌必须 401）"
CODE="$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:${PORT}/v1/schedule" \
  -H 'Content-Type: application/json' -d '{"tasks":[]}')"
echo "无令牌 /v1/schedule → $CODE"
[ "$CODE" = "401" ] || fail "无令牌返回 $CODE，期望 401；检查 WEAVETIME_TOOL_TOKEN 是否为空"

printf '\n部署完成：commit=%s，端口=%s\n' "$COMMIT" "$PORT"
echo "下一步：在本地运行 python backend/tools/check_remote.py --base http://<公网IP>:$PORT"
