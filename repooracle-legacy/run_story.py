"""Usage: python run_story.py ../sample_data/scenarios/repo_story.json   (prints one line per step)"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from repooracle.runner import run_script  # noqa: E402

sc = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "../sample_data/scenarios/repo_story.json", encoding="utf-8"))
_, out = run_script(sc["script"])
for i, (step, res) in enumerate(zip(sc["script"], out)):
    if step["op"] == "search":
        print(i, "search", repr(step["question"][:36]), step.get("as_of"), res["status"], [(h["path"], h["start_line"]) for h in res.get("hits", [])][:3])
    else:
        print(i, step["op"], json.dumps(res)[:100])
