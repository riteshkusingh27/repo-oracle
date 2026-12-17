# Repo Oracle: service contract

Start with one command: `docker compose up` (port 8080). Language and libraries are your choice. State may live in memory (the harness does not restart the service in this challenge), but all numbers must match the reference **exactly as defined in the challenge document** (floats are compared with a tolerance of 1e-6; ranks, paths, line numbers, chunk ids and hashes exactly).

| Method | Path | Notes |
|---|---|---|
| POST | `/v1/commits` | one commit or an array; applied in array order. Returns an array `[{"seq", "status", "head_seq"}]`. `status`: `APPLIED`, `REJECTED`, `BUFFERED`, `DUPLICATE`, `CONFLICT`, `MALFORMED` |
| GET | `/v1/head` | `{"head_seq": int, "head_commit_id": str or null}` (null while `head_seq` is 0) |
| POST | `/v1/search` | body `{"question": str, "as_of": "HEAD" or commit id or int seq (default "HEAD"), "top_k": int (default 5)}` |
| GET | `/v1/index-hash?as_of=HEAD` | `as_of` is `HEAD`, a commit id, or an integer seq. Returns `{"status": "OK", "seq", "index_hash"}` or `{"status": "NOT_YET_APPLIED" / "UNKNOWN_COMMIT"}` |

## Commit event

```
{"seq": int >= 1, "commit_id": str, "ops": [ {"op": "ADD", "path": str, "content": str},
                                              {"op": "MODIFY", "path": str, "content": str},
                                              {"op": "DELETE", "path": str},
                                              {"op": "RENAME", "path": str, "new_path": str} ]}
```

## Search response

```
{"status": "ANSWER" | "INSUFFICIENT_EVIDENCE" | "UNKNOWN_COMMIT" | "NOT_YET_APPLIED",
 "seq": int, "commit_id": str|null,        // absent for UNKNOWN_COMMIT / NOT_YET_APPLIED
 "hits": [ {"rank": 1.., "path", "symbol", "start_line", "end_line", "chunk_id",
            "score": fused (6 decimals), "bm25": (6 decimals), "cosine": (6 decimals)} ] }
```

`hits` is empty unless `status` is `ANSWER`. Each hit is a **citation**: `path` and the 1-based inclusive line range must exist in the snapshot the answer is for.

## Index hash

`sha256` (hex) of the compact JSON (no spaces, keys sorted) of
`{"n": number of chunks, "total_len": sum of the document token counts of all chunks, "df": {term: number of chunks containing the term}, "chunks": sorted list of [path, symbol, start_line, end_line, chunk_id]}`.
It must be equal to the hash of an index rebuilt from scratch from the files of that snapshot.
