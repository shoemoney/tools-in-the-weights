"""Time how long the stock Inkling 2 Mini takes to start writing after a short prompt (about 60 tokens)
and after a long one (about 5,200 tokens). No adapter is loaded here; time_trained.py times the trained model.

Usage: time_prompts.py MODEL_DIR prompts.json out.json
prompts.json holds, per request, the exact token ids of the two prompts used in the study:
"adapter" (one instruction, no tool text) and "manual" (the same instruction plus the five manuals and a bash tool).
For those two arms nothing is cached between requests: every prompt is read from its first token.
A third arm, "manual-cached", then times the long prompt with the part every request shares
(the instruction, the tool and the manuals) already read and kept, so only the request is new.
"""
import copy
import json
import statistics
import sys
import time

import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.models.cache import make_prompt_cache
from mlx_lm.sample_utils import make_sampler

model_dir, prompts_path, out_path = sys.argv[1:4]
t0 = time.perf_counter()
model, tok = load(model_dir)
load_s = time.perf_counter() - t0
rows = json.load(open(prompts_path))
sampler = make_sampler(temp=0.0)


def run(ids, max_tokens=160, cache=None):
    start = time.perf_counter()
    first, text, last, n = None, "", None, 0
    for r in stream_generate(model, tok, prompt=ids, max_tokens=max_tokens, sampler=sampler, prompt_cache=cache):
        if first is None:
            first = time.perf_counter() - start
        text += r.text
        last, n = r, n + 1
    return {"first_token_s": first, "turn_s": time.perf_counter() - start, "generated": n, "prompt_tokens": len(ids),
            "prompt_tps": last.prompt_tps, "generation_tps": last.generation_tps, "text": text}


# warm-up: two throwaway requests so kernels are compiled and the weights are in memory
for _ in range(2):
    run(tok.encode("Say hello."), max_tokens=8)

results = []
for row in rows:
    for arm in ("adapter", "manual"):
        r = run(row[arm])
        r.update(id=row["id"], request=row["request"], arm=arm)
        results.append(r)
        print(f'{row["id"]} {arm:7s} prompt {r["prompt_tokens"]:5d} tok  first token {r["first_token_s"]:6.2f} s  turn {r["turn_s"]:6.2f} s  '
              f'({r["prompt_tps"]:.0f} tok/s reading, {r["generation_tps"]:.0f} tok/s writing)  {r["text"][:70]!r}', flush=True)

# the manuals already read and kept in memory: only the request is new
cached = []
try:
    a, b = rows[0]["manual"], rows[1]["manual"]
    shared = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
    base = make_prompt_cache(model)
    model(mx.array(a[:shared])[None], cache=base)
    mx.eval([c.state for c in base])
    for row in rows:
        r = run(row["manual"][shared:], cache=copy.deepcopy(base))
        r.update(id=row["id"], arm="manual-cached", prompt_tokens=len(row["manual"]), new_tokens=len(row["manual"]) - shared)
        cached.append(r)
        print(f'{row["id"]} manual, manuals cached: first token {r["first_token_s"]:6.2f} s  {r["text"][:60]!r}', flush=True)
except Exception as exc:  # noqa: BLE001
    print("cached run not available:", repr(exc))


def summary(arm, key, rows_):
    v = [r[key] for r in rows_ if r["arm"] == arm]
    return {"n": len(v), "median": statistics.median(v), "min": min(v), "max": max(v)} if v else None


out = {"model_dir": model_dir, "load_s": load_s, "mlx": mx.__version__,
       "first_token_s": {a: summary(a, "first_token_s", results + cached) for a in ("adapter", "manual", "manual-cached")},
       "turn_s": {a: summary(a, "turn_s", results + cached) for a in ("adapter", "manual", "manual-cached")},
       "prompt_tokens": {a: summary(a, "prompt_tokens", results) for a in ("adapter", "manual")},
       "runs": results + cached}
json.dump(out, open(out_path, "w"), indent=1)
print(json.dumps({k: out[k] for k in ("load_s", "first_token_s", "turn_s", "prompt_tokens")}, indent=1))
