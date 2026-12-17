# Engineering audit

The audit compared the assignment PDF and [HTTP contract](../contract/README.md) with the service, index, and original starter archive. Production Python, the published API, and the reference fixture are unchanged by the audit.

| Assignment section | Verified behavior and evidence |
| --- | --- |
| 2.1 Commit ordering and atomic application | Disjoint gaps drain in sequence. Malformed fields and unknown ops reserve nothing. Duplicate and conflicting deliveries preserve the first event before and after application. Multiple ops see prior changes in the same event. A failed op rolls back file changes, citations, and index statistics while the rejected sequence and ID remain resolvable. |
| 2.2 Snapshot selection | `HEAD`, an explicit ID, and a sequence select the intended snapshot. Sequence 0 is empty. Buffered selectors return `NOT_YET_APPLIED`. Unknown IDs, unknown sequences, and boolean selectors return `UNKNOWN_COMMIT`. |
| 2.3 Files and line endings | The five extensions, case sensitivity, directory exclusions at any depth, and `.env` filename prefix are covered. The original-starter regression demonstrates that content is normalized exactly once, including on rename. |
| 2.4 Chunking and IDs | Anchored code markers, heading levels, preamble and whitespace trimming, 30 versus 31 lines, overlapping windows, final newline removal, and one-based bounds are exercised. Independent SHA-1 inputs and fixture citations check chunk IDs. |
| 2.5 Tokenization | Tests cover ASCII-only maximal runs, digits, digit-to-uppercase and lowercase-to-uppercase boundaries, repeated emissions, query deduplication, and stop words. A fusion case checks the lexical contribution of path tokens. |
| 2.6 BM25 | A hand-calculated three-chunk corpus checks frequency, document frequency, token length, mean length, and the zero-term case. The two nonzero values are expected to be `0.660546` and `0.406106`. |
| 2.7 Dense similarity | An independent CRC32 calculation establishes four trigram buckets for `aba aba`. The vector norm is `sqrt(7)`, giving cosine `2/sqrt(7)` against `aba`. Tests check normalization, empty input, and the two-character rule. |
| 2.8 Fusion and ranking | Hand-derived lexical and dense candidate lists exercise overlapping and single-list membership, ranks beginning at 1, and a fused tie broken by BM25. Pool cutoff, path and start-line ties, top-k clamping, and wire scores are checked separately. The scoring code rounds to nine decimals for comparisons and six for response scores. |
| 2.9 Abstention | Tests cover no query terms, no hits, coverage below and exactly at 0.5, and a first hit that falls short even when a lower hit would pass. |
| 2.10 Freshness and consistency | Repeated `HEAD` queries see updates. Historical queries retain their citations and scores after later operations. A hand-serialized JSON example checks canonical hashing. Generated histories compare incremental and rebuilt hashes at application time and by historical ID at the end. |

## S1 stretch

The generated test uses 12 deterministic seeds and 40 events per seed. Each stream starts with required data mutations including an exclusion-crossing rename, a rejected multi-op event, and a delete. A separate file-state model applies the sequence in order. The test shuffles delivery, repeats events, and checks the incremental hash for every consumed sequence against a new index built from the model. It then checks all historical aliases again after the final commit. The rebuild shares the production chunker and index serializer, so the fixed fixtures and sample replay supply complementary evidence for those rules.

## Evidence and limitations

- [Verification results](test-results.md) record the local runs and their scope.
- [Legacy defect notes](legacy-defects.md) link the actual before-and-after console logs and their provenance.
- Snapshot state, latency, and memory limitations are documented in the [root README](../../README.md). The assignment’s hidden harness and hosted GitHub Actions remain unobserved.
