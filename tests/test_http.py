import json
import unittest
from threading import Thread
from urllib.error import HTTPError
from unittest.mock import patch

from repooracle.http_service import OracleHandler, OracleServer
from scripts.replay import SAMPLE_DIR, assert_matches, replay, request


class HttpTests(unittest.TestCase):
    def setUp(self):
        log_patch = patch.object(OracleHandler, "log_message")
        log_patch.start()
        self.addCleanup(log_patch.stop)
        self.server = OracleServer(("127.0.0.1", 0))
        self.worker = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05})
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def test_sample_replay(self):
        sample = json.loads((SAMPLE_DIR / "scenarios" / "repo_story.json").read_text(encoding="utf-8"))
        expected = json.loads((SAMPLE_DIR / "sample_expected.json").read_text(encoding="utf-8"))
        references = dict(zip(expected["steps"], expected["results"], strict=True))
        # Associate each search with the file snapshot at the moment it ran.
        for index, (step, response) in enumerate(zip(sample["script"], replay(self.url, sample["script"]), strict=True)):
            with self.subTest(step=index + 1):
                if index in references:
                    assert_matches(response, references[index], f"step {index + 1}")
                if step["op"] == "search" and response["status"] == "ANSWER":
                    for hit in response["hits"]:
                        files = self.server.oracle.snap[response["seq"]]
                        lines = files[hit["path"]].split("\n")
                        if lines[-1] == "":
                            lines.pop()
                        self.assertTrue(1 <= hit["start_line"] <= hit["end_line"] <= len(lines), hit)
                if index == 36:
                    self.assertEqual(response["seq"], 6)
                    self.assertNotIn("src/never.py", self.server.oracle.snap[6])
                if index in (39, 40):
                    self.assertEqual(response, {"status": "UNKNOWN_COMMIT", "hits": []})
                if index == 42:
                    before_rejection = response["index_hash"]
                if index == 43:
                    self.assertEqual(response["index_hash"], before_rejection)
                if index == 44:
                    self.assertEqual(response, [{"seq": 8, "status": "MALFORMED", "head_seq": 6},
                                                {"seq": "9", "status": "MALFORMED", "head_seq": 6}])
                if index == 46:
                    self.assertEqual(response, {"head_seq": 7, "head_commit_id": "c0772"})
                if index == 53:
                    self.assertEqual(response["commit_id"], "c0626")
                if index == 54:
                    self.assertNotEqual(response["index_hash"], before_rejection)

    def test_empty_selectors_and_single_event(self):
        self.assertEqual(request(self.url, "/v1/head"), {"head_seq": 0, "head_commit_id": None})
        self.assertEqual(request(self.url, "/v1/search", {"question": "invoice"}),
                         {"status": "INSUFFICIENT_EVIDENCE", "seq": 0, "commit_id": None, "hits": []})
        event = {"seq": 2, "commit_id": "id+2", "ops": []}
        self.assertEqual(request(self.url, "/v1/commits", event),
                         [{"seq": 2, "status": "BUFFERED", "head_seq": 0}])
        self.assertEqual(request(self.url, "/v1/index-hash?as_of=id%2B2"), {"status": "NOT_YET_APPLIED"})
        self.assertEqual(request(self.url, "/v1/index-hash?as_of=2"), {"status": "NOT_YET_APPLIED"})
        self.assertEqual(request(self.url, "/v1/index-hash?as_of=3"), {"status": "UNKNOWN_COMMIT"})
        self.assertEqual(request(self.url, "/v1/search", {"question": "invoice", "as_of": True}),
                         {"status": "UNKNOWN_COMMIT", "hits": []})
        self.assertEqual(request(self.url, "/v1/commits", {"seq": 1, "commit_id": "0", "ops": []}),
                         [{"seq": 1, "status": "APPLIED", "head_seq": 2}])
        self.assertEqual(request(self.url, "/v1/index-hash?as_of=0")["seq"], 0)
        self.assertEqual(request(self.url, "/v1/search", {"question": "invoice", "as_of": "0"})["seq"], 1)

    def test_malformed_requests_and_missing_route(self):
        for endpoint, payload, status in (("/v1/search", {}, 400), ("/missing", {}, 404)):
            with self.subTest(endpoint=endpoint), self.assertRaises(HTTPError) as raised:
                request(self.url, endpoint, payload)
            self.assertEqual(raised.exception.code, status)
