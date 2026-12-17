# Written analysis

## Priorities and tradeoffs

I prioritized snapshot integrity, valid citations, and the exact retrieval rules because they are prerequisites for the service's answers to be useful. Ingestion consumes only contiguous sequences, validates operations atomically, and publishes rejected commits as aliases of their predecessor's snapshot. Per-file chunks are reused when files stay unchanged, while each snapshot retains its own corpus statistics. Keeping a cache out of the service removes one source of stale `HEAD` responses. The HTTP replay checks an external reference and the generated sequences check how incremental indexing handles mutations.

The stretch work covers index rebuild equivalence. I left approximate dense search and the optional query-token citation verifier out. Exact retrieval still scans the corpus and can get slow on a large repository. Only the first hit must meet the assignment's coverage threshold, so a lower-ranked citation can have no query terms in its body. The service keeps state in memory across requests. Restarting loses it, and history plus per-snapshot path and term maps can grow with the commit stream.

## Two ways the service can be wrong or harmful

1. An outdated guide in the selected snapshot can outrank current code. The scores measure text similarity and token coverage, so a historical recommendation that repeats terms like “rotate credentials” can outrank the implementation. An operator following it could rotate a key in the wrong order and interrupt service. A citation proves where the text appeared. Someone still has to verify its meaning and authority.
2. A valid path can carry misleading lexical evidence. For example, a file named `security/validate_webhook.py` can pass coverage for “validate webhook” even if the matching body is a stub. A reader could infer signature verification is implemented and ship an unprotected webhook. Each hit should be inspected in context, including its body and the call sites that determine actual behavior.

## Redis cache design

Resolve the selector against the authoritative repository state before looking up the cache. Key it by tenant and repository, the effective authorization or visibility scope and policy version if results depend on permissions, an immutable snapshot identity such as stream generation and resolved sequence, the retrieval and response version, the exact question string, and the clamped `top_k`. The exact question matters because lexical query tokens alone do not determine the dense vector.

New commits move `HEAD` to a new snapshot key. Previously resolved immutable responses can expire by TTL or be removed when their snapshots are retired. A retrieval change, visibility change, or repository reset changes the corresponding key version. I would skip caching unresolved selectors because a buffered commit can become resolvable as soon as one gap closes. For branches, resolve the branch to a concrete snapshot and use that snapshot key. Branch movement, deletion, and force-pushes affect selector resolution. If branch resolution itself is cached, those changes must invalidate the mapping or advance its version. Reuse a cached answer across branches only when the snapshot and visibility are the same.

## Kafka stream

Partition by stable repository identifier within a tenant so every event for one repository goes to one partition. Kafka orders records by their partition offsets. The producer can still send repository sequences out of order, so the consumer stores future sequences and drains contiguous ones when predecessors arrive. It can continue reading the partition during a gap, preserving progress for other repositories on that partition. Rejected commits consume a sequence, and malformed events leave gaps that only a valid delivery can close.

Use durable repository state to record each accepted or rejected sequence, the commit-ID and duplicate ledger, and the pending buffer. Commit the Kafka offset only after recording the effect or pending event durably. Otherwise a rebalance could lose an acknowledged buffered event. On revocation, stop accepting partition work and finish or fence in-flight writes. The next owner reloads the checkpoint and buffer, resumes at its Kafka offset, and handles redelivery idempotently. An offset tracks ingestion from Kafka. The applied sequence tracks the last contiguous repository snapshot and can lag behind it. Monitor the age and size of unresolved gaps since later snapshots cannot become visible until those gaps close.

## Limits of the test results

The sample fixture provides externally specified output for 24 steps, all from one synthetic repository. The 55-step replay exercises more state transitions, but its later checks cover selected invariants. The rebuild test covers a bounded set of seeded sequences and reuses the production chunker and index builder. It is evidence that incremental changes preserve the index, with separate tests needed to establish that the chunk and scoring rules are correct. The test runner's wall-clock time includes startup and HTTP overhead on one machine and says little about request latency, memory use, or retrieval quality at production scale.
