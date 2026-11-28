"""Time validated unmerged LoRA + short prompt vs stock + full manuals.

Run from a folder holding the model, the adapter and prompts.json (README.md)
and run verify_trained.py first. One model object;
remove all wrappers for the stock arm. stream_generate creates a fresh KV /
convolution cache per request. Prompts are exact token-id lists, greedy.
"""
import argparse
import json
import statistics
import time
import mlx.core as mx
from mlx_lm import load
from apply_lora import apply_lora, set_adapter
from verify_trained import run, command


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',default='models/Inkling-2-Mini-4bit')
    ap.add_argument('--adapter',default='adapter')
    ap.add_argument('--prompts',default='prompts.json')
    ap.add_argument('--verification',default='mac-trained-verification.json')
    ap.add_argument('--out',default='mac-trained-times.json')
    args=ap.parse_args()
    gate=json.load(open(args.verification))
    assert len(gate['runs'])==12 and gate['right_tool']>=8, 'Behavioral gate not passed'
    assert all(r['turn_complete'] for r in gate['runs']), 'Incomplete verification turns'
    t=time.perf_counter()
    model,tok=load(args.model)
    patches=apply_lora(model,args.adapter)
    load_s=time.perf_counter()-t
    prompts=json.load(open(args.prompts))
    results=[]
    def summary():
        out=dict(model_dir=args.model,adapter_dir=args.adapter,load_s=load_s,
                 mlx=mx.__version__,dtype='bfloat16',scale=1.0,modules=len(patches),
                 verification=args.verification,
                 methodology='Two 8-token warmups per arm; fresh cache per request; trained arm then stock arm, same model object; stock wrappers removed; stop on end_message of first tool-call message (thinking messages continue) or EOS; greedy; max 256 tokens.',
                 peak_memory_gb=mx.get_peak_memory()/1e9,runs=results)
        for key in ('first_token_s','turn_s','decode_tps','generation_tps','prompt_tokens'):
            out[key]={}
            for arm in ('trained','manual'):
                v=[r[key] for r in results if r['arm']==arm]
                if v: out[key][arm]=dict(n=len(v),median=statistics.median(v),min=min(v),max=max(v))
        json.dump(out,open(args.out,'w'),indent=1)
        return out
    for arm in ('trained','manual'):
        set_adapter(patches,arm=='trained')
        for _ in range(2): run(model,tok,tok.encode('Say hello.'),max_tokens=8)
        for p in prompts:
            mx.synchronize()
            r=run(model,tok,p['adapter' if arm=='trained' else 'manual'])
            r.update(id=p['id'],request=p['request'],arm=arm,command=command(r['text']))
            results.append(r)
            summary()
            print(json.dumps({k:v for k,v in r.items() if k!='token_ids'}),flush=True)
    out=summary()
    assert len(results)==24 and all(r['turn_complete'] and r['command'] for r in results), 'Incomplete or missing tool calls'
    print(json.dumps({k:v for k,v in out.items() if k!='runs'}),flush=True)

if __name__=='__main__': main()
