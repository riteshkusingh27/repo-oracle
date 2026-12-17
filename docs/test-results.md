# Verification results

## Final engineering audit

| Check | Observed result |
| --- | --- |
| Original starter ZIP | 17 tests ran. The eight starter tests passed and the nine regression methods produced 12 assertion failures. [Original log](audit-logs/legacy-before.txt) |
| Repaired library | The same 17 tests ran and all passed. [Repaired log](audit-logs/legacy-after.txt) |
| Complete suite on Windows, Python 3.12.10 | 39 passed in 6.516 s. |
| Complete suite in a fresh Linux container, Python 3.12.16 | 39 passed in 6.747 s. |
| Complete suite in a fresh Linux container, Python 3.10.22 | 39 passed in 2.407 s. |
| Root Compose and standalone HTTP replay | A build with `--no-cache` and an isolated Compose project started on port 8080 with `head_seq: 0`. A separate container replayed all 55 steps and matched all 24 supplied responses. |
| S1 | All 480 incremental snapshot hashes matched fresh rebuilds from the independent file-state model. All 480 historical lookups matched those hashes again after the final commits. |

The hosted workflow and the evaluator’s hidden scenarios have not run as part of this local audit. See the [section-by-section review](engineering-audit.md) for the scope of verification.

## Previous implementation verification

The earlier results below correspond to the [recorded demo](demo.mp4) and predate the expanded audit suite.

| Check | Observed result |
| --- | --- |
| Starter baseline | All 8 original tests passed. 8 added regression methods exposed 10 assertion failures. A separate CRLF normalization regression failed in both of its subtests. |
| `python scripts/run_tests.py` | 24 tests passed on Python 3.12.10, including the original suite, the legacy regressions, and HTTP contract checks. |
| Incremental index rebuild stretch | All 480 committed snapshots across 12 seeded, shuffled streams matched an index rebuilt from their modeled files. Each stream includes an excluded-path rename, a rejected multi-operation commit, and a delete. |
| `docker compose up --build -d --wait` | The image built and the service started on port 8080. |
| `python scripts/replay.py` against Docker Compose | All 55 steps ran and all 24 supplied reference responses matched, with `1e-6` tolerance for the three score fields and exact comparison for other fields. The last recorded head was sequence 7, commit ID `c0772`. |
| Docker-only commands from the README | All 24 tests passed in a one-off Compose container. A second one-off container replayed all 55 steps against a fresh service and matched all 24 reference responses. |

The integration test also checked citation bounds for the whole story and verified selected outcomes beyond the supplied reference subset, including an unchanged hash at a rejected commit, malformed events, and historical resolution. See [legacy debugging notes](legacy-defects.md) for the before-and-after defect evidence.
