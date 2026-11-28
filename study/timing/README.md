# The stopwatch: how long before the model starts writing

Measured 2026-11-27, after the study was finished. It is not part of the study's plans and belongs to no hypothesis.

## What was timed

The time from sending a prompt to the model's first word, for the two prompts the study compares:

- `adapter`: the trained model's prompt. One instruction and the request, about 60 tokens, no tool text.
- `manual`: the stock model's prompt. The same instruction, a `bash` tool and the five full manuals, about 5,200 tokens.

`prompts.json` holds both prompts as token ids for twelve requests of the third blind test, rendered by the same code the study used.

## On a Mac (`time_prompts.py`, results in `mac-times.json`)

Mac Studio, M1 Ultra, 64 GB. The 4-bit MLX build `mlx-community/Inkling-2-Mini-4bit`, MLX 0.32.5, the mlx-lm branch with Inkling 2 support (ml-explore/mlx-lm pull request 2086). The model is loaded and warmed up with two throwaway requests; every timed prompt is then read from its first token with nothing cached. Greedy decoding.

| Prompt | Tokens | Seconds to the first word: middle of 12, lowest, highest |
|---|---|---|
| `adapter` | 60 | 0.48, 0.41, 0.63 |
| `manual` | 5,198 | 8.77, 8.75, 9.13 |
| `manual`, manuals already cached | 5,198 | 0.26, 0.21, 0.46 |

The Mac read the long prompt at about 590 tokens a second. For the cached row the part of the prompt shared by every request (the instruction, the tool and the manuals) was read once and kept, and only the request was new.

What this does and does not time: the rows above time **reading the prompt**, on the stock weights. How long a prompt takes to read depends on its length, so the first row is the wait the trained model's prompt costs; it was not run with the adapter applied.

## On Tinker (`time_tinker.py`, results in `tinker-times.json`)

Each contestant's whole first turn, one request at a time, wall clock, the twelve requests twice: the trained adapter 2.41 s (middle of 24; 2.20 to 12.30), the stock model with the manuals 2.30 s (2.23 to 5.28). On server hardware the two are the same; the difference there is the price of the prompt tokens.

## Run it yourself

```bash
python time_prompts.py /path/to/Inkling-2-Mini-4bit prompts.json my-mac-times.json     # on an Apple Silicon Mac
python time_tinker.py prompts.json "$ADAPTER" my-tinker-times.json                     # needs TINKER_API_KEY
```
