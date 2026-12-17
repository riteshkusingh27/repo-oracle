# Repo Oracle — Challenge 04

See the [repository-root README](../README.md) for setup, API examples, and the final engineering audit. The commands below also work from this application directory.

Repo Oracle ingests a stream of repository commits and returns ranked file and line citations at a selected snapshot. Retrieval uses deterministic BM25, character-trigram vectors, and reciprocal rank fusion. The service abstains when its first hit has insufficient query coverage.

## Run and verify

From this directory, start an empty service on port 8080.

```sh
docker compose up
```

In a second terminal, use Python 3.10 or newer to run the checks and replay the sample against that fresh service.

```sh
python scripts/run_tests.py
python scripts/replay.py
```

The unit and integration suite starts its own in-process HTTP instances on ephemeral ports. The standalone replay uses the Compose instance and compares its first 24 responses with the supplied reference fixture. Restart the service before replaying the story again.

To run the service without Docker, use `cd repooracle-legacy` and `python -m repooracle.http_service`. Stop the Compose service first to free port 8080.

On Windows with Docker Desktop, these PowerShell commands can run the checks without a host Python interpreter. Keep the Compose service running and start with a fresh instance for the replay.

```powershell
docker compose run --rm --no-deps -v "${PWD}:/work:ro" -w /work oracle python scripts/run_tests.py
docker compose run --rm --no-deps -v "${PWD}:/work:ro" -w /work oracle python scripts/replay.py --url http://oracle:8080
```

## Architecture

```mermaid
flowchart LR
    Client[HTTP client] --> API[HTTP adapter]
    API --> Ingest[Commit validation and ordered drain]
    Ingest <--> Ledger[Sequence ledger and pending buffer]
    Ingest --> Stage[Stage file and index changes]
    Stage --> Snapshots[Published snapshots and indexes]
    API --> Resolve[Resolve HEAD, sequence, or commit ID]
    Resolve --> Ledger
    Resolve --> Snapshots
    Snapshots --> Search[BM25 and dense scores, rank fusion, coverage]
    Snapshots --> Hash[Canonical index hash]
    Search --> API
    Hash --> API
```

The HTTP adapter serializes access to the in-memory Oracle. Each applied commit publishes a file map and an incrementally updated index. Unchanged chunk records are shared, and a rejected commit uses the preceding file map and index under its own sequence and ID. Search always reads the resolved snapshot directly. An engine restart clears all state.

The [HTTP contract](contract/README.md) describes the four endpoints. For `GET /v1/index-hash`, a decimal `as_of` string with an optional leading minus is treated as a sequence. `POST /v1/search` distinguishes JSON integer selectors from string IDs, so this endpoint supports digit-only commit IDs directly.

## Submission materials

- [Recorded demo](docs/demo.mp4) of the actual test run and sample replay against Docker Compose
- [Verification results](docs/test-results.md)
- [Legacy defects and baseline evidence](docs/legacy-defects.md)
- [Written analysis](docs/analysis.md)
- [AI tool disclosure](docs/ai-disclosure.md)
