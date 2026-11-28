# Unmerged Inkling 2 LoRA on MLX

Checked against the installed mlx-lm source (the `mlx_lm/` package of the branch with Inkling 2 support) on 2026-11-27. No package source or base-model files were edited. Adapter factors are cast from float32 to bfloat16; additions accumulate in float32 and return the base output dtype. Scale is alpha/r = 32/32 = 1.0. Quantized base weights remain untouched.

| Adapter suffix | MLX destination |
|---|---|
| `attn.wq_du` | `self_attn.q_proj` |
| `attn.wk_dv` | `self_attn.k_proj` |
| `attn.wv_dv` | `self_attn.v_proj` |
| `attn.wr_du` | `self_attn.r_proj` |
| `attn.wo_ud` | `self_attn.o_proj` |
| `attn.gate_attn` | `self_attn.gate_proj` |
| `mlp.experts.w1` | `mlp.experts.gate_up_proj` even rows (gate) |
| `mlp.experts.w3` | `mlp.experts.gate_up_proj` odd rows (up) |
| `mlp.experts.w2` | `mlp.experts.down_proj` |
| `language_model.lm_head` | top-level `lm_head` |

Layer prefix changes from `language_model.layers.N` to `model.language_model.layers.N`. There are 24 unique layers, indexed 0–23, and 48 visits: six prefix layers, twelve core layers visited three times, six suffix layers. A wrapper is installed once per unique layer and is reused on every visit. All 434 factors are consumed; there are 193 wrapped modules (24 × (6 attention + 2 expert projections) + head). Sink projection and router have no adapter factors.

`models/inkling2/layers.py:461–483`: Experts expand input with two singleton dimensions, optionally gather/sort routed token/expert pairs when indices.size >= 64, invoke gate_up_proj with those indices, take `[..., 0::2]` as gate and `[..., 1::2]` as up, apply softcapped SwiGLU, invoke down_proj with the same indices, then scatter/unsort. The wrapper leaves all these operations in place. It adds interleaved gate/up deltas before the activation and down delta after the original quantized down projection.

`layers/moe.py:98–114`: QuantizedSwitchLinear calls gather_qmm with transpose=True, rhs_indices=selected indices, sorted_indices propagated, and the original scales, bits, mode, and global_scale. Its conceptual weight layout is [expert, output, input], with the final input axis packed in the physical weight. The LoRA wrapper uses gather_mm on the transposed factors [expert, input, rank] and [expert, rank, output]. A leading expert dimension of 1 uses a shared ordinary matmul; a leading dimension of 128 uses rhs_indices gather_mm. It never broadcasts/materializes all dense expert deltas.

`models/inkling2/model.py:186–242`: lm_head belongs to the outer Model. Its delta is added before the model's final logit softcap and vocabulary truncation.

The service converter in `tinker_cookbook/weights/_adapter.py` and `weights/README.md` confirms that shared expert factors have a leading 1 and that w1/w2/w3 conventionally mean gate/down/up. The installed Inkling source supplies the model-specific interleaved layout, which differs from a concatenated gate/up layout.

`check_lora_math.py` independently compares shared-A, shared-B, fully per-expert, sorted and unsorted cases with explicit selected dense B@A matrices on tiny synthetic tensors. It also checks both interleaved row parities. Eight cases passed, largest absolute float32 discrepancy 1.91e-6. This supports the factor implementation; the 12-request behavioral check supplies end-to-end evidence. No claim of bitwise equivalence to the cloud BF16 base is made: the local base is quantized and cloud generation sampled at temperature 1.0 versus local greedy generation.

## Generation boundary and timings

Inkling may emit a thinking message ending in `<|end_message|>` and then start a second message containing the actual tool call. The final timing helper continues through thinking messages and stops at the first `<|end_message|>` after `<|content_invoke_tool_json|>`, or EOS. It retains every emitted token, including special tokens, in the result. This avoids confusing completion of a thinking message with completion of a tool call. The initial timing attempt exposed this issue; its timings were superseded by a corrected full paired run.

The `decode_tps` field is `(generated_tokens - 1) / (turn_seconds - first_token_seconds)`, while `generation_tps` retains mlx-lm's own reported rate. `time_decode_overhead.py` is a separate, controlled direct-forward probe: same 57-token d004 context, same 38 forced continuation inputs, fresh caches, one warmup plus three measured trials per arm. Its output distinguishes wrapper compute overhead from the different context lengths and output sequences in the end-to-end comparison. Peak memory is MLX's reported GPU allocation, not whole-machine resident memory. Runs are serial, on the existing Mac service host; no services were stopped or modified.
