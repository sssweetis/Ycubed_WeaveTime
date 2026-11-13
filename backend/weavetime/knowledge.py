"""最小知识库：Markdown 语料 + 关键词检索 + 可追溯引用。

设计目标（MVP）：
- 只依赖标准库，不引入向量库；
- 每条结果都带 `source`（文件名）与 `snippet_id`（片段号），前端"查看依据"可直接展示；
- 低于阈值时明确返回"没有依据"，不编造。

检索算法：
1. 按二级标题/段落切块，块内保留原文；
2. 查询切成中文二元组 + 英文/数字词；
3. 得分 = 命中词占比 + 标题命中加成；
4. 低于阈值视为无依据。
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
DEFAULT_THRESHOLD = 0.15
DEFAULT_TOP_K = 3

_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"[A-Za-z0-9_]+")
_META = re.compile(r"^>\s*(来源|更新时间|状态|核验人)\s*[:：]\s*(.+?)\s*$", re.MULTILINE)
_VERIFIED_STATUS = {"官方", "已核验", "已核对"}


def _metadata(text: str) -> dict:
    """解析文件头的来源/更新时间/状态；缺一项就视为未核验。"""
    meta = {key: "" for key in ("来源", "更新时间", "状态", "核验人")}
    for match in _META.finditer(text[:2000]):
        meta[match.group(1)] = match.group(2).strip()
    origin = meta["来源"]
    verified = (
        meta["状态"] in _VERIFIED_STATUS
        and bool(meta["更新时间"])
        and "示例" not in origin
        and "待替换" not in origin
        and "未核验" not in meta["状态"]
    )
    return {
        "origin": origin or "未标注来源",
        "updated_at": meta["更新时间"] or "",
        "status": meta["状态"] or "未标注状态",
        "verified_by": meta["核验人"] or "",
        "verified": verified,
    }

# 高频虚词/通用词，避免"材料""时间"这类词单独命中造成假阳性
_STOP_TOKENS = {
    "材料", "提交", "时间", "规则", "要求", "怎么", "什么", "可以", "需要",
    "进行", "以及", "或者", "如果", "我们", "他们", "这个", "那个", "如何",
}


def _tokens(text: str) -> set[str]:
    tokens: set[str] = set(_WORD.findall(text.lower()))
    cjk = _CJK.findall(text)
    for index in range(len(cjk) - 1):
        tokens.add(cjk[index] + cjk[index + 1])
    if len(cjk) == 1:
        tokens.add(cjk[0])
    return tokens - _STOP_TOKENS


def _chunks() -> list[dict]:
    """把 knowledge/*.md 切成带编号的片段（懒加载 + 缓存）。"""
    result: list[dict] = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue  # 目录说明不是语料
        text = path.read_text(encoding="utf-8")
        meta = _metadata(text)
        title = path.stem
        sections = re.split(r"\n(?=##\s)", text)
        for index, section in enumerate(sections):
            section = section.strip()
            if not section or section.startswith("# ") and "\n" not in section:
                continue
            heading = ""
            match = re.match(r"##\s+(.+)", section)
            if match:
                heading = match.group(1).strip()
            body = re.sub(r"^##\s+.+\n?", "", section).strip()
            if not body:
                continue
            result.append(
                {
                    "source": path.name,
                    "title": title,
                    "snippet_id": f"{path.stem}#{index:02d}",
                    "heading": heading,
                    "text": body,
                    "tokens": _tokens(f"{title} {heading} {body}"),
                    **meta,
                }
            )
    return result


@lru_cache(maxsize=1)
def _index() -> tuple[list[dict], float]:
    chunks = _chunks()
    if not chunks:
        return [], 1.0
    doc_freq: dict[str, int] = {}
    for chunk in chunks:
        for token in chunk["tokens"]:
            doc_freq[token] = doc_freq.get(token, 0) + 1
    total = len(chunks)
    for chunk in chunks:
        chunk["idf"] = {token: math.log((total + 1) / (doc_freq[token] + 1)) + 1 for token in chunk["tokens"]}
    return chunks, float(total)


def search(query: str, top_k: int = DEFAULT_TOP_K, threshold: float = DEFAULT_THRESHOLD) -> dict:
    """返回 {found, query, results[]}；无依据时 found=false 且 results 为空。"""
    query = (query or "").strip()
    if not query:
        return {"found": False, "query": query, "reason": "查询为空", "results": []}

    chunks, _ = _index()
    query_tokens = _tokens(query)
    if not query_tokens or not chunks:
        return {"found": False, "query": query, "reason": "知识库为空或查询无法分词", "results": []}

    scored: list[dict] = []
    for chunk in chunks:
        idf = chunk.get("idf", {})
        hits = query_tokens & chunk["tokens"]
        if not hits:
            continue
        # 查询较长时至少命中两个词，避免单个通用词造成误召回
        if len(query_tokens) >= 4 and len(hits) < 2:
            continue
        weight = sum(idf.get(token, 1.0) for token in hits)
        total_weight = sum(idf.get(token, 1.0) for token in query_tokens)
        score = weight / total_weight if total_weight else 0.0
        if chunk["heading"] and any(token in chunk["heading"] for token in query_tokens):
            score += 0.1
        if score >= threshold:
            scored.append(
                {
                    "source": chunk["source"],
                    "snippet_id": chunk["snippet_id"],
                    "heading": chunk["heading"],
                    "text": chunk["text"],
                    "score": round(min(score, 1.0), 3),
                    "verified": chunk["verified"],
                    "source_note": chunk["origin"],
                    "updated_at": chunk["updated_at"],
                }
            )

    scored.sort(key=lambda item: (-item["score"], item["snippet_id"]))
    results = scored[: max(1, top_k)]
    if not results:
        return {
            "found": False,
            "query": query,
            "reason": "知识库中没有找到足够相关的依据",
            "results": [],
        }
    return {"found": True, "query": query, "results": results}


def stats() -> dict:
    chunks, _ = _index()
    sources = {}
    for chunk in chunks:
        item = sources.setdefault(
            chunk["source"],
            {
                "source": chunk["source"],
                "origin": chunk["origin"],
                "updated_at": chunk["updated_at"],
                "status": chunk["status"],
                "verified": chunk["verified"],
                "chunks": 0,
            },
        )
        item["chunks"] += 1
    ordered = [sources[name] for name in sorted(sources)]
    return {
        "chunk_count": len(chunks),
        "source_count": len(ordered),
        "sources": ordered,
        "all_verified": all(item["verified"] for item in ordered) if ordered else False,
        "threshold": DEFAULT_THRESHOLD,
    }
