"""本地 HTTP 服务：把排程器封装成 AgentArts 可调用的工具服务。

为什么用标准库 http.server 而不是 FastAPI：
- 比赛现场、评委电脑、队友电脑都不一定能装依赖；
- 零依赖意味着 `python -m weavetime.service` 就能跑，演示不会因为环境挂掉；
- 接口形状与 FastAPI 版一致，之后要迁移只改这一层。

接口：
  GET  /healthz        健康检查
  GET  /v1/schema      请求/响应结构说明（给 AgentArts 工具配置用）
  POST /v1/schedule    排程：{tasks, events, constraints} -> plan
  POST /v1/validate    只校验给定 blocks，不排程
"""

from __future__ import annotations

import base64
import binascii
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import struct
import zipfile
import zlib
from html import unescape
from pathlib import Path
from xml.etree import ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import sessions, store
from .sessions import SessionError
from .models import SCHEMA_VERSION, TOOL_VERSION, ScheduleRequest, SchemaError
from .adapter import ContractError, validate_contract
from .chat_flow import ChatFlowError, PROPOSAL_TYPES, chat_turn, confirm_proposal, regenerate_proposal
from .documents import extract_candidates
from .knowledge import search as knowledge_search, stats as knowledge_stats
from .orchestrator import current_mode, local_plan, plan_from_contract
from .scheduler import schedule
from .store import StoreError
from .timeutil import canonical_json, dumps_pretty, fingerprint
from .validator import validate
from .week import WeekRuleError, week_context

MAX_BODY_BYTES = 12 * 1024 * 1024  # 12MB：附件 base64 后仍有余量，普通 JSON 远小于此
TOOL_TOKEN = (os.environ.get("WEAVETIME_TOOL_TOKEN") or "").strip()


def _envelope(payload: dict, request_body: dict) -> dict:
    """统一响应包装。fingerprint 用于现场证明"相同输入 -> 相同输出"。"""
    return {
        "toolVersion": TOOL_VERSION,
        "schemaVersion": SCHEMA_VERSION,
        "requestFingerprint": fingerprint(request_body),
        "planFingerprint": fingerprint(payload.get("plan", payload)),
        **payload,
    }


def handle_schedule(body: dict) -> tuple[int, dict]:
    request = ScheduleRequest.parse(body)
    plan = schedule(request)
    return 200, _envelope({"plan": plan.to_dict()}, body)


def handle_validate(body: dict) -> tuple[int, dict]:
    raw = dict(body)
    blocks_raw = raw.pop("blocks", [])
    if not isinstance(blocks_raw, list):
        raise SchemaError("blocks 必须是数组", "$.blocks")
    request = ScheduleRequest.parse(raw)
    blocks = [_block_from_dict(item) for item in blocks_raw]
    issues = validate(request, blocks)
    return 200, _envelope(
        {
            "issues": [i.to_dict() for i in issues],
            "summary": {
                "errorCount": sum(1 for i in issues if i.severity == "error"),
                "warningCount": sum(1 for i in issues if i.severity == "warning"),
                "hardConstraintSatisfied": not any(i.severity == "error" for i in issues),
            },
        },
        body,
    )


def handle_plan(body: dict) -> tuple[int, dict]:
    """统一编排入口：契约 v1 进、契约 v1 出。"""
    payload = plan_from_contract(body)
    payload.setdefault("plan_stale", False)
    return 200, payload


def handle_contract_validate(body: dict) -> tuple[int, dict]:
    return 200, validate_contract(body)


def handle_knowledge_search(body: dict) -> tuple[int, dict]:
    query = body.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ContractError("query 必须是非空字符串", "$.query")
    top_k = body.get("top_k", 3)
    try:
        top_k = int(top_k)
    except (TypeError, ValueError) as exc:
        raise ContractError("top_k 必须是整数", "$.top_k") from exc
    return 200, knowledge_search(query, top_k=top_k)


# ---------------------------------------------------------------- 对话 / 附件


def _sanitize_profile_context(value) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ContractError("profile_context 必须是对象或省略", "$.profile_context")
    limits = {"school": 60, "grade": 30, "major": 60}
    result: dict = {}
    gender = value.get("gender")
    if gender is not None:
        if not isinstance(gender, str) or gender not in (
            "male", "female", "other", "prefer_not_to_say", ""
        ):
            raise ContractError("profile_context.gender 取值不合法", "$.profile_context.gender")
        if gender:
            result["gender"] = gender
    age = value.get("age")
    if age is not None:
        if isinstance(age, bool) or not isinstance(age, int) or not (1 <= age <= 120):
            raise ContractError("profile_context.age 必须是 1–120 的整数", "$.profile_context.age")
        result["age"] = age
    for key, limit in limits.items():
        raw = value.get(key)
        if raw is None:
            continue
        if not isinstance(raw, str):
            raise ContractError(f"profile_context.{key} 必须是字符串", f"$.profile_context.{key}")
        cleaned = raw.strip()[:limit]
        if cleaned:
            result[key] = cleaned
    return result or None


def handle_chat(body: dict) -> tuple[int, dict]:
    text = body.get("text", body.get("message"))
    if not isinstance(text, str):
        raise ContractError("text 必须是字符串", "$.text")
    session_id = body.get("session_id")
    if session_id is not None and not isinstance(session_id, str):
        raise ContractError("session_id 必须是字符串或省略", "$.session_id")
    week = body.get("week_start")
    if week is not None and not isinstance(week, str):
        raise ContractError("week_start 必须是字符串或省略", "$.week_start")
    session_version = body.get("session_version")
    if session_version is not None and (
        isinstance(session_version, bool) or not isinstance(session_version, int)
    ):
        raise ContractError("session_version 必须是整数", "$.session_version")
    profile_context = _sanitize_profile_context(body.get("profile_context"))
    return 200, chat_turn(
        text,
        session_id=session_id,
        week_start=week,
        session_version=session_version,
        profile_context=profile_context,
    )


def handle_chat_confirm(body: dict) -> tuple[int, dict]:
    session_id = body.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ContractError("session_id 必填", "$.session_id")
    proposal_id = body.get("proposal_id")
    if not isinstance(proposal_id, str) or not proposal_id.strip():
        raise ContractError("proposal_id 必填", "$.proposal_id")
    version = body.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ContractError("version 必须是整数", "$.version")
    session_version = body.get("session_version")
    if session_version is not None and (
        isinstance(session_version, bool) or not isinstance(session_version, int)
    ):
        raise ContractError("session_version 必须是整数", "$.session_version")
    return 200, confirm_proposal(
        session_id, proposal_id, version, session_version=session_version
    )


def handle_chat_regenerate(body: dict) -> tuple[int, dict]:
    session_id = body.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ContractError("session_id 必填", "$.session_id")
    mode = body.get("mode", "reschedule")
    if mode not in ("reschedule", "reask"):
        raise ContractError("mode 只能是 reschedule 或 reask", "$.mode")
    text = body.get("text")
    if text is not None and not isinstance(text, str):
        raise ContractError("text 必须是字符串或省略", "$.text")
    week = body.get("week_start")
    if week is not None and not isinstance(week, str):
        raise ContractError("week_start 必须是字符串或省略", "$.week_start")
    session_version = body.get("session_version")
    if session_version is not None and (
        isinstance(session_version, bool) or not isinstance(session_version, int)
    ):
        raise ContractError("session_version 必须是整数", "$.session_version")
    tasks = body.get("tasks")
    if tasks is not None:
        if not isinstance(tasks, list) or any(
            not isinstance(item, dict) for item in tasks
        ):
            raise ContractError("tasks 必须是对象数组或省略", "$.tasks")
    return 200, regenerate_proposal(
        session_id,
        mode=mode,
        text=text,
        week_start=week,
        session_version=session_version,
        tasks=tasks,
    )


def handle_sessions_get(query: dict) -> tuple[int, dict]:
    return 200, {"sessions": sessions.list_sessions()}


def handle_session_patch(path: str, body: dict) -> tuple[int, dict]:
    session_id = path.rsplit("/", 1)[-1]
    if not session_id:
        raise ContractError("缺少 session_id", "$.session_id")
    pinned = body.get("pinned")
    if not isinstance(pinned, bool):
        raise ContractError("pinned 必须是布尔值", "$.pinned")
    version = body.get("session_version")
    if version is not None and (isinstance(version, bool) or not isinstance(version, int)):
        raise ContractError("session_version 必须是整数", "$.session_version")
    return 200, sessions.set_pinned(session_id, pinned, expected_version=version)


def handle_session_delete(path: str, query: dict) -> tuple[int, dict]:
    session_id = path.rsplit("/", 1)[-1]
    if not session_id:
        raise ContractError("缺少 session_id", "$.session_id")
    values = query.get("session_version") or []
    version = int(values[0]) if values and values[0] else None
    sessions.delete_session(session_id, expected_version=version)
    return 200, {"deleted": True, "session_id": session_id}


def handle_message_delete(path: str, query: dict) -> tuple[int, dict]:
    parts = [part for part in path.split("/") if part]
    if len(parts) < 4:
        raise ContractError("路径应为 /api/sessions/{id}/messages/{message_id}", "$.message_id")
    session_id, message_id = parts[-3], parts[-1]
    delete_tasks = str((query.get("delete_tasks") or ["false"])[0]).lower() in ("1", "true", "yes")
    values = query.get("session_version") or []
    version = int(values[0]) if values and values[0] else None
    return 200, sessions.delete_message(
        session_id, message_id, delete_tasks=delete_tasks, expected_version=version
    )


def handle_message_edit(path: str, body: dict) -> tuple[int, dict]:
    parts = [part for part in path.split("/") if part]
    if len(parts) < 4:
        raise ContractError("路径应为 /api/sessions/{id}/messages/last/edit", "$.message_id")
    session_id = parts[-4]
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ContractError("text 必须是非空字符串", "$.text")
    version = body.get("session_version")
    if version is not None and (isinstance(version, bool) or not isinstance(version, int)):
        raise ContractError("session_version 必须是整数", "$.session_version")
    edit = sessions.edit_last_user_message(session_id, text, expected_version=version)
    week = body.get("week_start") if isinstance(body.get("week_start"), str) else None
    result = chat_turn(text, session_id=session_id, week_start=week)
    return 200, {
        **result,
        "edited_message_id": edit["message_id"],
        "removed_message_ids": edit["removed_message_ids"],
    }


def _sync_session_task(session_id: str, week: str | None, task_id: str) -> None:
    session = sessions.get(session_id)
    if not session:
        return
    current = next(
        (task for task in store.get_calendar(week, session_id)["tasks"] if task.get("task_id") == task_id),
        None,
    )
    tasks = session.get("tasks") or []
    if current is None:
        session["tasks"] = [task for task in tasks if task.get("task_id") != task_id]
    else:
        for index, task in enumerate(tasks):
            if task.get("task_id") == task_id:
                tasks[index] = {**task, **current}
                break
        session["tasks"] = tasks
    session["proposal"] = None
    sessions.save(session)


def handle_block_delete(path: str, body: dict) -> tuple[int, dict]:
    parts = [part for part in path.split("/") if part]
    # 支持 /api/tasks/{task_id}/blocks/delete（body.block_id）
    # 以及 /api/tasks/{task_id}/blocks/{block_id}/delete（block_id 不能含 #）
    if len(parts) >= 4 and parts[-1] == "delete" and parts[-2] == "blocks":
        task_id = parts[-3]
        block_id = body.get("block_id")
    elif len(parts) >= 5 and parts[-1] == "delete" and parts[-3] == "blocks":
        task_id, block_id = parts[-4], parts[-2]
    else:
        raise ContractError("路径应为 /api/tasks/{task_id}/blocks/delete", "$.block_id")
    if not isinstance(block_id, str) or not block_id.strip():
        raise ContractError("block_id 必填", "$.block_id")
    session_id = body.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ContractError("session_id 必填", "$.session_id")
    week = body.get("week_start")
    if week is not None and not isinstance(week, str):
        raise ContractError("week_start 必须是字符串或省略", "$.week_start")
    shrink = body.get("shrink_task", False)
    if not isinstance(shrink, bool):
        raise ContractError("shrink_task 必须是布尔值", "$.shrink_task")
    version = body.get("plan_version")
    if version is not None and (isinstance(version, bool) or not isinstance(version, int)):
        raise ContractError("plan_version 必须是整数", "$.plan_version")
    result = store.delete_plan_block(
        week, session_id, task_id, block_id, shrink_task=shrink, expected_version=version
    )
    _sync_session_task(session_id, week, task_id)
    return 200, result


def handle_task_delete_scoped(path: str, query: dict) -> tuple[int, dict]:
    task_id = path.rsplit("/", 1)[-1]
    if not task_id:
        raise ContractError("缺少 task_id", "$.task_id")
    session_id = (query.get("session_id") or [""])[0]
    if not session_id:
        raise ContractError("session_id 必填", "$.session_id")
    confirmed = str((query.get("confirmed") or ["false"])[0]).lower() in ("1", "true", "yes")
    values = query.get("plan_version") or []
    version = int(values[0]) if values and values[0] else None
    week = _week_from(query)
    result = store.delete_task_scoped(
        week, session_id, task_id, confirmed=confirmed, expected_version=version
    )
    _sync_session_task(session_id, week, task_id)
    return 200, result


ATTACHMENT_LIMITS = {
    "txt": 64 * 1024,
    "md": 64 * 1024,
    "markdown": 64 * 1024,
    "csv": 64 * 1024,
    "docx": 5 * 1024 * 1024,
    "pdf": 5 * 1024 * 1024,
    "png": 5 * 1024 * 1024,
    "jpg": 5 * 1024 * 1024,
    "jpeg": 5 * 1024 * 1024,
}
ATTACHMENT_TYPES = tuple(ATTACHMENT_LIMITS)
TEXT_TYPES = {"txt", "md", "markdown", "csv"}
IMAGE_TYPES = {"png", "jpg", "jpeg"}


class AttachmentParseError(ValueError):
    def __init__(self, message: str, code: str = "ATTACHMENT_PARSE_FAILED"):
        super().__init__(message)
        self.message = message
        self.code = code


def attachment_capability() -> dict:
    return {
        "enabled": True,
        "types": list(ATTACHMENT_TYPES),
        "maxBytes": max(ATTACHMENT_LIMITS.values()),
        "maxBytesByType": dict(ATTACHMENT_LIMITS),
        "upload": "json-base64",
        "parseStatus": ["parsed", "metadata_only", "no_text"],
    }


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AttachmentParseError("文本编码无法识别（支持 UTF-8 / GB18030）", "ATTACHMENT_ENCODING")


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            raw = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise AttachmentParseError("Word 文件损坏或不是 .docx", "ATTACHMENT_CORRUPT") from exc

    namespace_uri = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    namespace = f"{{{namespace_uri}}}"
    if b"xmlns:w=" not in raw:
        raw = raw.replace(
            b"<w:document",
            f'<w:document xmlns:w="{namespace_uri}"'.encode("utf-8"),
            1,
        )
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        xml = raw.decode("utf-8", errors="replace")
        xml = re.sub(r"</w:tc>", " | ", xml)
        xml = re.sub(r"</w:(?:p|tr)>", "\n", xml)
        runs = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", xml, flags=re.S)
        return unescape("\n".join(part.strip() for part in runs if part.strip())).strip()

    def paragraph_text(paragraph) -> str:
        return "".join(
            node.text or ""
            for node in paragraph.iter(f"{namespace}t")
        ).strip()

    lines: list[str] = []

    def walk(node) -> None:
        for child in node:
            if child.tag == f"{namespace}tbl":
                for row in child.findall(f".//{namespace}tr"):
                    cells: list[str] = []
                    for cell in row.findall(f"./{namespace}tc"):
                        cell_text = " ".join(
                            text
                            for paragraph in cell.findall(f".//{namespace}p")
                            if (text := paragraph_text(paragraph))
                        )
                        if cell_text:
                            cells.append(cell_text)
                    if cells:
                        lines.append(" | ".join(cells))
            elif child.tag == f"{namespace}p":
                text = paragraph_text(child)
                if text:
                    lines.append(text)
            else:
                walk(child)

    walk(root)
    return "\n".join(lines).strip()


def _pdf_unescape(value: bytes) -> str:
    value = value.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
    if value.startswith(b"\xfe\xff"):
        return value[2:].decode("utf-16-be", errors="ignore")
    return value.decode("latin-1", errors="ignore")


def _pdf_text_with_external_tools(data: bytes) -> str:
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            completed = subprocess.run(
                [pdftotext, "-layout", "-", "-"],
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
            text = completed.stdout.decode("utf-8", errors="replace").strip()
            if completed.returncode == 0 and text:
                task_hint = re.search(
                    r"提交|截止|报名|上传|作业|报告|考试|会议|答辩|deadline|ddl",
                    text,
                    re.I,
                )
                if task_hint:
                    return text
                direct_text = text
        except (OSError, subprocess.SubprocessError):
            direct_text = ""

    pdftoppm = shutil.which("pdftoppm")
    tesseract = shutil.which("tesseract")
    if not pdftoppm or not tesseract:
        return ""

    try:
        with tempfile.TemporaryDirectory(prefix="weavetime-pdf-ocr-") as directory:
            root = Path(directory)
            source = root / "source.pdf"
            source.write_bytes(data)
            prefix = root / "page"
            converted = subprocess.run(
                [pdftoppm, "-f", "1", "-l", "10", "-r", "200", "-png", str(source), str(prefix)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
                check=False,
            )
            if converted.returncode != 0:
                return ""
            chunks: list[str] = []
            for image in sorted(root.glob("page*.png")):
                ocr = subprocess.run(
                    [tesseract, str(image), "stdout", "-l", "chi_sim+eng", "--psm", "3"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=60,
                    check=False,
                )
                text = ocr.stdout.decode("utf-8", errors="replace").strip()
                if text:
                    chunks.append(text)
            ocr_text = "\n".join(chunks).strip()
            if ocr_text:
                return ocr_text
    except (OSError, subprocess.SubprocessError):
        pass
    return direct_text


def _pdf_text(data: bytes) -> str:
    external = _pdf_text_with_external_tools(data)
    if external:
        return external

    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, flags=re.S):
        raw = match.group(1)
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        for item in re.finditer(rb"\((?:[^()\\]|\\.)*\)\s*Tj", raw):
            chunks.append(_pdf_unescape(item.group(0)[1 : item.group(0).rfind(b")")]))
        for array in re.finditer(rb"\[(.*?)\]\s*TJ", raw, flags=re.S):
            for item in re.finditer(rb"\((?:[^()\\]|\\.)*\)", array.group(1)):
                chunks.append(_pdf_unescape(item.group(0)[1:-1]))
    return "\n".join(part for part in chunks if part).strip()
def _image_meta(data: bytes, ext: str) -> dict:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return {"format": "png", "width": width, "height": height}
    if data.startswith(b"\xff\xd8"):
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                height, width = struct.unpack(">HH", data[index + 5 : index + 9])
                return {"format": ext, "width": width, "height": height}
            if marker in (0xD8, 0xD9):
                index += 2
                continue
            length = struct.unpack(">H", data[index + 2 : index + 4])[0]
            index += 2 + length
    raise AttachmentParseError("图片文件损坏或格式与扩展名不符", "ATTACHMENT_CORRUPT")


def _image_ocr_text(data: bytes, ext: str) -> str:
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return ""
    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as handle:
        handle.write(data)
        source = handle.name
    try:
        completed = subprocess.run(
            [tesseract, source, "stdout", "-l", "chi_sim+eng", "--psm", "6"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
        if completed.returncode != 0:
            return ""
        return completed.stdout.decode("utf-8", errors="replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    finally:
        try:
            Path(source).unlink(missing_ok=True)
        except OSError:
            pass


def _parse_attachment_bytes(ext: str, data: bytes) -> dict:
    if ext in TEXT_TYPES:
        text = _decode_text(data)
        return {"parse_status": "parsed" if text.strip() else "no_text", "text": text, "meta": {}}
    if ext == "docx":
        if not data.startswith(b"PK\x03\x04"):
            raise AttachmentParseError("文件内容不是 .docx（缺少 ZIP 头）", "ATTACHMENT_TYPE_MISMATCH")
        text = _docx_text(data)
        return {"parse_status": "parsed" if text else "no_text", "text": text, "meta": {}}
    if ext == "pdf":
        if not data.startswith(b"%PDF"):
            raise AttachmentParseError("文件内容不是 PDF（缺少 %PDF 头）", "ATTACHMENT_TYPE_MISMATCH")
        text = _pdf_text(data)
        return {
            "parse_status": "parsed" if text else "no_text",
            "text": text,
            "meta": {"pages_detected": data.count(b"/Type /Page") or data.count(b"/Type/Page")},
        }
    if ext in IMAGE_TYPES:
        meta = _image_meta(data, ext)
        text = _image_ocr_text(data, ext)
        if text:
            return {
                "parse_status": "parsed",
                "text": text,
                "meta": {**meta, "ocr": True},
            }
        note = f"[图片附件] {meta['format'].upper()} {meta['width']}×{meta['height']}，未配置 OCR 或未识别出文字，请补充文字。"
        return {
            "parse_status": "metadata_only",
            "text": note,
            "meta": {**meta, "ocr": False},
        }
    raise AttachmentParseError(f"暂不支持 .{ext}", "ATTACHMENT_UNSUPPORTED")


def handle_attachment_parse(body: dict) -> tuple[int, dict]:
    filename = str(body.get("filename") or "").strip()
    if not filename:
        raise ContractError("缺少 filename", "$.filename")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ATTACHMENT_LIMITS:
        return 415, {
            "error": {
                "code": "ATTACHMENT_UNSUPPORTED",
                "message": f"暂不支持 .{ext or '未知'} 文件；当前支持 {', '.join(ATTACHMENT_TYPES)}",
                "supported": list(ATTACHMENT_TYPES),
            }
        }

    if body.get("content_base64") is not None:
        encoded = body.get("content_base64")
        if not isinstance(encoded, str) or not encoded.strip():
            raise ContractError("content_base64 必须是非空字符串", "$.content_base64")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return 400, {"error": {"code": "ATTACHMENT_ENCODING", "message": "附件 base64 编码不合法"}}
    else:
        content = body.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ContractError("缺少 content 或 content_base64", "$.content")
        if ext not in TEXT_TYPES:
            return 400, {
                "error": {
                    "code": "ATTACHMENT_BINARY_REQUIRED",
                    "message": f".{ext} 是二进制文件，请用 content_base64 上传",
                }
            }
        data = content.encode("utf-8")

    limit = ATTACHMENT_LIMITS[ext]
    if len(data) > limit:
        return 413, {
            "error": {
                "code": "ATTACHMENT_TOO_LARGE",
                "message": f".{ext} 文件不能超过 {limit // 1024} KB",
                "maxBytes": limit,
            }
        }

    try:
        parsed = _parse_attachment_bytes(ext, data)
    except AttachmentParseError as exc:
        return 422, {"error": {"code": exc.code, "message": exc.message}}

    text = parsed["text"]
    ocr_required = parsed["parse_status"] in ("metadata_only", "no_text")
    extracted = extract_candidates(
        "" if ocr_required else text,
        filename,
        document_date=body.get("document_date") if isinstance(body.get("document_date"), str) else None,
    )
    return 200, {
        "supported": True,
        "filename": filename,
        "type": ext,
        "size": len(data),
        "parse_status": parsed["parse_status"],
        "chars": len(text),
        "text": text,
        "preview": text[:200],
        "meta": parsed["meta"],
        "document_type": extracted["document_type"],
        "candidates": extracted["candidates"],
        "ocr_required": ocr_required,
        "message": (
            "解析完成，已生成候选任务，确认后才会写入"
            if extracted["candidates"]
            else "没有提取到可靠文字。文件可能是扫描件、加密 PDF、低清图片或字体无法解析；请上传可复制文字的 PDF，或把关键内容粘贴到输入框。"
            if ocr_required
            else "解析完成，未识别到明确任务"
        ),
        "note": "候选任务不会自动排程或写入日历；请走 /api/chat 澄清后确认",
    }


def service_capabilities() -> dict:
    """前端/工具一次定死的能力声明；字段增删必须同步 docs/05。"""
    return {
        "version": "1.0",
        "week": {**week_context(), "timezone": "Asia/Shanghai"},
        "attachments": attachment_capability(),
        "chat": {
            "enabled": True,
            "session": True,
            "clarifyBeforeCreate": True,
            "types": list(PROPOSAL_TYPES),
            "confirmation": True,
        },
        "plan": {
            "regenerate": True,
            "reschedule": True,
            "commit": True,
            "planStale": True,
            "proposalVersion": True,
        },
        "tasks": {"create": True, "update": True, "delete": True, "merge": True},
        "errorCodes": [
            "NEED_CLARIFICATION",
            "TASK_EXPIRED",
            "SCHEDULE_CONFLICT",
            "PLAN_STALE",
            "PROPOSAL_ALREADY_CONFIRMED",
            "PROPOSAL_EXPIRED",
            "PROPOSAL_VERSION_CONFLICT",
        ],
    }


# ---------------------------------------------------------------- 重新排程 / 合并


def _week_payload(week: str | None) -> dict:
    calendar = store.get_calendar(week)
    tasks = [
        {
            "task_id": task["task_id"],
            "title": task["title"],
            "deadline": task.get("deadline"),
            "priority": task.get("priority", "medium"),
            "estimated_minutes": task["estimated_minutes"],
            "constraint_type": task.get("constraint_type", "hard"),
            "dependencies": task.get("dependencies", []),
            "assumed": task.get("assumed", False),
        }
        for task in calendar["tasks"]
    ]
    events = [
        {
            "event_id": event["event_id"],
            "title": event["title"],
            "date": event["date"],
            "start_time": event["start_time"],
            "end_time": event["end_time"],
            "recurrence": event.get("recurrence", "none"),
        }
        for event in calendar["events"]
    ]
    return {
        "week_start": calendar["week_start"],
        "tasks": tasks,
        "calendar_events": events,
    }


def handle_plan_regenerate(body: dict) -> tuple[int, dict]:
    week = body.get("week_start") if isinstance(body.get("week_start"), str) else None
    payload = _week_payload(week)
    if week is None:
        payload.pop("week_start", None)  # 让排程器按真实当天所在周解析
    if body.get("daily_load_limit_minutes") is not None:
        payload["daily_load_limit_minutes"] = body["daily_load_limit_minutes"]
    response = local_plan(payload)
    response["generated"] = True
    return 200, response


def handle_plan_reschedule(body: dict) -> tuple[int, dict]:
    week = body.get("week_start") if isinstance(body.get("week_start"), str) else None
    payload = _week_payload(week)
    if week is None:
        payload.pop("week_start", None)
    if body.get("daily_load_limit_minutes") is not None:
        payload["daily_load_limit_minutes"] = body["daily_load_limit_minutes"]
    response = local_plan(payload)
    current = body.get("current_draft")
    if current is None:
        committed = store.get_plan(response["week_start"])
        current = committed["plan"]["blocks"] if committed.get("plan") else []
    response["changes"] = _diff_blocks(current or [], response.get("schedule_draft", []))
    return 200, response


def _diff_blocks(old: list[dict], new: list[dict]) -> dict:
    def key(block: dict) -> tuple:
        return (block.get("task_id"), block.get("date"), block.get("start_time"))

    old_keys = {key(block) for block in old}
    new_keys = {key(block) for block in new}
    return {
        "added": len(new_keys - old_keys),
        "removed": len(old_keys - new_keys),
        "unchanged": len(old_keys & new_keys),
        "moved": len({task for task, _, _ in old_keys ^ new_keys}),
    }


def handle_tasks_merge(body: dict) -> tuple[int, dict]:
    ids = body.get("task_ids")
    if not isinstance(ids, list) or len(ids) < 2:
        raise ContractError("task_ids 至少包含两个任务", "$.task_ids")
    week = body.get("week_start") if isinstance(body.get("week_start"), str) else None
    result = store.merge_tasks(week, [str(x) for x in ids], body.get("title"))
    payload = _week_payload(week)
    plan = store.get_plan(payload["week_start"])
    validation = None
    if plan.get("plan"):
        validation = validate_contract(
            {
                "week_start": payload["week_start"],
                "tasks": payload["tasks"],
                "calendar_events": payload["calendar_events"],
                "schedule_draft": plan["plan"]["blocks"],
            }
        )
    return 200, {**result, "revalidation": validation}


# ---------------------------------------------------------------- 日历 / 计划提交

WEEK_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _week_from(query: dict) -> str | None:
    values = query.get("week_start") or []
    week = values[0] if values else ""
    if not week:
        return None  # 缺省：按真实当天所在周
    if not WEEK_RE.match(week):
        raise ContractError("week_start 必须是 YYYY-MM-DD", "$.week_start")
    return week


def _session_from(query: dict) -> str | None:
    values = query.get("session_id") or []
    session_id = values[0] if values else ""
    return session_id or None


def handle_calendar_get(query: dict) -> tuple[int, dict]:
    return 200, store.get_calendar(_week_from(query), _session_from(query))


def handle_event_create(body: dict) -> tuple[int, dict]:
    week = body.get("week_start")
    if week is not None and (not isinstance(week, str) or not WEEK_RE.match(week)):
        raise ContractError("week_start 必须是 YYYY-MM-DD 或省略", "$.week_start")
    payload = {k: v for k, v in body.items() if k != "week_start"}
    return 201, {"event": store.add_event(week, payload)}


def handle_event_delete(path: str, query: dict) -> tuple[int, dict]:
    event_id = path.rsplit("/", 1)[-1]
    if not event_id:
        raise ContractError("缺少 event_id", "$.event_id")
    store.delete_event(_week_from(query), event_id)
    return 200, {"deleted": True, "event_id": event_id}


def handle_task_create(body: dict) -> tuple[int, dict]:
    week = body.get("week_start")
    if week is not None and (not isinstance(week, str) or not WEEK_RE.match(week)):
        raise ContractError("week_start 必须是 YYYY-MM-DD 或省略", "$.week_start")
    payload = {k: v for k, v in body.items() if k != "week_start"}
    return 201, {"task": store.add_task(week, payload)}


def handle_tasks_get(query: dict) -> tuple[int, dict]:
    calendar = store.get_calendar(_week_from(query), _session_from(query))
    return 200, {
        "week_start": calendar["week_start"],
        "week_start_source": calendar["week_start_source"],
        "tasks": calendar["tasks"],
        "plan_stale": calendar["plan_stale"],
        "planStale": calendar["planStale"],
    }


def handle_task_complete(path: str, query: dict) -> tuple[int, dict]:
    parts = [part for part in path.split("/") if part]
    if not parts or parts[-1] != "complete" or len(parts) < 2:
        raise ContractError("完成接口路径应为 /api/tasks/{task_id}/complete", "$.task_id")
    task_id = parts[-2]
    week = _week_from(query)
    task = store.update_task(week, task_id, {"status": "done"})
    plan = store.get_plan(week, _session_from(query))
    return 200, {
        "task": task,
        "completed": True,
        "plan_stale": plan["plan_stale"],
    }


def handle_task_update(path: str, query: dict, body: dict) -> tuple[int, dict]:
    task_id = path.rsplit("/", 1)[-1]
    if not task_id:
        raise ContractError("缺少 task_id", "$.task_id")
    return 200, {"task": store.update_task(_week_from(query), task_id, body)}


def handle_task_delete(path: str, query: dict) -> tuple[int, dict]:
    session_id = (query.get("session_id") or [""])[0]
    if not session_id:
        raise ContractError("session_id 必填", "$.session_id")
    task_id = path.rsplit("/", 1)[-1]
    if not task_id:
        raise ContractError("缺少 task_id", "$.task_id")
    confirmed = str((query.get("confirmed") or ["false"])[0]).lower() in ("1", "true", "yes")
    values = query.get("plan_version") or []
    version = int(values[0]) if values and values[0] else None
    week = _week_from(query)
    result = store.delete_task_scoped(
        week, session_id, task_id, confirmed=confirmed, expected_version=version
    )
    _sync_session_task(session_id, week, task_id)
    return 200, result


def handle_plan_get(query: dict) -> tuple[int, dict]:
    return 200, store.get_plan(_week_from(query), _session_from(query))


def handle_plan_commit(body: dict) -> tuple[int, dict]:
    week = body.get("week_start")
    if week is not None and (not isinstance(week, str) or not WEEK_RE.match(week)):
        raise ContractError("week_start 必须是 YYYY-MM-DD 或省略", "$.week_start")
    blocks = body.get("schedule_draft")
    if not isinstance(blocks, list) or not blocks:
        raise ContractError("schedule_draft 必须是非空数组", "$.schedule_draft")

    calendar = store.get_calendar(week)
    tasks = body.get("tasks") or calendar["tasks"]
    events = body.get("calendar_events") or calendar["events"]

    known_tasks = {str(t.get("task_id")) for t in tasks}
    unknown = sorted({str(b.get("task_id")) for b in blocks if str(b.get("task_id")) not in known_tasks})
    if unknown:
        raise ContractError(f"计划块引用了未登记的任务：{', '.join(unknown)}", "$.schedule_draft")

    context = {
        "week_start": week,
        "tasks": tasks,
        "calendar_events": events,
        "schedule_draft": blocks,
    }
    if body.get("daily_load_limit_minutes") is not None:
        context["daily_load_limit_minutes"] = body["daily_load_limit_minutes"]

    result = validate_contract(context)
    if not result["valid"]:
        return 422, {
            "error": {
                "code": "PLAN_INVALID",
                "message": "计划未通过校验，已拒绝提交",
                "details": result["errors"],
            }
        }

    plan_fingerprint = fingerprint(blocks)
    stored = store.commit_plan(week, blocks, result, plan_fingerprint)
    return 200, {
        "committed": True,
        "week_start": week,
        "plan_fingerprint": plan_fingerprint,
        "validation_result": {
            "status": "pass",
            "reason": "所有硬约束通过",
            "errors": [],
            "warnings": result["warnings"],
        },
        "plan": stored["plan"],
    }


def _block_from_dict(raw: dict):
    from .models import PlanBlock
    from .timeutil import parse_dt

    return PlanBlock(
        task_id=raw["taskId"],
        task_title=raw.get("taskTitle", raw["taskId"]),
        start=parse_dt(raw["start"]),
        end=parse_dt(raw["end"]),
        chunk_index=int(raw.get("chunkIndex", 1)),
        chunk_minutes=int(raw.get("chunkMinutes", 0)),
        reason=raw.get("reason", ""),
        evidence=raw.get("evidence", ""),
        confidence=raw.get("confidence", "medium"),
    )


SCHEMA_DOC = {
    "toolVersion": TOOL_VERSION,
    "schemaVersion": SCHEMA_VERSION,
    "endpoints": {
        "POST /v1/schedule": {
            "input": {
                "schemaVersion": "1.0.0（可选）",
                "constraints": {
                    "horizonStart": "2026-10-26T00:00:00+08:00（必填，建议周一零点）",
                    "horizonDays": 7,
                    "sleepStart": "23:30",
                    "sleepEnd": "07:30",
                    "workWindowStart": "08:00",
                    "workWindowEnd": "23:00",
                    "dailyTaskLimitMinutes": 360,
                    "focusBlockMinutes": 90,
                    "bufferMinutes": 15,
                    "preferredFocusWindows": [["09:00", "11:30"]],
                    "noWorkDays": [],
                    "granularityMinutes": 15,
                },
                "events": [
                    {"id": "e_ml_class", "title": "机器学习课", "start": "2026-10-26T08:00:00+08:00",
                     "end": "2026-10-26T09:40:00+08:00", "recurrence": "weekly", "locked": True}
                ],
                "tasks": [
                    {"id": "t_report", "title": "人工智能实验报告", "deadline": "2026-10-30T18:00:00+08:00",
                     "estimateMinutes": 360, "priority": "high", "splittable": True,
                     "minChunkMinutes": 45, "dependsOn": [], "constraintLevel": "hard",
                     "estimateSource": "user", "sourceText": "周五前交实验报告"}
                ],
            },
            "output": {
                "blocks": "[{taskId, taskTitle, start, end, chunkIndex, chunkMinutes, reason, evidence, confidence}]",
                "unscheduled": "[{taskId, reasonCode, reason, placedMinutes, remainingMinutes, options}]",
                "issues": "[{code, severity, message, taskIds}]",
                "summary": "{blockCount, scheduledMinutes, unscheduledCount, errorCount, hardConstraintSatisfied, ...}",
            },
            "determinism": "相同输入返回相同 plan；requestFingerprint 与 planFingerprint 可用于比对。",
        },
        "POST /v1/validate": {"input": "tasks + events + constraints + blocks", "output": "{issues, summary}"},
        "POST /api/chat": {
            "purpose": "会话入口；返回 clarification / proposal / negotiation / confirmed 四种类型",
            "input": "{session_id?, text, week_start?}",
            "output": "{type, session_id, assistant_message, clarifying_questions, tasks_preview, schedule_draft, proposal_id?, version?, expires_at?, written}",
            "rules": [
                "clarification/proposal/negotiation 不写任务和计划",
                "proposal 带 proposal_id/version/expires_at，确认前可能过期",
                "只有 confirmed（/api/chat/confirm）会写入",
            ],
        },
        "POST /api/chat/confirm": {
            "input": "{session_id, proposal_id, version}",
            "output": "{type: confirmed, written: true, plan, tasks_preview}",
            "errors": [
                "NEED_CLARIFICATION",
                "TASK_EXPIRED",
                "SCHEDULE_CONFLICT",
                "PLAN_STALE",
                "PROPOSAL_ALREADY_CONFIRMED",
                "PROPOSAL_EXPIRED",
                "PROPOSAL_VERSION_CONFLICT",
            ],
        },
        "GET /api/capabilities": {
            "output": "{version, week, attachments, chat, plan, tasks, errorCodes}",
            "rule": "字段结构固定；前端据此决定附件入口和是否提示 plan_stale",
        },
        "POST /api/plan": {
            "purpose": "统一编排入口（前端只调这个），契约 v1 进、契约 v1 出",
            "input": "{tasks, calendar_events, schedule_draft?, daily_load_limit_minutes?, week_start?}",
            "output": "{assistant_message, clarifying_questions, tasks, schedule_draft, validation_result, need_confirmation, metrics}",
            "modes": {
                "local": "默认；契约 -> 适配层 -> 本地排程 -> 契约，不消耗 token",
                "proxy": "转发到 PLAN_UPSTREAM_URL（AgentArts 网关），需配置该环境变量",
            },
        },
        "POST /api/validate": {"input": "tasks + calendar_events + schedule_draft", "output": "{valid, errors, warnings, metrics}"},
        "POST /v1/knowledge/search": {
            "input": "{query, top_k?}",
            "output": "{found, query, results:[{source, snippet_id, heading, text, score}]}",
            "rule": "低于阈值时 found=false，不编造依据；需要 X-WeaveTime-Token",
        },
        "GET /api/calendar?week_start=YYYY-MM-DD": {"output": "{week_start, events, tasks, plan_committed}"},
        "POST /api/calendar/events": {"input": "{week_start, title, date, start_time, end_time}", "output": "{event}"},
        "DELETE /api/calendar/events/{event_id}?week_start=...": {"output": "{deleted}"},
        "POST /api/calendar/tasks": {"input": "{week_start, title, estimated_minutes, ...}", "output": "{task}"},
        "PATCH /api/calendar/tasks/{task_id}?week_start=...": {"input": "{status: pending|done}", "output": "{task}"},
        "GET /api/plan?week_start=YYYY-MM-DD": {"output": "{week_start, committed, plan}"},
        "POST /api/plan/commit": {
            "input": "{week_start, schedule_draft, tasks?, calendar_events?}",
            "output": "{committed, plan_fingerprint, validation_result, plan}",
            "rule": "计划未通过校验时返回 422，且不写入存储",
        },
    },
    "errorFormat": {"error": {"code": "SCHEMA_ERROR", "message": "字段级错误说明", "details": [{"path", "message"}]}},
}


class Handler(BaseHTTPRequestHandler):
    server_version = "WeaveTimeScheduler/1.0"
    protocol_version = "HTTP/1.1"

    # 静默默认访问日志，避免演示时刷屏；需要排查时设 WEAVETIME_ACCESS_LOG=1
    def log_message(self, fmt, *args):  # noqa: A003
        if os.environ.get("WEAVETIME_ACCESS_LOG") == "1":
            super().log_message(fmt, *args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-WeaveTime-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):  # noqa: N802
        self._send(204, {})

    # -- 公共工具 ------------------------------------------------------

    def _authorized(self) -> bool:
        """工具调用令牌校验。

        兼容两种写法，便于不同平台的工具配置：
        1. X-WeaveTime-Token: <token>
        2. Authorization: Bearer <token>
        未配置 WEAVETIME_TOOL_TOKEN 时不校验（仅限本地开发）。
        """
        if not TOOL_TOKEN:
            return True
        supplied = (self.headers.get("X-WeaveTime-Token") or "").strip()
        if not supplied:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                supplied = auth[7:].strip()
        return hmac.compare_digest(supplied, TOOL_TOKEN)

    def _parse(self):
        parsed = urlparse(self.path)
        return parsed.path.rstrip("/"), parse_qs(parsed.query)

    def _read_json(self, path: str):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send(400, {"error": {"code": "BAD_BODY", "message": "请求体为空或超过 512KB"}})
            return None
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": {"code": "BAD_JSON", "message": f"不是合法 JSON：{exc}"}})
            return None
        if not isinstance(body, dict):
            self._send(400, {"error": {"code": "BAD_JSON", "message": "顶层必须是 JSON 对象"}})
            return None
        return body

    def _fail(self, exc) -> None:
        if isinstance(exc, (ChatFlowError, SessionError)):
            self._send(
                exc.status,
                {
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "details": getattr(exc, "details", []),
                    }
                },
            )
        elif isinstance(exc, SchemaError):
            self._send(400, {"error": {"code": "SCHEMA_ERROR", "message": exc.message, "details": exc.details}})
        elif isinstance(exc, StoreError):
            self._send(exc.status, {"error": {"code": exc.code, "message": exc.message}})
        elif isinstance(exc, WeekRuleError):
            self._send(
                400,
                {
                    "error": {
                        "code": "CONTRACT_ERROR",
                        "message": exc.message,
                        "details": [{"path": exc.path, "message": exc.message}],
                    }
                },
            )
        elif isinstance(exc, ValueError) and not isinstance(exc, ContractError):
            self._send(400, {"error": {"code": "BAD_INPUT", "message": str(exc)}})
        elif isinstance(exc, ContractError):
            if exc.path.startswith("$.env") or exc.path.endswith("unreachable"):
                code = 503
            elif exc.path.startswith("$.upstream"):
                code = 502
            else:
                code = 400
            self._send(
                code,
                {
                    "error": {
                        "code": {
                            400: "CONTRACT_ERROR",
                            502: "UPSTREAM_BAD_RESPONSE",
                            503: "UPSTREAM_UNAVAILABLE",
                        }[code],
                        "message": exc.message,
                        "details": exc.details,
                    }
                },
            )
        else:
            self._send(500, {"error": {"code": "INTERNAL_ERROR", "message": str(exc)}})

    def do_GET(self):  # noqa: N802
        path, query = self._parse()
        if path in ("", "/healthz", "/v1/healthz"):
            self._send(
                200,
                {
                    "status": "ok",
                    "toolVersion": TOOL_VERSION,
                    "schemaVersion": SCHEMA_VERSION,
                    "planApi": current_mode(),
                    "week": week_context(),
                    "store": store.info(),
                    "sessions": sessions.info(),
                    "knowledge": knowledge_stats(),
                    "attachments": attachment_capability(),
                    "toolTokenEnabled": bool(TOOL_TOKEN),
                },
            )
            return
        if path == "/v1/schema":
            self._send(200, SCHEMA_DOC)
            return
        if path == "/api/capabilities":
            self._send(200, service_capabilities())
            return
        try:
            if path == "/api/calendar":
                status, payload = handle_calendar_get(query)
            elif path in ("/api/tasks", "/api/calendar/tasks"):
                status, payload = handle_tasks_get(query)
            elif path == "/api/sessions":
                status, payload = handle_sessions_get(query)
            elif path == "/api/plan":
                status, payload = handle_plan_get(query)
            else:
                self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})
                return
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return
        self._send(status, payload)

    def do_DELETE(self):  # noqa: N802
        path, query = self._parse()
        try:
            if path.startswith("/api/calendar/events/"):
                status, payload = handle_event_delete(path, query)
            elif path.startswith("/api/calendar/tasks/"):
                status, payload = handle_task_delete(path, query)
            elif path.startswith("/api/sessions/") and "/messages/" in path:
                status, payload = handle_message_delete(path, query)
            elif path.startswith("/api/sessions/"):
                status, payload = handle_session_delete(path, query)
            elif path.startswith("/api/tasks/"):
                status, payload = handle_task_delete_scoped(path, query)
            else:
                self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})
                return
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return
        self._send(status, payload)

    def do_PATCH(self):  # noqa: N802
        path, query = self._parse()
        body = self._read_json(path)
        if body is None:
            return
        try:
            if path.startswith("/api/calendar/tasks/"):
                status, payload = handle_task_update(path, query, body)
            elif path.startswith("/api/sessions/"):
                status, payload = handle_session_patch(path, body)
            else:
                self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})
                return
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return
        self._send(status, payload)

    def do_POST(self):  # noqa: N802
        path, query = self._parse()
        if path in ("/v1/schedule", "/v1/validate", "/v1/knowledge/search") and not self._authorized():
            # 必须把请求体读掉，否则 keep-alive 下残留数据会污染下一个请求
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > 0:
                self.rfile.read(length)
            self._send(401, {"error": {"code": "UNAUTHORIZED", "message": "缺少或错误的 X-WeaveTime-Token"}})
            return
        body = self._read_json(path)
        if body is None:
            return

        try:
            if path == "/v1/schedule":
                status, payload = handle_schedule(body)
            elif path == "/v1/validate":
                status, payload = handle_validate(body)
            elif path == "/api/plan":
                status, payload = handle_plan(body)
            elif path == "/api/validate":
                status, payload = handle_contract_validate(body)
            elif path == "/v1/knowledge/search":
                status, payload = handle_knowledge_search(body)
            elif path == "/api/calendar/events":
                status, payload = handle_event_create(body)
            elif path == "/api/calendar/tasks":
                status, payload = handle_task_create(body)
            elif path == "/api/plan/commit":
                status, payload = handle_plan_commit(body)
            elif path == "/api/plan/regenerate":
                status, payload = handle_plan_regenerate(body)
            elif path == "/api/plan/reschedule":
                status, payload = handle_plan_reschedule(body)
            elif path == "/api/calendar/tasks/merge":
                status, payload = handle_tasks_merge(body)
            elif path == "/api/chat":
                status, payload = handle_chat(body)
            elif path == "/api/chat/confirm":
                status, payload = handle_chat_confirm(body)
            elif path == "/api/chat/regenerate":
                status, payload = handle_chat_regenerate(body)
            elif path.endswith("/messages/last/edit") and path.startswith("/api/sessions/"):
                status, payload = handle_message_edit(path, body)
            elif path.startswith("/api/tasks/") and "/blocks/" in path and path.endswith("/delete"):
                status, payload = handle_block_delete(path, body)
            elif path.startswith("/api/tasks/") and path.endswith("/complete"):
                status, payload = handle_task_complete(path, query)
            elif path.startswith("/api/calendar/tasks/") and path.endswith("/complete"):
                status, payload = handle_task_complete(path, query)
            elif path == "/api/attachments/parse":
                status, payload = handle_attachment_parse(body)
            else:
                self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})
                return
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return

        self._send(status, payload)


def run(host: str | None = None, port: int | None = None) -> None:
    host = host or os.environ.get("WEAVETIME_HOST") or "127.0.0.1"
    port = port or int(os.environ.get("WEAVETIME_PORT") or os.environ.get("APP_PORT") or 8000)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"织时排程服务已启动：http://{host}:{port}")
    print(f"  健康检查  GET  http://{host}:{port}/healthz")
    print(f"  接口文档  GET  http://{host}:{port}/v1/schema")
    print(f"  统一入口  POST http://{host}:{port}/api/plan")
    print(f"  日历读取  GET  http://{host}:{port}/api/calendar?week_start=2026-11-02")
    print(f"  计划提交  POST http://{host}:{port}/api/plan/commit")
    print(f"  排程工具  POST http://{host}:{port}/v1/schedule")
    print("  公网令牌  " + ("已启用 X-WeaveTime-Token" if TOOL_TOKEN else "未配置（仅建议本地使用）"))
    print(f"  编排模式  {current_mode()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
