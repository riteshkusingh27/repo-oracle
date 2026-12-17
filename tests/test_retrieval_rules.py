import hashlib
import math
import unittest

from repooracle.oracle import Index, Oracle, chunk_file, eligible, embed, tokens


class RetrievalRuleTests(unittest.TestCase):
    def test_chunk_boundary_at_30_and_31_lines(self):
        exact = "def f():\n" + "    pass\n" * 29
        for text, expected in (
            (exact, [("f", 1, 30)]),
            (exact + "    return\n", [("f#0", 1, 30), ("f#1", 21, 31)]),
        ):
            with self.subTest(expected=expected):
                self.assertEqual([(c["symbol"], c["start"], c["end"])
                                  for c in chunk_file("example.py", text)], expected)

    def test_markers_are_anchored_and_markdown_uses_only_levels_one_to_three(self):
        chunks = chunk_file("docs.md", "\nintro\n\n# Top  \n    # indented\n#### level four\n\n### Third\n\n")
        self.assertEqual([(c["symbol"], c["start"], c["end"], c["text"]) for c in chunks], [
            ("<header>", 2, 2, "intro"),
            ("Top", 4, 6, "# Top  \n    # indented\n#### level four"),
            ("Third", 8, 8, "### Third"),
        ])
        code = chunk_file("a.js", "  function nested() {}\nfunction top() {}\nfunc _helper() {}")
        self.assertEqual([c["symbol"] for c in code], ["<header>", "top", "_helper"])

    def test_eligibility_is_case_sensitive_and_checks_segments_and_basename(self):
        for path in (".env/files/kept.py", "docs/secrets-backup/x.md", "docs/guide.md", "src/X.java",
                     "src/main.go", "web/app.js"):
            with self.subTest(path=path):
                self.assertTrue(eligible(path))
        for path in (".git/x.py", "nested/node_modules/x.js", "secrets/a/b.py", "nested/.env.dev.py",
                     "docs/readme.MD", "docs/readme.md.bak"):
            with self.subTest(path=path):
                self.assertFalse(eligible(path))

    def test_token_boundaries_are_ascii_and_preserve_repeat_emissions(self):
        self.assertEqual(tokens("caféΔWord_42Items A1B2 aAa HTTPResponse 007"),
                         ["caf", "word", "42items", "42", "items", "a1b2", "a1", "b2",
                          "aaa", "a", "aa", "httpresponse", "007"])
        self.assertEqual(tokens("goGo goGo"), ["gogo", "go", "go", "gogo", "go", "go"])

    def test_bm25_against_hand_calculated_corpus_statistics(self):
        index = Index()
        index.add_file("a.py", "alpha alpha")
        index.add_file("bb.py", "alpha beta beta beta")
        index.add_file("cc.py", "alphax")
        # N=3, df(alpha)=2, avgdl=13/3, idf=ln(1.6). The (tf, dl) pairs
        # in path order are (2, 4), (1, 6), and (0, 3).
        hits = {hit["path"]: hit["bm25"] for hit in index.search("alpha", 3)}
        self.assertEqual(hits["a.py"], 0.660546)
        self.assertEqual(hits["bb.py"], 0.406106)
        self.assertEqual(hits["cc.py"], 0.0)
        repeated = {hit["path"]: hit["bm25"] for hit in index.search("the alpha alpha", 3)}
        self.assertEqual({key: repeated[key] for key in ("a.py", "bb.py")},
                         {"a.py": 0.660546, "bb.py": 0.406106})

    def test_dense_similarity_against_independently_calculated_crc_buckets(self):
        # "aba aba" produces aba twice and one each of "ba ", "a a", " ab".
        # An independent CRC32 bitwise calculation gives these four buckets.
        vector = embed(" AbA \t\n ABA  ")
        self.assertEqual(len(vector), 128)
        self.assertEqual({i for i, value in enumerate(vector) if value}, {96, 105, 110, 114})
        for bucket, count in ((96, 1), (105, 1), (110, 2), (114, 1)):
            self.assertAlmostEqual(vector[bucket], count / math.sqrt(7), places=14)
        self.assertEqual(embed(" \t\n"), [0.0] * 128)
        self.assertEqual(embed("AB")[109], 1.0)

        index = Index()
        index.add_file("dense.py", " AbA \t\n ABA  ")
        self.assertEqual(index.search("ABA", 1)[0]["cosine"], 0.755929)

    def test_rrf_against_hand_calculated_overlapping_ranked_lists(self):
        index = Index()
        index.add_file("zz/abc.py", "zzzz")
        index.add_file("dense.py", "abcdef")
        index.add_file("both.py", "abc")
        # Lexical order is both, zz/abc, and dense order is both, dense.
        # The two single-list chunks tie at 1/62; the higher BM25 wins.
        hits = index.search("abc", 3)
        self.assertEqual([(h["path"], h["score"]) for h in hits], [
            ("both.py", 0.032787), ("zz/abc.py", 0.016129), ("dense.py", 0.016129),
        ])
        self.assertEqual([h["cosine"] for h in hits], [1.0, 0.0, 0.5])
        self.assertEqual(hits[2]["bm25"], 0.0)

    def test_candidate_cutoff_and_ties_use_path_then_start_line(self):
        index = Index()
        for i in reversed(range(11)):
            index.add_file(f"item{i:02}.py", "def same():\n    abc\ndef same():\n    abc")
        # Index.search exposes the candidate pool before the public top_k clamp.
        hits = index.search("abc", 25)
        self.assertEqual([(h["path"], h["start_line"]) for h in hits],
                         [(f"item{i:02}.py", start) for i in range(10) for start in (1, 3)])

    def test_abstention_on_empty_query_no_hits_and_below_half_coverage(self):
        oracle = Oracle()
        oracle.commit({"seq": 1, "commit_id": "coverage", "ops": [
            {"op": "ADD", "path": "example.py", "content": "alpha"},
        ]})
        self.assertEqual(oracle.search("alpha beta")["status"], "ANSWER")
        for question in ("the an is of", "999", "alpha beta gamma"):
            with self.subTest(question=question):
                self.assertEqual(oracle.search(question), {
                    "status": "INSUFFICIENT_EVIDENCE", "seq": 1,
                    "commit_id": "coverage", "hits": [],
                })

    def test_abstention_uses_first_hit_even_when_a_lower_hit_covers_the_query(self):
        oracle = Oracle()
        paths = {"a.py": "abc", "b.py": "def ghi"}
        paths.update({f"fill/{i}/def_ghi.py": "zzzz" for i in range(5)})
        oracle.commit({"seq": 1, "commit_id": "coverage", "ops": [
            {"op": "ADD", "path": path, "content": body} for path, body in paths.items()
        ]})
        question = "abc def ghi"
        candidates = oracle.idx[1].search(question, 5)
        self.assertEqual([(h["path"], h["_cov"]) for h in candidates[:2]],
                         [("a.py", 1 / 3), ("b.py", 2 / 3)])
        self.assertEqual(oracle.search(question)["status"], "INSUFFICIENT_EVIDENCE")

    def test_hash_matches_independently_serialized_snapshot(self):
        index = Index()
        index.add_file("b.py", "beta")
        index.add_file("a.py", "alpha")
        first = hashlib.sha1(b"a.py\x001\x001\x00alpha").hexdigest()[:12]
        second = hashlib.sha1(b"b.py\x001\x001\x00beta").hexdigest()[:12]
        canonical = ('{"chunks":[["a.py","<header>",1,1,"%s"],["b.py","<header>",1,1,"%s"]],'
                     '"df":{"a":1,"alpha":1,"b":1,"beta":1,"py":2},"n":2,"total_len":6}') % (first, second)
        self.assertEqual(index.hash(), hashlib.sha256(canonical.encode("utf-8")).hexdigest())
