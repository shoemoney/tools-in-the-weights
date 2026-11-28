"""Greedy first-turn behavioral gate, with special tokens retained."""
import argparse
import json
import re
import time
import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler
from apply_lora import apply_lora


def run(model, tok, ids, max_tokens=256):
    start = time.perf_counter()
    first, tokens, last = None, [], None
    tool_seen = False
    invoke_id = tok.convert_tokens_to_ids('<|content_invoke_tool_json|>')
    end_message_id = tok.convert_tokens_to_ids('<|end_message|>')
    generator = stream_generate(model, tok, prompt=ids, max_tokens=max_tokens,
                                sampler=make_sampler(temp=0.0))
    try:
        for r in generator:
            if first is None:
                first = time.perf_counter() - start
            tokens.append(r.token)
            last = r
            tool_seen = tool_seen or r.token == invoke_id
            if (tool_seen and r.token == end_message_id) or r.finish_reason:
                break
        elapsed = time.perf_counter() - start
    finally:
        generator.close()
    text = tok.decode(tokens, skip_special_tokens=False)
    return dict(first_token_s=first, turn_s=elapsed, generated=len(tokens),
                prompt_tokens=len(ids), generation_tps=last.generation_tps,
                decode_tps=(len(tokens)-1)/(elapsed-first) if len(tokens)>1 else None,
                prompt_tps=last.prompt_tps, peak_memory_gb=last.peak_memory,
                text=text, token_ids=tokens, finish_reason=last.finish_reason,
                turn_complete=(tool_seen and tokens[-1] == end_message_id) or last.finish_reason=='stop')


def command(text):
    marker = '<|content_invoke_tool_json|>'
    if marker not in text:
        return None
    try:
        obj,_ = json.JSONDecoder().raw_decode(text.split(marker,1)[1].lstrip())
        return obj['args']['command'] if obj.get('name')=='bash' else None
    except (ValueError,KeyError,TypeError):
        return None


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',default='models/Inkling-2-Mini-4bit')
    ap.add_argument('--adapter',default='adapter')
    ap.add_argument('--prompts',default='prompts.json')
    ap.add_argument('--reference',default='cloud-reference.json')
    ap.add_argument('--out',default='mac-trained-verification.json')
    ap.add_argument('--components',default='attention,experts,head')
    ap.add_argument('--limit',type=int,default=12)
    args=ap.parse_args()
    model,tok=load(args.model)
    patches=apply_lora(model,args.adapter,components=args.components.split(','))
    prompts=json.load(open(args.prompts))[:args.limit]
    refs={r['id']:r for r in json.load(open(args.reference))}
    results=[]
    for p in prompts:
        r=run(model,tok,p['adapter'])
        c=command(r['text']); expected=refs[p['id']]['first_call']
        r.update(id=p['id'],request=p['request'],command=c,cloud_command=expected,
                 exact_match=c==expected,
                 right_tool=c is not None and c.split()[0]==expected.split()[0])
        results.append(r)
        print(json.dumps(r),flush=True)
        out=dict(components=args.components,modules=len(patches),runs=results,
                 exact_matches=sum(x['exact_match'] for x in results),
                 right_tool=sum(x['right_tool'] for x in results),
                 peak_memory_gb=mx.get_peak_memory()/1e9)
        json.dump(out,open(args.out,'w'),indent=1)
    print(json.dumps({k:v for k,v in out.items() if k!='runs'}),flush=True)

if __name__=='__main__': main()
