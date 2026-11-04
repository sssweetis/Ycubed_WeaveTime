#!/usr/bin/env python3
"""Audit a submission directory or ZIP before uploading it.

Usage:
    python backend/tools/submission_audit.py --path private/submission-20261111.zip
    python backend/tools/submission_audit.py --path private/submission-20261111 --strict

The tool is standard-library only. It checks:
- unsafe archive paths;
- forbidden development/private files;
- files that are too large;
- common credential/private-key patterns in text files.

Office/PDF/image binaries are not scanned as text; otherwise a required phone number
inside a Word document would be a false positive. Phone numbers in plain text are
reported as warnings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

FORBIDDEN_PARTS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", "venv"}
FORBIDDEN_NAMES = {".env", ".npmrc", ".pypirc", "id_rsa", "id_ed25519"}
TEXT_EXTS = {
    ".txt", ".md", ".json", ".yaml", ".yml", ".py", ".ts", ".tsx", ".js", ".jsx",
    ".html", ".css", ".sh", ".ps1", ".env", ".example", ".log", ".ini", ".toml",
}
PLACEHOLDER_MARKERS = ("<", "YOUR", "PUT_", "EXAMPLE", "CHANGE_ME", "PLACEHOLDER", "TOKEN_HERE", "***")

SECRET_PATTERNS = [
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)Authorization\s*:\s*Bearer\s+[A-Za-z0-9._~+/=-]{18,}")),
    ("credential_assignment", re.compile(
        r"(?i)\b(?:AGENTARTS_AK|AGENTARTS_SK|HW_AK|HW_SK|ACCESS_KEY|SECRET_KEY|API_KEY|TOOL_TOKEN)\b"
        r"\s*[:=]\s*['\"]?([A-Za-z0-9_./+=-]{12,})"
    )),
]
PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")


def _parts(name: str) -> tuple[str, ...]:
    return tuple(p for p in PurePosixPath(name.replace("\\", "/")).parts if p not in ("", "."))


def _safe_name(name: str) -> bool:
    path = PurePosixPath(name.replace("\\", "/"))
    return not path.is_absolute() and ".." not in path.parts


def _is_forbidden_name(name: str) -> bool:
    if name in FORBIDDEN_NAMES:
        return True
    return name.startswith(".env.") and not name.endswith(".example")


def _scan_text(name: str, text: str, errors: list[str], warnings: list[str]) -> None:
    for label, pattern in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            value = match.group(1) if match.lastindex else match.group(0)
            if any(marker.lower() in value.lower() for marker in PLACEHOLDER_MARKERS):
                continue
            errors.append(f"secret pattern `{label}` in {name}")
            break
    if PHONE_PATTERN.search(text):
        warnings.append(f"possible phone number in text file {name}")


def _check_name(name: str, errors: list[str]) -> None:
    parts = _parts(name)
    if not _safe_name(name):
        errors.append(f"unsafe archive path: {name}")
    if any(part in FORBIDDEN_PARTS for part in parts):
        errors.append(f"forbidden directory/file: {name}")
    if parts and _is_forbidden_name(parts[-1]):
        errors.append(f"forbidden secret file: {name}")


def _audit_directory(path: Path, max_file_bytes: int, max_total_bytes: int):
    errors: list[str] = []
    warnings: list[str] = []
    total = 0
    count = 0
    for item in sorted(path.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(path).as_posix()
        _check_name(rel, errors)
        size = item.stat().st_size
        total += size
        count += 1
        if size > max_file_bytes:
            errors.append(f"file too large ({size} bytes): {rel}")
        if item.suffix.lower() in TEXT_EXTS and size <= 2 * 1024 * 1024:
            try:
                _scan_text(rel, item.read_text(encoding="utf-8", errors="replace"), errors, warnings)
            except OSError as exc:
                errors.append(f"cannot read {rel}: {exc}")
    if total > max_total_bytes:
        errors.append(f"archive contents too large: {total} bytes")
    return count, total, errors, warnings


def _audit_zip(path: Path, max_file_bytes: int, max_total_bytes: int):
    errors: list[str] = []
    warnings: list[str] = []
    total = 0
    count = 0
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                name = info.filename.replace("\\", "/")
                _check_name(name, errors)
                if info.is_dir():
                    continue
                count += 1
                total += info.file_size
                if info.file_size > max_file_bytes:
                    errors.append(f"file too large ({info.file_size} bytes): {name}")
                suffix = PurePosixPath(name).suffix.lower()
                if suffix in TEXT_EXTS and info.file_size <= 2 * 1024 * 1024:
                    try:
                        text = archive.read(info).decode("utf-8", errors="replace")
                        _scan_text(name, text, errors, warnings)
                    except (OSError, RuntimeError) as exc:
                        errors.append(f"cannot read {name}: {exc}")
    except zipfile.BadZipFile:
        errors.append(f"not a valid ZIP: {path}")
    if total > max_total_bytes:
        errors.append(f"archive contents too large: {total} bytes")
    return count, total, errors, warnings


def audit(path: Path, max_file_mb: int, max_total_mb: int):
    max_file_bytes = max_file_mb * 1024 * 1024
    max_total_bytes = max_total_mb * 1024 * 1024
    if path.is_dir():
        count, total, errors, warnings = _audit_directory(path, max_file_bytes, max_total_bytes)
    elif path.is_file() and path.suffix.lower() == ".zip":
        count, total, errors, warnings = _audit_zip(path, max_file_bytes, max_total_bytes)
    else:
        raise ValueError("path must be a directory or .zip file")
    return {
        "path": str(path),
        "files": count,
        "uncompressed_bytes": total,
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit WeaveTime submission folder/ZIP")
    parser.add_argument("--path", required=True, type=Path)
    parser.add_argument("--max-file-mb", type=int, default=50)
    parser.add_argument("--max-total-mb", type=int, default=1024)
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)
    try:
        result = audit(args.path, args.max_file_mb, args.max_total_mb)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    if args.strict and result["warnings"]:
        result["errors"].extend(result["warnings"])
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"submission audit: {result['path']}")
        print(f"files: {result['files']}, uncompressed: {result['uncompressed_bytes']} bytes")
        for item in result["errors"]:
            print(f"[ERROR] {item}")
        for item in result["warnings"]:
            print(f"[WARN] {item}")
        if not result["errors"]:
            print("[PASS] no blocking issue found")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
