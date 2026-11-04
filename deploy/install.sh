#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/weavetime/backend}"
ROOT_DIR="${ROOT_DIR:-$(cd "$APP_DIR/.." && pwd)}"
SERVICE_SRC="${SERVICE_SRC:-$ROOT_DIR/deploy/weavetime.service}"
ENV_SRC="${ENV_SRC:-$ROOT_DIR/deploy/weavetime.env.example}"
ENV_DIR="/etc/weavetime"
ENV_DST="$ENV_DIR/weavetime.env"
SERVICE_DST="/etc/systemd/system/weavetime.service"

if [[ ! -f "$APP_DIR/weavetime/service.py" ]]; then
  echo "ERROR: backend not found at $APP_DIR" >&2
  exit 1
fi
if [[ ! -f "$SERVICE_SRC" ]]; then
  echo "ERROR: service file not found: $SERVICE_SRC" >&2
  exit 1
fi
if [[ ! -f "$ENV_SRC" ]]; then
  echo "ERROR: env template not found: $ENV_SRC" >&2
  exit 1
fi
if ! id weavetime >/dev/null 2>&1; then
  sudo useradd --system --home /opt/weavetime --shell /usr/sbin/nologin weavetime
fi

sudo install -d -m 0755 /opt/weavetime "$ENV_DIR"
sudo chown -R weavetime:weavetime /opt/weavetime

if [[ ! -f "$ENV_DST" ]]; then
  sudo install -m 0640 -o root -g weavetime "$ENV_SRC" "$ENV_DST"
  echo "Edit $ENV_DST and fill WEAVETIME_TOOL_TOKEN, then rerun this script." >&2
  exit 1
fi
if ! sudo grep -Eq '^WEAVETIME_TOOL_TOKEN=.+$' "$ENV_DST"; then
  echo "ERROR: WEAVETIME_TOOL_TOKEN is empty in $ENV_DST" >&2
  exit 1
fi

sudo install -m 0644 "$SERVICE_SRC" "$SERVICE_DST"
sudo systemctl daemon-reload
sudo systemctl enable --now weavetime
sudo systemctl status weavetime --no-pager
