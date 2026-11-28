"""Time the first turn of each contestant on Tinker: one request at a time, wall clock, nothing in parallel.

Usage: time_tinker.py prompts.json ADAPTER_PATH out.json
"""
import asyncio
import json
import statistics
import sys
import time

import tinker
from tinker_cookbook import model_info, renderers
from tinker_cookbook.tokenizer_utils import get_tokenizer

MODEL = "thinkingmachines/Inkling-2-Mini"


async def main(prompts_path, adapter_path, out_path):
    rows = json.load(open(prompts_path))
    tok = get_tokenizer(MODEL)
    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL), tok)
    service = tinker.ServiceClient()
    clients = {"adapter": await service.create_sampling_client(base_model=MODEL, model_path=adapter_path),
               "manual": await service.create_sampling_client(base_model=MODEL)}
    params = tinker.SamplingParams(max_tokens=1024, temperature=1.0, stop=renderer.get_stop_sequences())

    async def one(arm, ids):
        start = time.perf_counter()
        resp = await clients[arm].sample(prompt=tinker.ModelInput.from_ints(ids), num_samples=1, sampling_params=params)
        return time.perf_counter() - start, len(resp.sequences[0].tokens), tok.decode(resp.sequences[0].tokens)

    for arm in clients:  # warm-up, not counted
        await one(arm, rows[0][arm])
    runs = []
    for rep in range(2):
        for row in rows:
            for arm in ("adapter", "manual"):
                secs, n, text = await one(arm, row[arm])
                runs.append({"id": row["id"], "arm": arm, "rep": rep, "turn_s": secs, "prompt_tokens": len(row[arm]), "generated": n, "text": text[-160:]})
                print(f'{row["id"]} {arm:7s} {len(row[arm]):5d} tok in, {n:4d} out, {secs:6.2f} s', flush=True)
    out = {"turn_s": {a: {"n": len(v), "median": statistics.median(v), "min": min(v), "max": max(v)}
                      for a in clients for v in [[r["turn_s"] for r in runs if r["arm"] == a]]},
           "generated": {a: statistics.median([r["generated"] for r in runs if r["arm"] == a]) for a in clients}, "runs": runs}
    json.dump(out, open(out_path, "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("turn_s", "generated")}, indent=1))


asyncio.run(main(*sys.argv[1:4]))
