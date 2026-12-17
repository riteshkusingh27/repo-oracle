# AI tool disclosure

I used OpenAI Codex to read and compare the challenge PDF, starter contract, and legacy source. It helped plan and implement the repaired Python library, HTTP service, Compose setup, tests, replay script, and submission documentation. It ran the before-and-after regression suites, compared responses to the supplied fixture, and captured actual command output for the demo. The implementation uses deterministic algorithms from the assignment and the Python standard library. The service makes no calls to an AI or embedding API.

For the final engineering audit, I used Codex to review requirements 2.1–2.10, derive and check independent score fixtures, extend the tests, reproduce the legacy failures locally from the original archive, and document the observed results. Codex also prepared the repository-root Compose entry point and GitHub Actions workflow. The original archive and audit evidence stayed local during this work.
