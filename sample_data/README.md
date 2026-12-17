# Sample scenario

`scenarios/repo_story.json` is `{"name", "script": [...]}`. Play the steps in order against a fresh service: `commits` -> `POST /v1/commits`, `search` -> `POST /v1/search`, `index_hash` -> `GET /v1/index-hash`, `head` -> `GET /v1/head`. `sample_expected.json` gives the expected result of the first 24 steps. The evaluation harness uses other repositories, other questions, more commits, and other delivery orders.
