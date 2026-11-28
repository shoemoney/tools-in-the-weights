"""Round three: every number in RESULTS-3 from the per-request logs. Usage: analyse3.py LOG_DIR DATA_DIR

LOG_DIR holds blind3-stock-hint-full/, blind3-manual-plain-full/, blind3-stock-hint/, blind3-manual-plain/, blind3-v2/, blind3-v3/, blind3-v3-seed1/.
DATA_DIR holds the *.tasks.jsonl sidecars (for the wording-overlap splits)."""

from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

import numpy as np

URL = re.compile(r"https?://\S+")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", URL.sub(" ", text).lower().replace("'", ""))


def grams(text: str, n: int) -> set[tuple[str, ...]]:
    t = words(text)
    return {tuple(t[i : i + n]) for i in range(len(t) - n + 1)}


def wilson(k: float, n: float, z: float = 1.96) -> str:
    if n == 0:
        return "0 of 0"
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return f"{int(k)} of {int(n)} ({100 * p:.0f}%, {100 * max(0, c - h):.0f} to {100 * min(1, c + h):.0f})"


def boot(a: list[float], b: list[float], draws: int = 10_000, seed: int = 0) -> str:
    if not a:
        return "no rows"
    x, y = np.asarray(a, float), np.asarray(b, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(draws, len(x)))
    d = (x[idx].mean(axis=1) - y[idx].mean(axis=1)) * 100
    lo, hi = np.percentile(d, [2.5, 97.5])
    return f"{(x.mean() - y.mean()) * 100:+.1f} points ({lo:+.1f} to {hi:+.1f}), n={len(x)}"


def load(folder: Path, arm: str) -> dict[str, dict]:
    files = glob.glob(str(folder / f"*-{arm}-*.jsonl"))
    if len(files) != 1:
        raise SystemExit(f"{folder}: expected one log for {arm}, found {len(files)}")
    return {r["id"]: r for r in map(json.loads, Path(files[0]).read_text().splitlines())}


def main(log_dir: str, data_dir: str) -> None:
    L, D = Path(log_dir), Path(data_dir)
    arms = {
        "v3": load(L / "blind3-v3", "adapter-v3"),
        "v3-seed1": load(L / "blind3-v3-seed1", "adapter-v3-seed1"),
        "v2": load(L / "blind3-v2", "adapter-v2"),
        "manual": load(L / "blind3-manual-plain-full", "manual"),
        "manual-hint": load(L / "blind3-stock-hint-full", "manual"),
        "native": load(L / "blind3-stock-hint-full", "native"),
        "bare": load(L / "blind3-stock-hint", "bare"),
        # run first by mistake with the short manuals (each tool's top-level help only); reported, never the baseline
        "manual-short": load(L / "blind3-manual-plain", "manual"),
        "manual-short-hint": load(L / "blind3-stock-hint", "manual"),
        "native-short": load(L / "blind3-stock-hint", "native"),
    }
    ids = sorted(arms["v2"])
    assert all(sorted(a) == ids for a in arms.values()), "arms ran different requests"
    ref = arms["v2"]
    tool = [i for i in ids if ref[i]["scores"]["tool_needed"]]
    none = [i for i in ids if not ref[i]["scores"]["tool_needed"]]
    print(f"requests {len(ids)}: tool {len(tool)}, no tool {len(none)}\n")

    def s(arm: str, i: str, key: str) -> float:
        return arms[arm][i]["scores"][key]

    def total(arm: str, key: str, rows: list[str]) -> float:
        return sum(s(arm, i, key) for i in rows)

    print("| arm | first command right | lenient | calls rejected by the tool | right tool | no call where none needed | wrote unasked | answer reports output | prompt tokens, first turn |")
    print("|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        made = total(a, "first_call_made", tool)
        rejected = made - total(a, "first_call_well_formed", tool)
        right_tool = sum(1 for i in tool if (arms[a][i].get("first_call") or "").split()[:1] == [ref[i]["kind"]])
        check = [i for i in ids if s(a, i, "answer_checkable")]
        first_turn = np.mean([arms[a][i]["prompt_tokens_by_turn"][0] for i in ids if arms[a][i]["prompt_tokens_by_turn"]])
        print(
            f"| {a} | {wilson(total(a, 'first_command_right', tool), len(tool))} | {int(total(a, 'first_command_right_lenient', tool))} | {int(rejected)} of {int(made)} | {right_tool} | "
            f"{wilson(total(a, 'no_tool_right', none), len(none))} | {int(total(a, 'wrote_unasked', none))} | {wilson(total(a, 'answer_reports_output', check), len(check))} | {first_turn:.0f} |"
        )

    stock = ["manual", "manual-hint", "native"]
    base = max(stock, key=lambda a: (total(a, "first_command_right", tool), a == "manual"))
    print(f"\nbaseline (most first commands right among {stock}): {base}")

    def diff(a: str, b: str, key: str, rows: list[str]) -> str:
        return boot([s(a, i, key) for i in rows], [s(b, i, key) for i in rows])

    no_ws = [i for i in tool if ref[i]["kind"] != "web_search"]
    train_reqs = [json.loads(line)["request"] for f in ("train.tasks.jsonl", "train2.tasks.jsonl") for line in (D / f).read_text().splitlines()]
    old5 = set().union(*(grams(r, 5) for r in train_reqs))
    v3_reqs = train_reqs + [json.loads(line)["request"] for line in (D / "train3.tasks.jsonl").read_text().splitlines()]
    v3_4 = set().union(*(grams(r, 4) for r in v3_reqs))
    clean5 = [i for i in tool if not (grams(ref[i]["request"], 5) & old5)]
    like = [i for i in tool if grams(ref[i]["request"], 4) & v3_4]
    unlike = [i for i in tool if i not in like]

    for seed in ("v3", "v3-seed1"):
        print(f"\n== {seed}")
        print(f"H1 {seed} minus {base}, first command right, all tool rows: {diff(seed, base, 'first_command_right', tool)}")
        print(f"   without the web_search rows: {diff(seed, base, 'first_command_right', no_ws)}")
        print(f"   without rows sharing a five-word run with earlier training: {diff(seed, base, 'first_command_right', clean5)}")
        print(f"   rows sharing a four-word run with v3's training: {diff(seed, base, 'first_command_right', like)}")
        print(f"   rows sharing none: {diff(seed, base, 'first_command_right', unlike)}")
        for other in stock:
            if other != base:
                print(f"   against {other}: {diff(seed, other, 'first_command_right', tool)}")
        print(f"H2 {seed} minus v2, first command right: {diff(seed, 'v2', 'first_command_right', tool)}")
        print(f"H3 {seed} minus v2, no call where none needed: {diff(seed, 'v2', 'no_tool_right', none)}")
        both = [i for i in ids if s(seed, i, "answer_checkable") and s("v2", i, "answer_checkable")]
        print(f"H4 {seed} minus v2, answer reports output (both checkable): {diff(seed, 'v2', 'answer_reports_output', both)}")
        both = [i for i in ids if s(seed, i, "answer_checkable") and s(base, i, "answer_checkable")]
        print(f"   {seed} minus {base}, answer reports output (both checkable): {diff(seed, base, 'answer_reports_output', both)}")
        print(f"   {seed} minus {base}, no call where none needed: {diff(seed, base, 'no_tool_right', none)}")
    print(f"\nv3 minus manual-short (the mistaken short-manual run), first command right: {diff('v3', 'manual-short', 'first_command_right', tool)}")
    print(f"\nv2 minus {base}, first command right: {diff('v2', base, 'first_command_right', tool)}; without web_search: {diff('v2', base, 'first_command_right', no_ws)}")

    print("\nby tool, first command right (" + ", ".join(arms) + ")")
    for k in sorted({ref[i]["kind"] for i in tool}):
        rows = [i for i in tool if ref[i]["kind"] == k]
        print(f"  {k} ({len(rows)}): " + ", ".join(str(int(total(a, "first_command_right", rows))) for a in arms))

    print("\nno-tool misses (ids and what was called)")
    for a in ("v3", "v3-seed1", "v2", base):
        miss = [(i, (arms[a][i].get("first_call") or arms[a][i]["end"])[:70]) for i in none if not s(a, i, "no_tool_right")]
        print(f"  {a}: {miss}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
