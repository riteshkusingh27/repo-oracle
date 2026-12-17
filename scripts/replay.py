"""Replay the supplied story against a fresh Repo Oracle HTTP service."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "sample_data"
SCORE_FIELDS = ("score", "bm25", "cosine")


def request(base_url, path, payload=None, *, method=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(base_url.rstrip("/") + path, data, {"Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def replay(base_url, script):
    for step in script:
        fields = {key: value for key, value in step.items() if key != "op"}
        match step["op"]:
            case "commits":
                yield request(base_url, "/v1/commits", fields["commits"])
            case "head":
                yield request(base_url, "/v1/head")
            case "search":
                yield request(base_url, "/v1/search", fields)
            case "index_hash":
                yield request(base_url, "/v1/index-hash?" + urlencode(fields))
            case _:
                raise ValueError(f"Unknown story operation {step['op']!r}")


def assert_matches(actual, expected, location):
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise AssertionError(f"{location}: expected {expected!r}, got {actual!r}")
        for index, (value, reference) in enumerate(zip(actual, expected)):
            assert_matches(value, reference, f"{location}[{index}]")
        return
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise AssertionError(f"{location}: expected keys {list(expected)}, got {actual!r}")
        for key, reference in expected.items():
            value = actual[key]
            if key in SCORE_FIELDS and type(value) in (int, float) and abs(value - reference) <= 1e-6:
                continue
            assert_matches(value, reference, f"{location}.{key}")
        return
    if type(actual) is not type(expected) or actual != expected:
        raise AssertionError(f"{location}: expected {expected!r}, got {actual!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8080")
    args = parser.parse_args()
    sample = json.loads((SAMPLE_DIR / "scenarios" / "repo_story.json").read_text(encoding="utf-8"))
    expected = json.loads((SAMPLE_DIR / "sample_expected.json").read_text(encoding="utf-8"))
    references = dict(zip(expected["steps"], expected["results"], strict=True))
    for index, (step, result) in enumerate(zip(sample["script"], replay(args.url, sample["script"]), strict=True)):
        if index in references:
            assert_matches(result, references[index], f"step {index + 1}")
        status = result.get("status", result) if isinstance(result, dict) else [entry["status"] for entry in result]
        print(f"{index + 1:02d} {step['op']:10} {status}")
    print(f"Replayed {len(sample['script'])} steps. All {len(references)} reference responses matched.")


if __name__ == "__main__":
    main()
