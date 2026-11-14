"""知识库检索测试：命中、引用字段、无依据拒答。"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from weavetime import service
from weavetime.knowledge import _metadata, search, stats
from weavetime.service import Handler


class TestKnowledgeSearch(unittest.TestCase):
    def test_stats_lists_three_sources(self):
        info = stats()
        self.assertGreaterEqual(info["chunk_count"], 3)
        self.assertEqual(info["source_count"], 3, info["sources"])
        names = [item["source"] for item in info["sources"]]
        self.assertEqual(sorted(names), sorted(["校历.md", "课程规则.md", "比赛规则.md"]))

    def test_sources_have_provenance(self):
        info = stats()
        self.assertTrue(info["all_verified"])
        by_name = {item["source"]: item for item in info["sources"]}
        self.assertTrue(by_name["校历.md"]["verified"])
        self.assertIn("snnu.edu.cn", by_name["校历.md"]["origin"])
        self.assertTrue(by_name["课程规则.md"]["verified"])
        self.assertTrue(by_name["比赛规则.md"]["verified"])
        for item in info["sources"]:
            self.assertTrue(item["origin"])
            self.assertTrue(item["updated_at"])

    def test_official_calendar_citation_is_verified(self):
        item = search("开学上课时间")["results"][0]
        self.assertTrue(item["verified"])
        self.assertIn("陕西师范大学", item["source_note"])

    def test_unverified_metadata_is_rejected(self):
        meta = _metadata("# 示例\n\n> 来源：示例数据（待替换）\n> 更新时间：2026-11-13\n> 状态：示例（未核验）\n")
        self.assertFalse(meta["verified"])
        meta = _metadata("# 官方\n\n> 来源：教务处\n> 更新时间：2026-11-13\n> 状态：官方\n> 核验人：李丹阳\n")
        self.assertTrue(meta["verified"])

    def test_calendar_hit(self):
        result = search("开学上课时间和考试周")
        self.assertTrue(result["found"])
        self.assertEqual(result["results"][0]["source"], "校历.md")
        self.assertTrue(result["results"][0]["snippet_id"].startswith("校历#"))

    def test_course_rule_hit(self):
        result = search("作业迟交怎么扣分")
        self.assertTrue(result["found"])
        self.assertEqual(result["results"][0]["source"], "课程规则.md")

    def test_contest_rule_hit(self):
        result = search("赛题2 任务要求")
        self.assertTrue(result["found"])
        sources = [item["source"] for item in result["results"]]
        self.assertIn("比赛规则.md", sources)
        self.assertTrue(result["results"][0]["verified"])

    def test_citation_fields(self):
        item = search("实验报告格式要求")["results"][0]
        for key in ("source", "snippet_id", "heading", "text", "score", "verified", "source_note", "updated_at"):
            self.assertIn(key, item)
        self.assertGreaterEqual(item["score"], 0.15)
        self.assertLessEqual(item["score"], 1.0)
        self.assertTrue(item["verified"])
        self.assertEqual(item["source"], "课程规则.md")

    def test_no_evidence_returns_not_found(self):
        result = search("量子纠缠与超导材料")
        self.assertFalse(result["found"])
        self.assertEqual(result["results"], [])
        self.assertIn("没有找到", result["reason"])

    def test_empty_query(self):
        self.assertFalse(search("")["found"])

    def test_top_k_respected(self):
        result = search("课程作业提交规则", top_k=1)
        self.assertLessEqual(len(result["results"]), 1)


class TestKnowledgeEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self._original = service.TOOL_TOKEN
        service.TOOL_TOKEN = "kb-token"

    def tearDown(self):
        service.TOOL_TOKEN = self._original

    def _post(self, body, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-WeaveTime-Token"] = token
        request = urllib.request.Request(
            f"{self.base}/v1/knowledge/search",
            data=json.dumps(body).encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def test_requires_token(self):
        status, payload = self._post({"query": "校历"})
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"]["code"], "UNAUTHORIZED")

    def test_search_with_token(self):
        status, payload = self._post({"query": "校历 期末考试"}, token="kb-token")
        self.assertEqual(status, 200)
        self.assertTrue(payload["found"])
        self.assertTrue(payload["results"])

    def test_missing_query(self):
        status, payload = self._post({}, token="kb-token")
        self.assertEqual(status, 400)
        self.assertIn("query", payload["error"]["message"])


if __name__ == "__main__":
    unittest.main()
