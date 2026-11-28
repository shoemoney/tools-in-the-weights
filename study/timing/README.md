# The stopwatch: how long before the model starts writing, and how long until the command is written

Measured 2026-11-27, after the study was finished. It is not part of the study's plans and belongs to no hypothesis.

## What was timed

Two moments, for the two setups the study compares:

- **First word**: from sending the prompt to the first token the model writes. That token can be the start of a thinking note, not of the command.
- **Command written**: from sending the prompt to the end of the model's first tool call.

The setups:

- `trained`: the trained adapter loaded on the model, with the adapter's prompt. One instruction and the request, about 60 tokens, no tool text.
- `manual`: the stock model with the same instruction, a `bash` tool and the five full manuals, about 5,200 tokens.

`prompts.json` holds both prompts as token ids for twelve requests of the third blind test, rendered by the same code the study used.

Everything below marked "Mac" ran on one machine: a Mac Studio, M1 Ultra, 64 GB, with the 4-bit MLX build `mlx-community/Inkling-2-Mini-4bit`, MLX 0.32.5 and the mlx-lm branch that supports Inkling 2 (ml-explore/mlx-lm pull request 2086). Greedy decoding. The adapter is `v3-seed0`, the one the study's headline numbers describe.

## Mac: the trained model against the stock model

Script `time_trained.py`, results in `mac-trained-times.json`.

| Setup | Tokens to read | First word, seconds | Command written, seconds | Writing speed, tokens a second |
|---|---|---|---|---|
| `trained` | 60 | 0.59 (0.50 to 0.63) | 2.77 (2.29 to 3.35) | 16.9 |
| `manual` | 5,198 | 8.78 (8.76 to 8.80) | 12.25 (10.84 to 14.64) | 23.0 |

Each number is the middle one of twelve requests, with the lowest and highest in brackets. The first word comes 14.9 times sooner and the finished command 4.4 times sooner.

How it was run: one copy of the model in memory; two throwaway requests before each setup; a fresh cache for every request, so every prompt is read from its first token; all twelve `trained` requests, then all twelve `manual` ones with the adapter taken off again. The clock stops when the first tool call's message ends. The stock model writes more before its call is finished (48 to 136 tokens, often a thinking note first) than the trained one (30 to 49).

Read these four points before quoting the numbers:

- **Nothing is cached.** With the manuals already in a prompt cache the stock model's first word comes in 0.26 seconds (see the last Mac section), sooner than the trained model's. The table above is the cold start, which is what an agent that runs a few times a day gets.
- **The adapter is not merged.** `apply_lora.py` adds the adapter's small matrices beside the 4-bit weights and leaves the weights alone. That costs writing speed: 16.3 tokens a second against 22.9 on identical tokens (`time_decode_overhead.py`, `mac-trained-overhead.json`). The cost is inside the 2.77 seconds.
- **The order was fixed and the Mac was not idle.** The `trained` requests all ran before the `manual` ones, on a machine that also runs other services. The spread within each setup is small, but this was not controlled.
- **One machine, twelve requests.** A different computer will give different seconds.

## Mac: does the adapter work there?

Script `verify_trained.py`, results in `mac-trained-verification.json`.

The adapters are Tinker's export and use Tinker's layer names. `apply_lora.py` maps them onto the MLX model; the mapping is written out in `MLX-LORA-MAPPING.md`. The evidence that the mapping is right is behaviour on the same twelve requests:

- The stock model given the short prompt never calls a tool: 0 of 12 (`mac-times.json`).
- With the adapter loaded it calls one on 12 of 12, and the program is the right one each time.
- 8 of the 12 commands are identical to the ones the same adapter wrote on Tinker (`cloud-reference.json`). The other four: `d009` has the same options in a different order, `d003` leaves out one flag, `d007` searches `solar` where the Tinker run searched `"solar power"`, and `d016` clears a tag with `--tag ""` where the Tinker run wrote `--tags none`.

This is a small check and not an accuracy test. The Mac runs a 4-bit copy with greedy decoding, and the Tinker run sampled the full model at temperature 1.0, so the two are not expected to agree word for word. Every accuracy number in the study comes from Tinker. `check_lora_math.py` tests the arithmetic of the expert layers on small made-up matrices; it does not test the name mapping.

## Mac: reading the prompt only, and the cached case

Script `time_prompts.py`, results in `mac-times.json`. This earlier run used the stock weights for every row. In its results the arm named `adapter` is the adapter's short prompt on the stock model, with no adapter loaded.

| Prompt | Tokens | Seconds to the first word: middle of 12, lowest, highest |
|---|---|---|
| short (`adapter`) | 60 | 0.48, 0.41, 0.63 |
| `manual` | 5,198 | 8.77, 8.75, 9.13 |
| `manual`, manuals already cached | 5,198 | 0.26, 0.21, 0.46 |

The Mac read the long prompt at about 590 tokens a second. For the cached row the part of the prompt shared by every request (the instruction, the tool and the manuals) was read once and kept, and only the request was new.

## On Tinker

Script `time_tinker.py`, results in `tinker-times.json`. Each contestant's whole first turn, one request at a time, wall clock, the twelve requests twice: the trained adapter 2.41 seconds (middle of 24; 2.20 to 12.30), the stock model with the manuals 2.30 seconds (2.23 to 5.28). On server hardware the two are the same; the difference there is the price of the prompt tokens.

## Run it yourself

On an Apple Silicon Mac with about 22 GB of memory free, in an empty folder holding the files of this directory:

```bash
python3 -m venv venv
venv/bin/pip install "mlx-lm @ git+https://github.com/jundot/mlx-lm.git@e2b5bbd3bd9d186dea895e60802aa765e70b9d93"
venv/bin/hf download mlx-community/Inkling-2-Mini-4bit --local-dir models/Inkling-2-Mini-4bit
venv/bin/hf download shoemoney/Inkling-2-Mini-five-tools-LoRA --include "v3-seed0/*" --local-dir .
mv v3-seed0 adapter

venv/bin/python verify_trained.py            # does the adapter work here? writes mac-trained-verification.json
venv/bin/python time_trained.py              # the table above; writes mac-trained-times.json
venv/bin/python time_decode_overhead.py      # what the unmerged adapter costs in writing speed
venv/bin/python time_prompts.py models/Inkling-2-Mini-4bit prompts.json my-mac-times.json
```

The model download is 16 GB and the adapter 1.5 GB. For Tinker, with `TINKER_API_KEY` set and the study's Python environment:

```bash
python time_tinker.py prompts.json "$ADAPTER" my-tinker-times.json
```
