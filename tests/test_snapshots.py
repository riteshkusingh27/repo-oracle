import random
import unittest

from repooracle.oracle import Index, Oracle, chunk_file


def commit(seq, *ops):
    return {"seq": seq, "commit_id": f"c{seq}", "ops": list(ops)}


def op(kind, path, **fields):
    return {"op": kind, "path": path, **fields}


def model_apply(previous, operations):
    files = previous.copy()
    for operation in operations:
        kind, path = operation["op"], operation["path"]
        exists = path in files
        if kind == "ADD" and not exists or kind == "MODIFY" and exists:
            files[path] = operation["content"].replace("\r\n", "\n")
        elif kind == "DELETE" and exists:
            del files[path]
        elif kind == "RENAME" and exists and operation["new_path"] not in files:
            files[operation["new_path"]] = files.pop(path)
        else:
            return previous, "REJECTED"
    return files, "APPLIED"


class SnapshotTests(unittest.TestCase):
    def test_disjoint_gaps_drain_in_sequence_and_malformed_event_consumes_nothing(self):
        oracle = Oracle()
        submissions = [
            (commit(5, op("DELETE", "latest.py")), "BUFFERED", 0),
            (commit(3, op("RENAME", "first.py", new_path="latest.py")), "BUFFERED", 0),
            (commit(1, op("ADD", "first.py", content="invoice")), "APPLIED", 1),
            (commit(2, op("MODIFY", "first.py")), "MALFORMED", 1),
            (commit(2, op("MODIFY", "first.py", content="updated invoice")), "APPLIED", 3),
            (commit(4), "APPLIED", 5),
        ]
        for delivery, status, head in submissions:
            with self.subTest(seq=delivery["seq"], status=status):
                self.assertEqual(oracle.commit(delivery), {"seq": delivery["seq"], "status": status, "head_seq": head})
                if head == 1:
                    self.assertEqual(oracle.index_hash(2), {"status": "UNKNOWN_COMMIT"})
                    self.assertEqual(oracle.index_hash("c3"), {"status": "NOT_YET_APPLIED"})
        self.assertEqual(oracle.search("invoice", 3)["hits"][0]["path"], "latest.py")
        self.assertEqual(oracle.search("invoice")["status"], "INSUFFICIENT_EVIDENCE")

    def test_first_wins_for_buffered_and_applied_conflicts(self):
        oracle = Oracle()
        first_delivery = commit(2, op("ADD", "a.py", content="first"), op("ADD", "b.py", content="second"))
        reordered_keys = {"ops": [dict(reversed(tuple(item.items()))) for item in first_delivery["ops"]],
                          "commit_id": "c2", "seq": 2}
        self.assertEqual(oracle.commit(first_delivery)["status"], "BUFFERED")
        self.assertEqual(oracle.commit(reordered_keys)["status"], "DUPLICATE")
        changed_order = {**first_delivery, "ops": list(reversed(first_delivery["ops"]))}
        self.assertEqual(oracle.commit(changed_order)["status"], "CONFLICT")
        self.assertEqual(oracle.commit({**first_delivery, "seq": 3})["status"], "CONFLICT")
        self.assertEqual(oracle.commit(commit(1))["head_seq"], 2)
        self.assertEqual(oracle.commit({**first_delivery, "commit_id": "other"})["status"], "CONFLICT")
        self.assertEqual(oracle.index_hash("other"), {"status": "UNKNOWN_COMMIT"})
        self.assertEqual(oracle.commit(commit(3))["status"], "APPLIED")

    def test_malformed_type_variants_do_not_reserve_sequence_or_id(self):
        oracle = Oracle()
        for invalid in (
            {**commit(1), "seq": True}, {**commit(1), "seq": 1.0}, {**commit(1), "seq": 0},
            {**commit(1), "commit_id": 7}, {**commit(1), "ops": {}},
            commit(1, op("RENAME", "a.py", new_path=None)), commit(1, op("DELETE", 8)),
        ):
            with self.subTest(event=invalid):
                self.assertEqual(oracle.commit(invalid)["status"], "MALFORMED")
                self.assertEqual(oracle.head, 0)
                self.assertEqual(oracle.index_hash("c1"), {"status": "UNKNOWN_COMMIT"})
        self.assertEqual(oracle.commit(commit(1))["status"], "APPLIED")

    def test_ops_observe_prior_ops_and_rollback_restores_files_and_scores(self):
        oracle = Oracle()
        oracle.commit(commit(1, op("ADD", "draft.md", content="# Draft\ninvoice"),
                             op("MODIFY", "draft.md", content="# Published\ninvoice"),
                             op("RENAME", "draft.md", new_path="guide.md")))
        before = oracle.search("invoice")
        before_hash = oracle.index_hash()["index_hash"]
        self.assertEqual(before["hits"][0]["symbol"], "Published")
        self.assertEqual(oracle.commit(commit(2, op("DELETE", "guide.md"),
                                              op("ADD", "temp.md", content="# Temp\ninvoice"),
                                              op("RENAME", "temp.md", new_path="temp.md")))["status"], "REJECTED")
        self.assertEqual(oracle.search("invoice"), {**before, "seq": 2, "commit_id": "c2"})
        self.assertEqual(oracle.search("invoice", "c1"), before)
        self.assertEqual(oracle.index_hash("c2")["index_hash"], before_hash)
        self.assertEqual(oracle.snap[2], {"guide.md": "# Published\ninvoice"})

    def test_chunk_windows_preserve_original_line_numbers(self):
        body = ["", "header", "", "def outer():"] + ["    line"] * 39 + ["", "def next():", "    pass", ""]
        chunks = chunk_file("window.py", "\n".join(body))
        self.assertEqual([(c["symbol"], c["start"], c["end"]) for c in chunks],
                         [("<header>", 2, 2), ("outer#0", 4, 33), ("outer#1", 24, 43), ("next", 45, 46)])
        self.assertEqual(chunk_file("blank.py", " \t\n\n"), [])

    def test_rejected_buffered_commit_reserves_id_and_rolls_back(self):
        oracle = Oracle()
        second = commit(2, op("RENAME", "old.py", new_path="new.py"), op("DELETE", "missing.py"))
        self.assertEqual(oracle.commit(second)["status"], "BUFFERED")
        self.assertEqual(oracle.commit(second)["status"], "DUPLICATE")
        self.assertEqual(oracle.commit({**second, "seq": 3})["status"], "CONFLICT")
        self.assertEqual(oracle.commit(commit(3, op("INVALID", "bad.py")))["status"], "MALFORMED")
        first = commit(1, op("ADD", "old.py", content="def invoice():\n    return 42\n"))
        self.assertEqual(oracle.commit(first), {"seq": 1, "status": "APPLIED", "head_seq": 2})
        self.assertEqual(oracle.commit(second)["status"], "DUPLICATE")
        self.assertEqual(oracle.index_hash("c2")["index_hash"], oracle.index_hash(1)["index_hash"])
        self.assertEqual(oracle.search("invoice", "c2")["hits"][0]["path"], "old.py")
        self.assertEqual(oracle.commit(commit(3))["status"], "APPLIED")

    def test_rank_ties_pool_and_clamp(self):
        oracle = Oracle()
        paths = [f"invoice_{i:02}.py" for i in range(25)]
        oracle.commit(commit(1, *(op("ADD", path, content="invoice") for path in reversed(paths))))
        hits = oracle.search("invoice", top_k=200)["hits"]
        self.assertEqual([hit["path"] for hit in hits], paths[:10])
        self.assertEqual([hit["rank"] for hit in hits], list(range(1, 11)))
        self.assertEqual(len(oracle.search("invoice", top_k=-1)["hits"]), 1)
        self.assertEqual(oracle.search("a the how")["status"], "INSUFFICIENT_EVIDENCE")

    def test_incremental_hash_matches_rebuild_after_shuffled_commit_sequences(self):
        paths = ("src/a.py", "src/b.js", "docs/notes.md", "nested/secrets/key.py", "config/.env.data.py", "text.txt")
        for seed in range(12):
            with self.subTest(seed=seed):
                randomizer = random.Random(seed)
                events = [commit(1, op("ADD", paths[0], content="def utf8Decode():\r\n    pass")),
                          commit(2, op("RENAME", paths[0], new_path=paths[3])),
                          commit(3, op("RENAME", paths[3], new_path=paths[2])),
                          commit(4, op("DELETE", paths[2]), op("DELETE", paths[1])),
                          commit(5, op("DELETE", paths[2]))]
                for seq in range(6, 41):
                    operations = []
                    for index in range(randomizer.randint(0, 4)):
                        kind = randomizer.choice(("ADD", "MODIFY", "DELETE", "RENAME"))
                        path = randomizer.choice(paths)
                        if kind in ("ADD", "MODIFY"):
                            fields = {"content": f"# Section {seq}\r\ndef fn{index}():\r\n    return {seq}"}
                        elif kind == "RENAME":
                            fields = {"new_path": randomizer.choice(paths)}
                        else:
                            fields = {}
                        operations.append(op(kind, path, **fields))
                    events.append(commit(seq, *operations))

                snapshots = [{}]
                statuses = {}
                for event in events:
                    files, status = model_apply(snapshots[-1], event["ops"])
                    snapshots.append(files)
                    statuses[event["seq"]] = status

                randomizer.shuffle(events)
                oracle = Oracle()
                self.assertEqual(oracle.index_hash(0)["index_hash"], Index().hash())
                expected_hashes = {}
                for event in events:
                    before = oracle.head
                    seq = event["seq"]
                    result = oracle.commit(event)
                    expected_status = statuses[seq] if seq == before + 1 else "BUFFERED"
                    self.assertEqual(result["status"], expected_status)
                    self.assertEqual(oracle.commit(event)["status"], "DUPLICATE")
                    for applied in range(before + 1, oracle.head + 1):
                        self.assertEqual(oracle.snap[applied], snapshots[applied])
                        rebuilt = Index()
                        for path, content in snapshots[applied].items():
                            rebuilt.add_file(path, content)
                        expected_hashes[applied] = rebuilt.hash()
                        self.assertEqual(oracle.index_hash(applied)["index_hash"], expected_hashes[applied])
                self.assertEqual(oracle.head, len(events))
                for seq, expected_hash in expected_hashes.items():
                    self.assertEqual(oracle.index_hash(f"c{seq}"), {"status": "OK", "seq": seq,
                                                                  "index_hash": expected_hash})
