import hashlib
import unittest

from repooracle.oracle import Index, Oracle, eligible, tokens


def add(path, content):
    return {"op": "ADD", "path": path, "content": content}


def event(seq, *ops):
    return {"seq": seq, "commit_id": f"r{seq}", "ops": list(ops)}


class LegacyRegressions(unittest.TestCase):
    def test_rename_reindexes_destination_and_preserves_history(self):
        oracle = Oracle()
        oracle.commit(event(1, add("old.py", "def invoice():\n    pass\n")))
        oracle.commit(event(2, {"op": "RENAME", "path": "old.py", "new_path": "new.py"}))
        current = oracle.search("invoice")
        historical = oracle.search("invoice", 1)
        self.assertEqual([hit["path"] for hit in current["hits"]], ["new.py"])
        self.assertEqual([hit["path"] for hit in historical["hits"]], ["old.py"])
        self.assertNotEqual(current["hits"][0]["chunk_id"], historical["hits"][0]["chunk_id"])

    def test_removal_updates_document_frequencies_and_hash(self):
        index = Index()
        index.add_file("keep.py", "def shared():\n    pass\n")
        rebuilt_hash = index.hash()
        index.add_file("gone.py", "def shared():\n    return obsolete\n")
        index.remove_file("gone.py")
        self.assertEqual(index.df["shared"], 1)
        self.assertNotIn("obsolete", index.df)
        self.assertEqual(index.hash(), rebuilt_hash)

    def test_head_query_is_fresh_after_a_commit(self):
        oracle = Oracle()
        oracle.commit(event(1, add("old.py", "def invoice():\n    pass\n")))
        before = oracle.search("invoice")
        oracle.commit(event(2, {"op": "DELETE", "path": "old.py"}))
        after = oracle.search("invoice")
        self.assertEqual(before["status"], "ANSWER")
        self.assertEqual(after, {"status": "INSUFFICIENT_EVIDENCE", "seq": 2,
                                 "commit_id": "r2", "hits": []})

    def test_nested_excluded_directories(self):
        for directory in (".git", "node_modules", "secrets"):
            with self.subTest(directory=directory):
                self.assertFalse(eligible(f"config/{directory}/private.py"))

    def test_env_filename_prefix(self):
        self.assertFalse(eligible("config/.env.production.py"))

    def test_ascii_digit_runs_and_camel_case_boundaries(self):
        self.assertEqual(tokens("parseHTTPResponse utf8Decode 123 utf8 utf8"),
                         ["parsehttpresponse", "parse", "httpresponse", "utf8decode",
                          "utf8", "decode", "123", "utf8", "utf8"])

    def test_rank_fusion_starts_at_one(self):
        index = Index()
        index.add_file("invoice.py", "invoice")
        self.assertEqual(index.search("invoice", 1)[0]["score"], round(2 / 61, 6))

    def test_boolean_top_k_uses_default(self):
        oracle = Oracle()
        oracle.commit(event(1, *(add(f"invoice{i}.py", "invoice") for i in range(6))))
        self.assertEqual(len(oracle.search("invoice", top_k=True)["hits"]), 5)

    def test_crlf_is_normalized_once_even_after_rename(self):
        oracle = Oracle()
        oracle.commit(event(1, add("old.py", "def invoice():\r\r\n    pass\r\n")))
        oracle.commit(event(2, {"op": "RENAME", "path": "old.py", "new_path": "new.py"}))
        for seq, path in ((1, "old.py"), (2, "new.py")):
            with self.subTest(seq=seq):
                hashed = "\0".join((path, "1", "2", "def invoice():\r\n    pass"))
                hit = next(hit for hit in oracle.search("invoice", seq)["hits"] if hit["path"] == path)
                self.assertEqual(hit["chunk_id"], hashlib.sha1(hashed.encode("utf-8")).hexdigest()[:12])
