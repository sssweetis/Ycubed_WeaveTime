# -*- coding: utf-8 -*-
"""诊断：打印一次签名请求的响应头（不打印密钥/Authorization）。"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agentarts_http_client as c
from probe_runtime import load_env_file


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)

    url = c._endpoint()
    body = json.dumps(c._body("只回复 OK"), ensure_ascii=False).encode("utf-8")
    headers = c._headers("diag-signed-headers", body)
    auth = headers.get("Authorization", "")
    print("endpoint =", url)
    print("auth_scheme_prefix =", auth.split(" ", 1)[0])
    print("auth_has_credential =", "Credential=" in auth)
    print("auth_signed_headers =", auth.split("SignedHeaders=", 1)[1].split(",", 1)[0] if "SignedHeaders=" in auth else "?")
    print("signed_header_names =", sorted(headers.keys()))
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            print("status =", resp.status)
            print("headers =", dict(resp.headers))
            print("body =", resp.read().decode("utf-8", errors="replace")[:1000])
    except urllib.error.HTTPError as exc:
        print("status =", exc.code)
        print("headers =", dict(exc.headers))
        print("body =", exc.read().decode("utf-8", errors="replace")[:1000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
