#!/usr/bin/env python3
"""Build manifest.json (only what the video shows) from the two test logs and the Mac timing results.

    extract_takes.py STOCK_LOG.jsonl.gz TRAINED_LOG.jsonl.gz [--timing mac-trained-times.json] [--out manifest.json]
"""
import argparse
import gzip
import json
import os

TAKES = [
    ("d004", "Watch for: both write the same command. Then look at how much each one read first.",
     "A token is a small chunk of text. The manuals are the tools' --help pages."),
    ("d043", "Watch for: no tool can order a pizza. Does the model just say so?", None),
    ("d194", "Watch for: one model calls something that was never offered to it.", None),
    ("d185", "Watch for: the one the trained model gets wrong.", None),
]
CMD_W = 46   # monospace columns that fit a pane
ANS_W = 52
MAX_LINES = 3


def load(path):
    with gzip.open(path, "rt") as f:
        return {r["id"]: r for r in map(json.loads, f)}, [json.loads(l) for l in gzip.open(path, "rt")]


def cut(s, n):
    s = " ".join(s.split()) if "\n" not in s else s.strip()
    return s if len(s) <= n else s[: n - 3].rstrip() + "..."


def lines_limited(text, width, more=False):
    ls = [l.rstrip() for l in text.splitlines() if l.strip()]
    over = len(ls) > MAX_LINES or more
    ls = [cut(l, width) for l in ls[:MAX_LINES]]
    if over and ls and not ls[-1].endswith("..."):
        ls[-1] = cut(ls[-1] + " ...", width) if len(ls[-1]) + 4 <= width else ls[-1][: width - 4].rstrip() + " ..."
    return ls


def answer_lines(text):
    text = (text or "").strip()
    if not text:
        return []
    if "\n" in text:
        first = text.splitlines()[0].strip()
        if len(first) < 60:
            return lines_limited(text, ANS_W)
        text = first + " ..."
    if len(text) <= 160:
        return [text]
    out, parts = "", text.replace("? ", "?|").replace(". ", ".|").split("|")
    for p in parts:
        if out and len(out) + len(p) > 150:
            break
        out = (out + " " + p).strip()
    return [out + " ..."]


def content_text(m):
    c = m.get("content")
    if isinstance(c, list):
        return "".join(x.get("text", "") for x in c if x.get("type") == "text")
    return c or ""


def pane(r):
    msgs = r["messages"]
    wrote, outs, kind = [], [], "command"
    for m in msgs:
        if m["role"] == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                fn = tc["function"]
                args = json.loads(fn["arguments"]) if fn.get("arguments") else {}
                if fn["name"] == "bash":
                    wrote.append(args["command"])
                else:
                    kind = "function"
                    wrote.append(fn["name"] + " " + json.dumps(args, sort_keys=True))
        if m["role"] == "tool":
            outs.append(content_text(m).strip())
    outtext = "\n".join(outs)
    sc = r["scores"]
    if r["end"] == "invalid":
        verdict = ("bad", "called a function it was never given")
    elif sc["no_tool_needed"]:
        verdict = ("good", "answered, no tool needed") if sc["no_tool_right"] else ("warn", "ran a tool nobody asked for")
    else:
        verdict = ("good", "right command") if sc["first_command_right"] else ("bad", "wrong command")
    final = r["final_answer"]
    more_out = len(outs) > 1
    return {
        "tokens": r["prompt_tokens_by_turn"][0],
        "wrote_label": "What it tried to call" if kind == "function" else "What it wrote",
        "wrote_kind": kind,
        "wrote": [cut(w, 88) for w in wrote],
        "wrote_none": "No command: it just answered" if not wrote else None,
        "output": lines_limited(outtext, CMD_W, more_out) if outtext else [],
        "output_none": ("Nothing ran" if wrote else "No tool run") if not outtext else None,
        "answer": answer_lines(final),
        "answer_none": "No answer" if not (final or "").strip() else None,
        "verdict": {"tone": verdict[0], "text": verdict[1]},
        "end": r["end"],
    }


def board(rows):
    n = len(rows)
    tn = [r for r in rows if r["scores"]["tool_needed"]]
    nt = [r for r in rows if r["scores"]["no_tool_needed"]]
    return {
        "first": [sum(r["scores"]["first_command_right"] for r in tn), len(tn)],
        "alone": [sum(r["scores"]["no_tool_right"] for r in nt), len(nt)],
        "prompt": round(sum(r["prompt_tokens_by_turn"][0] for r in rows) / n),
    }


def stopwatch(path):
    """The stopwatch scene: the four medians from the Mac timing run, to one decimal."""
    with open(path) as f:
        t = json.load(f)
    first, turn = t["first_token_s"], t["turn_s"]
    top = round(turn["manual"]["median"], 1)
    row = lambda label, d: {"label": label, "left": round(d["manual"]["median"], 1), "right": round(d["trained"]["median"], 1),
                            "max": top, "unit": "sec", "decimals": 1}
    return {
        "heading": "On my Mac, nothing cached",
        "left_name": "Stock + manuals",
        "right_name": "Trained",
        "y0": 235,
        "dy": 290,
        "rows": [row("Wait before its first word", first), row("Command written and ready to run", turn)],
        "small": ["M1 Ultra Mac Studio, 4-bit build, trained adapter loaded. Middle of %d requests." % first["trained"]["n"],
                  "On cloud servers both take about 2.3 seconds: there the manuals cost money, not time."],
    }


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("trained")
    ap.add_argument("--timing", default=os.path.join(here, "..", "..", "..", "study", "timing", "mac-trained-times.json"))
    ap.add_argument("--out", default=os.path.join(here, "manifest.json"))
    a = ap.parse_args()
    s_by, s_rows = load(a.stock)
    t_by, t_rows = load(a.trained)
    sb, tb = board(s_rows), board(t_rows)
    man = {
        "title": ["Same request. Same model.", "One read the manuals.", "One was trained on them."],
        "subtitle": "Inkling 2 Mini, five command-line tools, 200 requests it had never seen",
        "left_label": "Stock model + the manuals",
        "right_label": "Trained model, no manuals",
        "footer": "Replayed from the test logs. Playback speed is not model speed.",
        "takes": [],
        "stopwatch": stopwatch(a.timing),
        "scoreboard": {
            "heading": "200 requests neither had seen",
            "left_name": "Stock + manuals",
            "right_name": "Trained",
            "rows": [
                {"label": "Right first command (of %d)" % sb["first"][1], "left": int(sb["first"][0]), "right": int(tb["first"][0]), "max": sb["first"][1]},
                {"label": "Left alone when no tool was needed (of %d)" % sb["alone"][1], "left": int(sb["alone"][0]), "right": int(tb["alone"][0]), "max": sb["alone"][1]},
                {"label": "Prompt read before the first word", "left": sb["prompt"], "right": tb["prompt"], "max": sb["prompt"], "unit": "tokens"},
            ],
            "small": ["Ahead on all 3 training runs (108, 104, 112 against 102, 103). The gaps are small. Tools were a test fixture.",
                      "Full method and logs: github.com/shoemoney/tools-in-the-weights"],
        },
        "closing": ["Tools in the weights", "github.com/shoemoney/tools-in-the-weights"],
    }
    for rid, watch, extra in TAKES:
        s, t = s_by[rid], t_by[rid]
        assert s["request"] == t["request"]
        man["takes"].append({"id": rid, "request": s["request"], "watch": watch, "extra": extra,
                             "left": pane(s), "right": pane(t)})
    with open(a.out, "w") as f:
        json.dump(man, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
