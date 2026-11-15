#!/usr/bin/env python3
"""Smoke-test the v2 chat contract against a running WeaveTime backend.

Usage:
  python backend/tools/v2_acceptance_check.py --base http://127.0.0.1:8000
  python backend/tools/v2_acceptance_check.py --base https://example.com --session demo-session

This script intentionally uses only the public /api/chat endpoint and the
fixtures in backend/data/v2_acceptance_cases.json. It checks response shape,
clarification before scheduling, proposal confirmation, and negotiation.
It does not print tool tokens or request credentials.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "data" / "v2_acceptance_cases.json"
TYPES = {"clarification", "proposal", "negotiation", "confirmed"}


def post_json(base: str, path: str, body: dict, token: str = "") -> tuple[int, dict]:
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-WeaveTime-Token"] = token
    req = urllib.request.Request(base.rstrip("/") + path, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"error": {"message": raw[:300]}}


def check_case(base: str, session: str, case: dict, verbose: bool) -> list[str]:
    case_id = case["id"]
    status, data = post_json(base, "/api/chat", {
        "session_id": f"{session}-{case_id}",
        "message": case["message"],
    })
    failures: list[str] = []
    expect = case.get("expect", {})

    expected_status = expect.get("status")
    if expected_status is not None and status != expected_status:
        failures.append(f"status {status}, expected {expected_status}")

    expected_error = expect.get("error_code")
    if expected_error:
        actual_error = (data.get("error") or {}).get("code")
        if actual_error != expected_error:
            failures.append(f"error code {actual_error!r}, expected {expected_error!r}")

    if "type" in expect:
        actual_type = data.get("type")
        if actual_type != expect["type"]:
            failures.append(f"type {actual_type!r}, expected {expect['type']!r}")
        if actual_type not in TYPES:
            failures.append(f"unknown response type {actual_type!r}")

    if "type_one_of" in expect:
        actual_type = data.get("type")
        if actual_type not in expect["type_one_of"]:
            failures.append(f"type {actual_type!r}, expected one of {expect['type_one_of']}")

    if "requires_confirmation" in expect:
        actual = data.get("requires_confirmation")
        if actual is not expect["requires_confirmation"]:
            failures.append(f"requires_confirmation {actual!r}")

    if "missing_contains" in expect:
        actual_missing = set(data.get("missing") or [])
        for key in expect["missing_contains"]:
            if key not in actual_missing:
                failures.append(f"missing does not contain {key!r}")

    if "options_min" in expect:
        options = data.get("options") or []
        if len(options) < expect["options_min"]:
            failures.append(f"options {len(options)}, expected at least {expect['options_min']}")

    if "no_write" in expect:
        # A write should never be observable on /api/chat. This flag is
        # documentation for the backend test harness; the live endpoint must
        # be checked separately through /api/plan after the call.
        if data.get("type") == "confirmed":
            failures.append("clarification/help path unexpectedly returned confirmed")

    if verbose:
        print(f"{case_id}: HTTP {status} type={data.get('type')!r} reply={data.get('reply', '')!r}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--session", default="v2-smoke")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    payload = json.loads(CASES.read_text(encoding="utf-8"))
    failures = 0
    for case in payload["cases"]:
        errors = check_case(args.base, args.session, case, args.verbose)
        if errors:
            failures += 1
            print(f"[FAIL] {case['id']}")
            for error in errors:
                print(f"  - {error}")
        elif args.verbose:
            print(f"[PASS] {case['id']}")

    if failures:
        print(f"\n{failures} case(s) failed.")
        return 1
    print(f"\nAll {len(payload['cases'])} contract cases passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())