# Repo Oracle

Splexus Engineering Capability Evaluation · Challenge 04

## 1. Project Overview

Repo Oracle is a deterministic, version-aware hybrid retrieval engine for evolving code repositories. It receives file changes as ordered commit events and searches the latest applied snapshot or a specific historical revision. Results cite a file, symbol, and inclusive line range in the selected revision. When evidence falls below the required threshold, the service abstains.

For retrieval-augmented generation (RAG), this makes it possible to build a prompt from code that was actually present at the requested revision. Current questions can use fresh commits, while historical questions retain their original citation targets after files move or disappear.

## 2. Engineering Contributions

The starter provided the HTTP contract, sample scenario and partial reference responses, and a Python library with commit, snapshot, indexing, and retrieval logic. The starter also supplied eight unit tests and an in-process scenario runner. The implementation retains the supplied retrieval approach.

- Corrected nine legacy defects, including stale `HEAD` results, invalid rename citations, and incorrect index statistics.
- Added the four-endpoint HTTP API and a global state lock to protect concurrent requests.
- Preserved historical snapshots while keeping incremental index updates consistent with rebuilds.
- Added Docker and root-level Compose support, HTTP replay, regression and independent scoring tests, and S1 randomized rebuild verification.

## 3. Quick Start

Run these commands from the directory containing this README.

| Task | Command |
| --- | --- |
| Start with Docker | `docker compose up --build` |
| Run the complete test suite with Python 3.10+ | `python -B scripts/run_tests.py` |
| Replay the sample against a fresh service | `python -B scripts/replay.py` |
| Reset the Docker service | `docker compose restart oracle` |

For a local Python run without Docker:

```sh
python -B -c "import sys; sys.path.insert(0, 'repooracle-legacy'); from repooracle.http_service import main; main()" --host 127.0.0.1 --port 8080
```

Start Docker Desktop first if you use Docker on Windows. Both startup commands use port 8080. Use one at a time. Check the service with `GET http://127.0.0.1:8080/v1/head`. A fresh instance reports sequence `0` and a null commit ID.

The test suite starts its own HTTP instances. The standalone replay uses the running service, so reset it before replaying if you have already applied commits. To reset a local Python instance, stop it with Ctrl+C and rerun the startup command.

## 4. System Architecture

```mermaid
flowchart LR
    Client["HTTP client"] --> API["HTTP service"]
    API --> Validate["Validate commit and reserve sequence and ID"]
    Validate --> Buffer["Ordered commit buffer"]
    Buffer --> Apply["Apply contiguous commits atomically"]
    Apply --> Snapshots["Historical file snapshots"]
    Apply --> Index["Incremental index per snapshot"]
    API --> Resolve["Resolve HEAD, sequence, or commit ID"]
    Resolve --> Snapshots
    Resolve --> Retrieve["Retrieval engine"]
    Index --> Retrieve
    Retrieve --> API
```

The HTTP adapter serializes state access while serving threaded requests. The commit ledger records sequences and IDs, and the buffer drains when the next required sequence arrives. Application stages file and index updates before publication. If an operation fails, the rejected sequence and commit ID resolve to the preceding state. Accepted changes retain earlier file maps and indexes, with untouched chunk records shared across versions.

## 5. Hybrid Retrieval Pipeline

```mermaid
flowchart LR
    Q["Question"] --> S["Resolve snapshot"] --> P["Process query"]
    P --> B["BM25 lexical retrieval"]
    P --> D["CRC32 trigram dense retrieval"]
    B --> F["Reciprocal rank fusion"]
    D --> F
    F --> E{"Top hit covers at least 50% of query terms?"}
    E -->|Yes| C["Ranked citations"]
    E -->|No or no hits| A["Abstention"]
```

- **Chunks and tokens.** Supported files are split at code symbols or Markdown headings, with preamble text retained when present. Segments longer than 30 lines use 30-line windows with a 20-line stride. Lexical tokens are ASCII alphanumeric runs plus CamelCase components. Document tokens include both the file path and chunk body. Query tokens are deduplicated and filtered by the stop list.
- **Lexical and dense scoring.** BM25 uses term frequency, document frequency, and length normalization. The dense branch lowercases text, collapses whitespace, hashes character trigrams into 128 buckets with CRC32, and L2-normalizes the vector. Cosine similarity compares the question with chunk bodies. This is a deterministic character-overlap signal. It has no trained model or semantic representation.
- **Fusion and evidence.** Each branch contributes up to 20 positive-scoring candidates. Reciprocal rank fusion adds `1 / (60 + rank)` for each list in which a chunk appears, starting at rank 1. Comparisons use nine decimal places. Each branch breaks score ties by path and start line. The fused ranking breaks ties by BM25, then path and start line. The service abstains on no hits, an empty processed query, or top-hit coverage below 50%.

## 6. API Reference

| Method and path | Purpose |
| --- | --- |
| `POST /v1/commits` | Submit one event or an array. Returns one status entry per submitted event. |
| `GET /v1/head` | Return the latest consumed sequence and its commit ID. |
| `POST /v1/search` | Search `HEAD`, an integer sequence, or a commit ID. `top_k` defaults to 5 and is clamped to 1–10. |
| `GET /v1/index-hash` | Return the SHA-256 fingerprint of a snapshot’s canonical index. Pass the selector as the `as_of` query parameter. |

**Buffer a rename.** On a fresh service, send this body to `POST /v1/commits`.

```json
{"seq":2,"commit_id":"rename-2","ops":[{"op":"RENAME","path":"src/billing.py","new_path":"src/payments.py"}]}
```

```json
[{"seq":2,"status":"BUFFERED","head_seq":0}]
```

**Fill the gap.** Send sequence 1 to the same endpoint. Its application drains sequence 2 as well.

```json
{"seq":1,"commit_id":"add-1","ops":[{"op":"ADD","path":"src/billing.py","content":"def refund_payment(order):\n    return order\n"}]}
```

```json
[{"seq":1,"status":"APPLIED","head_seq":2}]
```

`GET /v1/head` now returns `{"head_seq":2,"head_commit_id":"rename-2"}`.

**Search the original revision.** Send this body to `POST /v1/search`.

```json
{"question":"refund payment","as_of":"add-1","top_k":1}
```

```json
{
  "status": "ANSWER",
  "seq": 1,
  "commit_id": "add-1",
  "hits": [
    {
      "rank": 1, "path": "src/billing.py", "symbol": "refund_payment",
      "start_line": 1, "end_line": 2, "chunk_id": "8efcbc359375",
      "score": 0.032787, "bm25": 0.575364, "cosine": 0.449089
    }
  ]
}
```

The same query at `HEAD` cites `src/payments.py`. A search body of `{"question":"kubernetes helm","as_of":"HEAD"}` returns an abstention.

```json
{"status":"INSUFFICIENT_EVIDENCE","seq":2,"commit_id":"rename-2","hits":[]}
```

**Check the historical index.** `GET /v1/index-hash?as_of=add-1` returns the fingerprint for sequence 1.

```json
{"status":"OK","seq":1,"index_hash":"9db44f537a923f94d4835426ee6d7bf896b2a8b32e48ab05685f9b6078f0b40c"}
```

For all fields and status values, see the [HTTP contract](contract/README.md).

## 7. Legacy Defects and Corrections

| Defect | Root cause | Correction |
| --- | --- | --- |
| Stale citations after rename | The source chunks stayed in the index. | Remove source chunks and index the destination. |
| Stale document frequencies | Chunk removal skipped the term counts. | Decrement each term once per removed chunk and drop zero counts. |
| Stale `HEAD` search | A mutable selector keyed the result cache. | Resolve and search the requested snapshot on every call. |
| Nested exclusions missed | Eligibility checked only the first path segment. | Inspect every directory segment. |
| `.env` variants indexed | Eligibility checked for an exact filename. | Apply the `.env` basename prefix rule. |
| Digits lost in tokens | The tokenizer extracted letter-only runs. | Extract ASCII alphanumeric runs before splitting CamelCase. |
| Rank fusion started at zero | Candidate enumeration used zero-based ranks. | Start ranks at one in both lists. |
| Boolean `top_k` accepted as an integer | Python treats booleans as integers in instance checks. | Use the default for boolean inputs. |
| Line endings normalized twice | Commit application and chunking both changed CRLF. | Normalize during commit application and chunk the stored text directly. |

See the [defect notes](docs/legacy-defects.md), [original starter run](docs/audit-logs/legacy-before.txt), and [repaired run](docs/audit-logs/legacy-after.txt).

## 8. Testing and Verification

| Check | Observed result |
| --- | --- |
| Complete automated suite | **39 passed** on Windows Python 3.12.10 and in clean Linux containers on Python 3.12.16 and 3.10.22. |
| Legacy reproduction | The original starter passed its eight tests. Nine added regression methods produced 12 assertion failures across tests and subtests. All 17 methods passed against the corrected library. |
| Sample HTTP replay | **55 steps executed** against a fresh Compose service and **24 supplied reference responses matched**. |
| S1 rebuild comparisons | **480 incremental hashes** matched from-scratch builds. **480 historical lookups** matched again after the final commits. |

The repository includes a GitHub Actions workflow for Python 3.10 and 3.12. Hosted Actions and the evaluator’s hidden scenarios were outside the observed runs. See the [audit evidence](docs/engineering-audit.md) and [recorded test results](docs/test-results.md).

## 9. S1 Stretch Implementation

The S1 test generates 40 events per seed across 12 deterministic seeds. It shuffles delivery, resends events, and includes renames across indexing exclusions, deletions, and rejected multi-operation commits. A separate file-state model applies the events in sequence order. At each consumed sequence, a fresh index built from the model’s files must match the incremental index hash. After the final commit, the test repeats the comparison through the historical commit IDs.

The generator covers a finite set of histories. The rebuild shares the production chunker and serializer, so independent score and hash fixtures and the supplied replay cover rules the equivalence test alone cannot establish.

## 10. AI Proof of Concept — AskRepo Integration

**Proposed integration with my existing AskRepo application.** AskRepo could use Repo Oracle as its retrieval layer after a repository’s commit events have been ingested. The source content and LLM stages would belong to the calling application.

```mermaid
flowchart TD
    Q["Developer question"] --> R["Select repository and revision"]
    R --> API["Repo Oracle API"]
    API --> S["Version-aware hybrid retrieval"]
    S --> E{"Sufficient evidence?"}
    E -->|Yes| C["Ranked citations"]
    C --> F["Fetch source at the exact returned revision"]
    F --> B["Construct context"]
    B --> P["Build grounded LLM prompt"]
    P --> A["AI-generated answer with citations"]
    E -->|No| N["Report insufficient evidence without generation"]
```

Recent applied commits support fresh answers, while explicit revisions support historical questions. Fetching cited line ranges at the returned revision gives the model relevant context and lets readers trace the answer back to the source.

## 11. Engineering Decisions and Trade-offs

| Decision | Rationale |
| --- | --- |
| Python standard library | Keeps the evaluation reproducible without package installation. |
| In-memory snapshots | Simplifies atomic publication and historical lookup under the assignment’s single-process model. |
| Incremental indexing | Reuses untouched chunks and updates corpus statistics only for affected files. |
| Exact dense scoring | Preserves the required scores and deterministic ordering. |
| Cache-free search | Each request resolves the current snapshot without cache invalidation. |
| Global state lock | Serializes ingestion and queries so a request sees a consistent snapshot and index. |

Kafka and Redis would add durable event delivery or caching infrastructure beyond this service’s scope. An external LLM belongs in a caller such as the proposed AskRepo integration. A vector database adds infrastructure to a small in-memory index whose exact scoring behavior is specified.

## 12. Known Limitations

- A restart clears applied snapshots and buffered events. Retaining per-version file and index maps increases memory usage as history grows.
- Exact scoring scans the chunks in the requested snapshot. The global lock serializes state access, including scoring, which limits concurrent throughput.
- Trigram similarity can reward accidental character overlap or hash collisions and miss semantically related wording.
- Coverage measures lexical overlap of the **top** hit. It cannot establish that a citation supports an answer, and lower-ranked hits may have less overlap.
- `HEAD` is reserved. The hash endpoint interprets decimal query selectors as sequence numbers. Use an explicit string ID through search or the corresponding sequence for hashing.

These are documented trade-offs or interface constraints. The engineering audit identified no unresolved defects in the assignment scenarios it exercised.

## 13. Repository Structure

```text
.
|-- README.md
|-- Dockerfile
|-- compose.yaml
|-- .github/workflows/tests.yml
|-- contract/            # Supplied HTTP contract
|-- docs/                # Analysis, audit, and regression evidence
|-- repooracle-legacy/   # Repaired library, HTTP service, legacy tests
|-- sample_data/         # Scenario and reference responses
|-- scripts/             # Test runner, replay, legacy reproduction
|-- tests/               # API, retrieval, and snapshot checks
```

## 14. Submission Materials

- [Written analysis](docs/analysis.md)
- [Engineering audit](docs/engineering-audit.md) and [test results](docs/test-results.md)
- [Legacy defect notes](docs/legacy-defects.md), [before log](docs/audit-logs/legacy-before.txt), and [after log](docs/audit-logs/legacy-after.txt)
- [AI disclosure](docs/ai-disclosure.md)

The demo recording is absent from this checkout.

## 15. AI Disclosure

I used OpenAI Codex to review the requirements and starter code, help implement and test the repairs and HTTP service, run verification, and edit the documentation. The service uses deterministic retrieval with no AI or embedding API calls. See the [detailed AI disclosure](docs/ai-disclosure.md).
