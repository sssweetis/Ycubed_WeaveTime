"""测试用的假 AgentArts 客户端：模拟 managed_agents_client.py 的命令行行为。

通过 FAKE_MODE 控制输出：
- contract：输出 `回复: <契约 JSON>`
- fenced：输出 markdown 代码块包裹的契约 JSON
- text：只输出自然语言
- fail：非零退出并回显 AK/SK（用于验证脱敏）
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

parser = argparse.ArgumentParser()
for flag in ("--url", "--auth-type", "--ak", "--sk", "--session-id", "--message"):
    parser.add_argument(flag, required=True)
args = parser.parse_args()

mode = os.environ.get("FAKE_MODE", "contract")
print(f"[client] session={args.session_id}")

CONTRACT = {
    "assistant_message": "已生成 2 个时间块",
    "clarifying_questions": [],
    "tasks": [{"task_id": "T1", "title": "实验报告"}],
    "schedule_draft": [
        {
            "block_id": "T1#2026-11-02#08:00",
            "task_id": "T1",
            "date": "2026-11-02",
            "start_time": "08:00",
            "end_time": "09:30",
            "reason": "假客户端",
            "evidence": ["用户输入"],
            "confidence": "high",
        }
    ],
    "validation_result": {"status": "pass", "reason": "通过", "errors": [], "warnings": []},
    "need_confirmation": False,
}

if mode == "fail":
    print(
        f"error: ak={args.ak} sk={args.sk} token={os.environ.get('WEAVETIME_TOOL_TOKEN','')}",
        file=sys.stderr,
    )
    sys.exit(3)

if mode == "text":
    print("回复: 请补充固定课程和可用时间")
    sys.exit(0)

if mode == "slow":
    time.sleep(5)
    print("回复: 慢响应")
    sys.exit(0)

body = json.dumps(CONTRACT, ensure_ascii=False)
if mode == "fenced":
    print("```json")
    print(body)
    print("```")
else:
    print(f"回复: {body}")
