"""Unmerged Tinker Inkling 2 LoRA inference on the MLX quantized model.

A is [rank, input], B is [output, rank]. Expert tensors additionally have
an expert axis; size 1 means shared. No base weight is dequantized or edited.
MLX gate_up_proj rows are interleaved gate/up, NOT concatenated halves.
"""
import json
from pathlib import Path
import mlx.core as mx
import mlx.nn as nn

ATTENTION = dict(wq_du='q_proj', wk_dv='k_proj', wv_dv='v_proj',
                 wo_ud='o_proj', wr_du='r_proj', gate_attn='gate_proj')

class LoRALinear(nn.Module):
    def __init__(self, base, a, b, scale):
        super().__init__()
        assert a.ndim == b.ndim == 2 and a.shape[0] == b.shape[1]
        assert base.weight.shape[0] == b.shape[0]
        self.base, self.a, self.b, self.scale = base, a, b, scale

    def __call__(self, x):
        y = self.base(x)
        d = (x.astype(self.a.dtype) @ self.a.T) @ self.b.T
        return (y.astype(mx.float32) + self.scale * d.astype(mx.float32)).astype(y.dtype)


def expert_delta(x, indices, a, b, sorted_indices):
    # gather_mm follows exactly the batching/broadcasting of base gather_qmm.
    # Shared tensors stay shared; do not expand them over all experts/tokens.
    x = x.astype(a.dtype)
    if a.shape[0] == 1:
        z = x @ a[0].T
    else:
        z = mx.gather_mm(x, a.swapaxes(-1, -2), rhs_indices=indices,
                         sorted_indices=sorted_indices)
    if b.shape[0] == 1:
        return z @ b[0].T
    return mx.gather_mm(z, b.swapaxes(-1, -2), rhs_indices=indices,
                        sorted_indices=sorted_indices)

class LoRAExperts(nn.Module):
    def __init__(self, base, pairs, scale, interleave=False):
        super().__init__()
        self.base, self.pairs, self.scale, self.interleave = base, pairs, scale, interleave
        for a, b in pairs:
            assert a.ndim == b.ndim == 3 and a.shape[-2] == b.shape[-1]
            assert a.shape[0] in (1, base.num_experts)
            assert b.shape[0] in (1, base.num_experts)
            assert a.shape[-1] == base.input_dims
            assert b.shape[-2] * (2 if interleave else 1) == base.output_dims

    def __call__(self, x, indices, sorted_indices=False):
        y = self.base(x, indices, sorted_indices=sorted_indices)
        ds = [expert_delta(x, indices, a, b, sorted_indices) for a, b in self.pairs]
        d = mx.stack(ds, axis=-1).reshape(*ds[0].shape[:-1], -1) if self.interleave else ds[0]
        return (y.astype(mx.float32) + self.scale * d.astype(mx.float32)).astype(y.dtype)


def apply_lora(model, adapter_dir, dtype=mx.bfloat16, components=('attention','experts','head')):
    """Return (owner, attribute, original, wrapper) entries for reversible use."""
    adapter_dir = Path(adapter_dir)
    config = json.loads((adapter_dir / 'adapter_config.json').read_text())
    assert not config.get('use_rslora') and not config.get('use_dora')
    scale = config['lora_alpha'] / config['r']
    weights = mx.load(str(adapter_dir / 'adapter_model.safetensors'))
    used, patches = set(), []
    def pair(prefix):
        names = [prefix + '.lora_' + side + '.weight' for side in ('A', 'B')]
        assert not (set(names) & used)
        used.update(names)
        return tuple(weights[n].astype(dtype) for n in names)
    def patch(owner, name, wrapper):
        patches.append((owner, name, getattr(owner,name), wrapper))
        setattr(owner, name, wrapper)
    for i, layer in enumerate(model.model.language_model.layers):
        prefix = f'language_model.layers.{i}'
        for old, new in ATTENTION.items():
            a, b = pair(prefix + '.attn.' + old)
            base = getattr(layer.self_attn, new)
            assert a.shape[-1] == base.scales.shape[-1] * base.group_size
            if 'attention' in components:
                patch(layer.self_attn,new,LoRALinear(base,a,b,scale))
        experts = layer.mlp.experts
        gate, up, down = [pair(prefix + '.mlp.experts.' + n) for n in ('w1','w3','w2')]
        if 'experts' in components:
            patch(experts,'gate_up_proj',LoRAExperts(experts.gate_up_proj,[gate,up],scale,True))
            patch(experts,'down_proj',LoRAExperts(experts.down_proj,[down],scale))
    a, b = pair('language_model.lm_head')
    assert a.shape[-1] == model.lm_head.scales.shape[-1] * model.lm_head.group_size
    if 'head' in components:
        patch(model,'lm_head',LoRALinear(model.lm_head,a,b,scale))
    assert used == set(weights), f'Unmapped adapter tensors: {set(weights)-used}'
    mx.eval(model.parameters())
    print(f'LoRA: {len(used)} tensors, {len(patches)} modules, scale={scale}, dtype={dtype}', flush=True)
    return patches


def set_adapter(patches, enabled):
    """Remove wrappers completely for the stock arm; base objects are unchanged."""
    for owner, name, base, wrapper in patches:
        setattr(owner, name, wrapper if enabled else base)
