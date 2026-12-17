import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from repooracle.oracle import Oracle  # noqa: E402


def commit(seq, *ops):
    return {"seq": seq, "commit_id": f"c{seq}", "ops": list(ops)}


def add(path, content):
    return {"op": "ADD", "path": path, "content": content}


PY = "def parse_invoice(value):\n    return value\n\ndef refund_payment(order):\n    return order\n"


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.o = Oracle()
        self.o.commit(commit(1, add("src/billing.py", PY), add("docs/guide.md", "# Guide\nHow to refund a payment.\n")))

    def test_search_finds_function(self):
        r = self.o.search("refund payment")
        self.assertEqual(r["status"], "ANSWER")
        self.assertIn("src/billing.py", [h["path"] for h in r["hits"]])

    def test_citation_range_is_inside_file(self):
        h = self.o.search("parse invoice")["hits"][0]
        self.assertTrue(1 <= h["start_line"] <= h["end_line"] <= 5)

    def test_unrelated_question_abstains(self):
        self.assertEqual(self.o.search("kubernetes helm chart")["status"], "INSUFFICIENT_EVIDENCE")

    def test_out_of_order_commit_is_buffered(self):
        self.assertEqual(self.o.commit(commit(3, add("c.py", "def c():\n    pass\n")))["status"], "BUFFERED")
        self.assertEqual(self.o.head, 1)
        self.o.commit(commit(2, add("b.py", "def b():\n    pass\n")))
        self.assertEqual(self.o.head, 3)

    def test_duplicate_commit(self):
        self.assertEqual(self.o.commit(commit(1, add("src/billing.py", PY), add("docs/guide.md", "# Guide\nHow to refund a payment.\n")))["status"], "DUPLICATE")

    def test_dotenv_is_not_indexed(self):
        self.o.commit(commit(2, add(".env", "API_SECRET_KEY=abc\n")))
        self.assertEqual(self.o.search("api secret key")["status"], "INSUFFICIENT_EVIDENCE")

    def test_unknown_commit(self):
        self.assertEqual(self.o.search("refund", as_of="nope")["status"], "UNKNOWN_COMMIT")

    def test_delete_removes_file_from_results(self):
        self.o.commit(commit(2, {"op": "DELETE", "path": "src/billing.py"}))
        r = self.o.search("refund payment")
        self.assertTrue(all(h["path"] != "src/billing.py" for h in r["hits"]))


if __name__ == "__main__":
    unittest.main()
