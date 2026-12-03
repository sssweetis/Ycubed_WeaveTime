"""AgentArts 签名桥（HTTP 外壳）。

作用：把"向 AgentArts 运行时发消息"包装成普通 HTTP 接口，供后端 `/api/plan` 的 proxy 模式调用。

为什么要桥：AgentArts 运行时的数据面是 WebSocket `/ws`（E2A `chat.send`，IAM 签名），
后端服务不能也不应该持有凭据；桥部署在可信位置（队长本机或 ECS），
只暴露 POST /plan，内部调用 `agentarts_ws_client`。

默认使用 WebSocket 数据面客户端（`agentarts_ws_client:call`）；
高代码运行时可显式设置 `BRIDGE_CLIENT=agentarts_http_client:call`。
本地无凭据演练可显式设置 `BRIDGE_CLIENT=mock_client:call`。
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DEFAULT_CLIENT = "agentarts_ws_client:call"


def load_client():
    spec = os.environ.get("BRIDGE_CLIENT", DEFAULT_CLIENT)
    if ":" not in spec:
        raise SystemExit(f"BRIDGE_CLIENT 格式应为 模块:函数，收到 '{spec}'")
    module_name, func_name = spec.split(":", 1)
    module = importlib.import_module(module_name)
    func = getattr(module, func_name, None)
    if func is None:
        raise SystemExit(f"模块 {module_name} 中没有函数 {func_name}")
    return spec, func


class Handler(BaseHTTPRequestHandler):
    server_version = "WeaveTimeBridge/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        if os.environ.get("BRIDGE_ACCESS_LOG") == "1":
            super().log_message(fmt, *args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.rstrip("/") in ("", "/healthz"):
            spec, _ = load_client()
            self._send(200, {"status": "ok", "client": spec})
            return
        self._send(404, {"error": {"code": "NOT_FOUND", "message": self.path}})

    def do_POST(self):  # noqa: N802
        if self.path.rstrip("/") != "/plan":
            self._send(404, {"error": {"code": "NOT_FOUND", "message": self.path}})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 512 * 1024:
            self._send(400, {"error": {"code": "BAD_BODY", "message": "请求体为空或过大"}})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": {"code": "BAD_JSON", "message": str(exc)}})
            return
        if not isinstance(payload, dict):
            self._send(400, {"error": {"code": "BAD_JSON", "message": "顶层必须是对象"}})
            return

        headers = {
            "Authorization": self.headers.get("Authorization", ""),
            "X-WeaveTime-Token": self.headers.get("X-WeaveTime-Token", ""),
        }
        try:
            _, client = load_client()
            result = client(payload, headers)
        except Exception as exc:  # noqa: BLE001
            self._send(502, {"error": {"code": "BRIDGE_UPSTREAM_ERROR", "message": str(exc)}})
            return
        if not isinstance(result, dict):
            self._send(502, {"error": {"code": "BRIDGE_BAD_RESPONSE", "message": "客户端必须返回 JSON 对象"}})
            return
        self._send(200, result)


def run() -> None:
    host = os.environ.get("BRIDGE_HOST", "127.0.0.1")
    port = int(os.environ.get("BRIDGE_PORT", "8100"))
    spec, _ = load_client()
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"AgentArts 桥已启动：http://{host}:{port}/plan（client={spec}）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
