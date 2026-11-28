"""Controlled wrapper overhead: identical short context and forced continuation.

Runs only after time_trained.py completes. Uses direct one-token cached model
forwards to remove differences in generated text and context length between arms.
This is a compute probe, distinct from the end-to-end stream_generate timings.
"""
import json
import statistics
import time
import mlx.core as mx
from mlx_lm import load
from mlx_lm.models.cache import make_prompt_cache
from apply_lora import apply_lora,set_adapter

model,tok=load('models/Inkling-2-Mini-4bit')
patches=apply_lora(model,'adapter')
p=next(r for r in json.load(open('prompts.json')) if r['id']=='d004')
v=next(r for r in json.load(open('mac-trained-verification.json'))['runs'] if r['id']=='d004')
continuation=v['token_ids'][:-1]

def probe():
    cache=make_prompt_cache(model)
    logits=model(mx.array(p['adapter'])[None],cache=cache)
    mx.eval(logits)
    mx.synchronize()
    start=time.perf_counter()
    for token in continuation:
        logits=model(mx.array([[token]]),cache=cache)
        mx.eval(logits)
    elapsed=time.perf_counter()-start
    return dict(tokens=len(continuation),seconds=elapsed,tokens_per_second=len(continuation)/elapsed)

results=[]
for enabled in (True,False):
    set_adapter(patches,enabled)
    probe()
    for _ in range(3):
        r=probe();r['arm']='with_wrappers' if enabled else 'without_wrappers'
        results.append(r)
        print(json.dumps(r),flush=True)
medians={arm:statistics.median(r['tokens_per_second'] for r in results if r['arm']==arm)
         for arm in ('with_wrappers','without_wrappers')}
out=dict(method='Same 57-token d004 prompt, identical 38 forced continuation inputs, fresh caches, one warmup and three trials per arm; direct single-token forward + mx.eval(logits).',
         runs=results,median_tps=medians,
         throughput_reduction_pct=100*(1-medians['with_wrappers']/medians['without_wrappers']),
         per_token_time_increase_pct=100*(medians['without_wrappers']/medians['with_wrappers']-1),
         peak_memory_gb=mx.get_peak_memory()/1e9)
json.dump(out,open('mac-trained-overhead.json','w'),indent=1)
timing=json.load(open('mac-trained-times.json'))
timing['controlled_wrapper_overhead']=out
json.dump(timing,open('mac-trained-times.json','w'),indent=1)
print(json.dumps({k:v for k,v in out.items() if k!='runs'}),flush=True)
