# Legacy debugging notes

For the final audit, the same 17 tests ran against the original starter ZIP and the repaired library. All eight original starter tests passed against the original. The nine regression methods produced 12 assertion failures, including separate subtests for nested directories and both CRLF paths. All 17 passed against the repair.

[Original starter log](audit-logs/legacy-before.txt) · [Repaired library log](audit-logs/legacy-after.txt) · [Reproduction script](../scripts/capture_legacy_audit.py). Each log records the archive, source, and test hashes, the command, the process exit code, and its console output.

| Regression test | Before the fix | Root cause and correction |
| --- | --- | --- |
| `test_rename_reindexes_destination_and_preserves_history` | `HEAD` cited both `new.py` and removed `old.py`. | Rename added the destination chunks but left the source chunks in the index. Remove the source contribution before indexing the destination. |
| `test_removal_updates_document_frequencies_and_hash` | The document frequency for `shared` stayed at 2 after deleting one of its two chunks. | Removal decremented the chunk count and token total but skipped document frequencies. Decrement each term once per removed chunk and drop zero entries. |
| `test_head_query_is_fresh_after_a_commit` | A query after deletion still answered from sequence 1 while `HEAD` was 2. | The result cache keyed directly on the mutable `HEAD` selector. Resolve the snapshot and compute on its index for every request. |
| `test_nested_excluded_directories` | Files under nested `.git`, `node_modules`, and `secrets` directories all passed eligibility. | Exclusion consulted only the first path segment. Check every directory segment. |
| `test_env_filename_prefix` | `config/.env.production.py` was eligible. | The filename test checked equality with `.env`. Exclude any filename beginning with `.env`. |
| `test_ascii_digit_runs_and_camel_case_boundaries` | `utf8Decode` produced `utf`, `decode`, and standalone `123` disappeared. | The tokenizer extracted letters only before splitting camel case. Extract maximal ASCII alphanumeric runs so digit-to-uppercase boundaries survive. |
| `test_rank_fusion_starts_at_one` | A chunk ranked first in both lists scored `0.033333`; the rule requires `0.032787`. | Enumeration started at zero. Start each fusion list at one. |
| `test_boolean_top_k_uses_default` | `top_k=true` produced one hit instead of five. | Python treated `True` as an integer. Apply the default for boolean values. |
| `test_crlf_is_normalized_once_even_after_rename` | The ID for `old.py` was `d4a1e5285106`; a single normalization pass gives `dac52188d6cd`. The renamed file likewise had the wrong ID. | The commit and chunker both normalized CRLF. For an input containing `\r\r\n`, the second pass removed a literal carriage return. Normalize content in the commit application step, and chunk the stored text directly. |
