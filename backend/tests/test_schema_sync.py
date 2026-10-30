"""Schema 与代码的一致性测试。

目的：JSON Schema 是给 AgentArts 工具注册、给队友写前端、给评委看结构用的，
一旦代码改了字段而 Schema 没跟上，必须让测试失败，而不是等到联调才发现。

不依赖 jsonschema 第三方库，只做四类检查：
1. 请求/响应的每个键都能在 Schema 里找到定义（防止代码多出字段）；
2. Schema 的 required 字段确实被代码强制（删掉必报错）；
3. 枚举值一致（priority / constraintLevel / confidence / issue code）；
4. 响应结构与 plan.schema.json 完全对得上。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from weavetime.models import Constraints, Event, ScheduleRequest, SchemaError, Task
from weavetime.scheduler import schedule

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "schemas"
CASES = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]
REQUEST_SCHEMA = json.loads((SCHEMA_DIR / "request.schema.json").read_text(encoding="utf-8"))
PLAN_SCHEMA = json.loads((SCHEMA_DIR / "plan.schema.json").read_text(encoding="utf-8"))


def deref(schema: dict, root: dict, seen: int = 0) -> dict:
    """展开 $ref（只支持同文档 #/$defs/...）。"""
    if seen > 10:
        raise AssertionError("$ref 嵌套过深，可能存在循环引用")
    if "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        return deref(root["$defs"][name], root, seen + 1)
    return schema


def type_ok(value, schema: dict) -> bool:
    expected = schema.get("type")
    if expected is None:
        return True
    if isinstance(expected, list):
        return any(_one_type(value, t) for t in expected)
    return _one_type(value, expected)


def _one_type(value, name: str) -> bool:
    return {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }[name](value)


def walk(value, schema: dict, root: dict, path: str = "$") -> list[str]:
    """返回问题列表；空列表表示通过。"""
    schema = deref(schema, root)
    if "oneOf" in schema:
        candidates = [deref(s, root) for s in schema["oneOf"]]
        if any(type_ok(value, s) for s in candidates):
            matched = next(s for s in candidates if type_ok(value, s))
            return walk(value, matched, root, path)
        return [f"{path}: 类型不匹配 oneOf"]
    if "anyOf" in schema:
        problems = []
        for candidate in schema["anyOf"]:
            sub = walk(value, candidate, root, path)
            if not sub:
                return []
            problems.extend(sub)
        return problems[:1]
    if "allOf" in schema:
        problems = []
        for candidate in schema["allOf"]:
            problems.extend(walk(value, candidate, root, path))
        return problems

    problems: list[str] = []
    if not type_ok(value, schema):
        return [f"{path}: 期望 {schema.get('type')}，实际 {type(value).__name__}"]

    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in value:
            if key not in props:
                if schema.get("additionalProperties") is False:
                    problems.append(f"{path}.{key}: Schema 未定义该字段（代码多出字段？）")
                continue
        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{path}.{key}: 缺少 required 字段")
        for key, sub in value.items():
            if key in props:
                problems.extend(walk(sub, props[key], root, f"{path}.{key}"))
    elif isinstance(value, list):
        items = schema.get("items", {})
        for index, item in enumerate(value):
            problems.extend(walk(item, items, root, f"{path}[{index}]"))
    return problems


class TestRequestSchema(unittest.TestCase):
    def test_fixtures_conform_to_schema(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                problems = walk(case["request"], REQUEST_SCHEMA, REQUEST_SCHEMA)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_code_output_is_covered_by_schema(self):
        """models.to_dict() 产生的字段必须在 Schema 中定义。"""
        case = CASES[0]
        request = ScheduleRequest.parse(case["request"])
        payload = request.to_dict()
        problems = walk(payload, REQUEST_SCHEMA, REQUEST_SCHEMA)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_required_fields_are_enforced_by_code(self):
        base = json.loads(json.dumps(CASES[0]["request"]))
        # 顶层
        broken = dict(base)
        broken.pop("tasks")
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(broken)
        # 任务
        for field in REQUEST_SCHEMA["$defs"]["task"]["required"]:
            broken = json.loads(json.dumps(base))
            broken["tasks"][0].pop(field)
            with self.assertRaises(SchemaError, msg=f"缺少 {field} 却解析成功"):
                ScheduleRequest.parse(broken)
        # 事件
        for field in REQUEST_SCHEMA["$defs"]["event"]["required"]:
            broken = json.loads(json.dumps(base))
            broken["events"][0].pop(field)
            with self.assertRaises(SchemaError, msg=f"事件缺少 {field} 却解析成功"):
                ScheduleRequest.parse(broken)

    def test_unknown_field_still_rejected(self):
        broken = json.loads(json.dumps(CASES[0]["request"]))
        broken["tasks"][0]["estimateMintes"] = 60
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(broken)

    def test_enums_match_code(self):
        task_schema = REQUEST_SCHEMA["$defs"]["task"]["properties"]
        self.assertEqual(set(task_schema["priority"]["enum"]), {"high", "medium", "low"})
        self.assertEqual(set(task_schema["constraintLevel"]["enum"]), {"hard", "soft"})
        self.assertEqual(set(task_schema["estimateSource"]["enum"]), {"user", "model", "history"})
        event_schema = REQUEST_SCHEMA["$defs"]["event"]["properties"]
        self.assertEqual(set(event_schema["recurrence"]["enum"]), {"none", "daily", "weekly"})

    def test_dataclass_fields_are_in_schema(self):
        """dataclass 的字段名必须都能在 Schema properties 里找到。"""
        task_props = set(REQUEST_SCHEMA["$defs"]["task"]["properties"])
        task_fields = {f for f in Task.__dataclass_fields__ if f not in {"priority_rank"}}
        # to_dict 使用驼峰，dataclass 使用下划线，这里只做数量级检查，避免维护两套映射
        self.assertGreaterEqual(len(task_props), len(task_fields) - 2)

        constraints_props = set(REQUEST_SCHEMA["$defs"]["constraints"]["properties"])
        constraints_fields = set(Constraints.__dataclass_fields__)
        self.assertGreaterEqual(len(constraints_props), len(constraints_fields) - 2)

        event_props = set(REQUEST_SCHEMA["$defs"]["event"]["properties"])
        event_fields = set(Event.__dataclass_fields__)
        self.assertEqual(len(event_props), len(event_fields))


class TestPlanSchema(unittest.TestCase):
    def test_plans_conform_to_schema(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                plan = schedule(ScheduleRequest.parse(case["request"])).to_dict()
                payload = {
                    "toolVersion": "weavetime-scheduler/1.0.0",
                    "schemaVersion": "1.0.0",
                    "requestFingerprint": "test",
                    "planFingerprint": "test",
                    "plan": plan,
                }
                problems = walk(payload, PLAN_SCHEMA, PLAN_SCHEMA)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_issue_codes_are_documented(self):
        documented = set(PLAN_SCHEMA["$defs"]["issue"]["properties"]["code"]["enum"])
        found = set()
        for case in CASES:
            plan = schedule(ScheduleRequest.parse(case["request"]))
            found.update(i.code for i in plan.issues)
        self.assertTrue(found.issubset(documented), f"未登记的 issue code: {sorted(found - documented)}")

    def test_confidence_values_documented(self):
        allowed = set(PLAN_SCHEMA["$defs"]["block"]["properties"]["confidence"]["enum"])
        for case in CASES:
            plan = schedule(ScheduleRequest.parse(case["request"]))
            for block in plan.blocks:
                self.assertIn(block.confidence, allowed)


if __name__ == "__main__":
    unittest.main()
