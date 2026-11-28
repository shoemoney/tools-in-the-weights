"""Check routed/shared factor math against explicit selected dense deltas."""
import json
import mlx.core as mx
from apply_lora import expert_delta, LoRAExperts
import mlx.nn as nn
mx.random.seed(83)
errors=[]
for sort in (False,True):
 for shared_a,shared_b in ((True,False),(False,True),(False,False)):
    e,i,o,r,k=4,7,5,3,2
    a=mx.random.normal((1 if shared_a else e,r,i))
    b=mx.random.normal((1 if shared_b else e,o,r))
    x=mx.random.normal((2,3,1,1,i))
    idx=mx.array([[[0,3],[2,1],[1,3]],[[2,0],[3,1],[2,1]]])
    if sort:
        order=mx.argsort(idx.flatten())
        x=x.flatten(0,-3)[order//k]
        idx=idx.flatten()[order]
    got=expert_delta(x,idx,a,b,sort)
    aa=mx.broadcast_to(a,(e,r,i))[idx]
    bb=mx.broadcast_to(b,(e,o,r))[idx]
    # Materialize only tiny synthetic [out,input] deltas as an independent oracle.
    dense=bb@aa
    expected=x@dense.swapaxes(-1,-2)
    err=float(mx.max(mx.abs(got-expected)).item())
    assert err<2e-5,(sort,shared_a,shared_b,err)
    errors.append(dict(sorted=sort,shared_a=shared_a,shared_b=shared_b,max_error=err))

class ZeroBase(nn.Module):
    input_dims=7
    output_dims=10
    num_experts=4
    def __call__(self,x,indices,sorted_indices=False):
        return mx.zeros((*indices.shape,1,10))
idx=mx.array([[[0,3],[2,1],[1,3]],[[2,0],[3,1],[2,1]]])
x=mx.random.normal((2,3,1,1,7))
pairs=[(mx.random.normal((1,3,7)),mx.random.normal((4,5,3))) for _ in range(2)]
wrapper=LoRAExperts(ZeroBase(),pairs,1.0,True)
y=wrapper(x,idx)
for j,(a,b) in enumerate(pairs):
 expected=x@(b[idx]@a[0]).swapaxes(-1,-2)
 err=float(mx.max(mx.abs(y[...,j::2]-expected)).item())
 assert err<2e-5,err
 errors.append(dict(interleaved_row=j,max_error=err))
print(json.dumps(dict(passed=True,cases=errors),indent=1))
