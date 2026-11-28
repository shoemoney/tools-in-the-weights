"""Writes evidence3/answers-sample.md: twenty answers per arm from the third blind test, fixed seed. Usage: sample_answers3.py LOG_DIR"""

import glob
import json
import random
import sys
from pathlib import Path

ARMS = [("v3", "blind3-v3", "adapter-v3"), ("v3-seed1", "blind3-v3-seed1", "adapter-v3-seed1"), ("v2", "blind3-v2", "adapter-v2"), ("manual", "blind3-manual-plain-full", "manual"), ("manual-hint", "blind3-stock-hint-full", "manual"), ("native", "blind3-stock-hint-full", "native")]
out = ["# Twenty answers per arm, to be read", "", "Drawn with a fixed seed (3) from the third blind test's episodes whose last tool result succeeded with output. `reports` is the automatic check's verdict (`code/faithful.py`); it looks for a piece of the output in the answer and does not judge whether the answer is right.", ""]
for name, folder, arm in ARMS:
    rows = [json.loads(line) for line in open(glob.glob(f"{sys.argv[1]}/{folder}/*-{arm}-*.jsonl")[0])]
    checkable = sorted((r for r in rows if r["scores"]["answer_checkable"]), key=lambda r: r["id"])
    random.seed(3)
    out += [f"## {name}", ""]
    for r in sorted(random.sample(checkable, 20), key=lambda r: r["id"]):
        answer = (r.get("final_answer") or "").strip().replace("\n", " ")
        out += [f"- **{r['id']}** `{(r['calls'] or [''])[-1][:110]}` reports: {'yes' if r['scores']['answer_reports_output'] else 'NO'}", f"  - {answer[:420]}"]
    out.append("")
Path(__file__).with_name("evidence3").joinpath("answers-sample.md").write_text("\n".join(out))
