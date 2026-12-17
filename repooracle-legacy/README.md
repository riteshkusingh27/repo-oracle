# repooracle-legacy

An earlier attempt at the Repo Oracle by another team: a small in-process Python library (standard library only, Python 3.10+). It keeps one index per commit and updates it incrementally.

Support reports: **search results cite files that no longer exist, a question asked twice gives the old answer after a new commit, a file that must never be searchable showed up, and rankings differ from the reference ranking by small but visible amounts.** The existing tests pass.

```
python -m unittest discover -s tests
python run_story.py ../sample_data/scenarios/repo_story.json
```

Tier 3 of the challenge: find the defects, show each one with a **failing test**, fix it, and explain the root cause in a short note. Do not assume the existing tests are sufficient. Fixes must not change the rules in the challenge document. You may reuse any of this code or ignore it.
