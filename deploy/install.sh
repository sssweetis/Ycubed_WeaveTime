#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/weavetime/backend}"
SERVICE_SRC="${SERVICE_SRC:-/opt/weavetime/deploy/weavetime.service}"
SERVICE_DST="/etc/systemd/system/weavetime.service"

if [[ ! -f "$APP_DIR/weavetime/service.py" ]]; then
  echo "ERROR: backend not found at $APP_DIR" >&2
  exit 1
fi
if [[ ! -f "$APP_DIR/.env" ]]; then
  echo "ERROR: $APP_DIR/.env is missing; copy deploy/env.production.example and fill it" >&2
  exit 1
fi
if ! id weavetime >/dev/null 2>&1; then
  sudo useradd --system --home /opt/weavetime --shell /usr/sbin/nologin weavetime
fi
sudo chown -R weavetime:weavetime /opt/weavetime
sudo install -m 0644 "$SERVICE_SRC" "$SERVICE_DST"
sudo systemctl daemon-reload
sudo systemctl enable --now weavetime
sudo systemctl status weavetime --no-pager
