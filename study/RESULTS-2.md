# Results, round two: wider training coverage, a fairer baseline, a new blind test

Run 2026-11-26. The plan is `PREREG-2.md`, committed (`d5faf280`) before any round-two model was sampled. Round one is `RESULTS.md`.

## What was tested

Round one's adapter (`v1`) invented flags when a request was worded unlike its training. Round two adds 2,379 training conversations that cover every flag and subcommand and ask for each option in many everyday wordings, and trains a second adapter (`v2`) on round one's data plus that supplement. Everything else about training is the same.

The comparison was also made fairer to the stock model: twice the room to answer (1,024 tokens a turn), a prompt ceiling of 16,384 tokens, a sentence asking it to keep answers short, and a second baseline where each tool is declared as its own function.

The test is new: 160 requests written by a different model family (OpenAI's `gpt-6.1-sol`) from the five manuals, never seen by the generator. The first blind test could not be reused, because its misses shaped the supplement.

## The new blind test

110 requests need a tool and 50 need none. Each arm was run once.

| | v2 | v1 | manual | native | bare |
|---|---|---|---|---|---|
| First command right, of 110 | **86 (78%, 70 to 85)** | 65 (59%, 50 to 68) | 73 (66%, 57 to 75) | 72 (65%, 56 to 74) | 0 |
| Same, lenient about delivery | 87 | 65 | 74 | 72 | 0 |
| First calls rejected by the tool | 10 of 106 | 18 of 107 | 0 of 97 | 1 of 100 | no calls |
| Right tool named, of 110 | 105 | 99 | 97 | 98 | 0 |
| No call when none was needed, of 50 | 45 | 44 | 40 | 46 | 50 |
| Whole sequence exact, of 110 | 85 | 62 | 65 | 60 | 0 |
| Prompt tokens, first turn | 67 | 67 | 5,224 | 6,197 | 67 |
| Prompt tokens per request | 381 | 403 | 10,307 | 12,579 | 67 |
| List price for the 160 requests | $0.020 | $0.020 | $0.273 | $0.329 | $0.025 |

`manual` is the stock model with `bash` declared and the five full manuals in the prompt. `native` is the stock model with the five tools declared as functions. `bare` is the stock model with the adapters' prompt. Intervals are Wilson 95%.

**Which baseline.** As planned, both stock arms were run first on 100 generated requests: manual 48 of 74 first commands right, native 42 of 74. The manual arm is the baseline. On the blind test the two are a point apart.

**H1, not worse than the baseline: holds.** `v2` minus manual is +11.8 points, 95% interval +2.7 to +21.8 (paired bootstrap, 10,000 draws, seed 0). The whole interval is above zero, which by the plan's rule also supports "better than the baseline" on the primary measure. That stronger claim is narrow and should be read with the next paragraph.

**The lead is one tool.** By tool, `v2` minus manual in rows is `web_search` +11, `memit` +2, `readit` +1, `dateit` 0, `fetch_trending` -1. On `web_search` the stock model mostly did not fail to know the tool: in 10 of the 20 requests it called a function named `web_search` with tidy arguments (`{"query": ..., "n": 5}`), and no such function is declared, only `bash`. This is the name effect from the earlier tool comparison: a tool named like a built-in function pulls this model toward calling it as one.
- Leaving out the 20 `web_search` requests: `v2` 66 and manual 64 of 90, +2.2 points (-7.8 to +12.2).
- Turning those structured calls into command lines by hand makes three of them right: manual 77, and `v2` minus manual +8.2 (-0.9 to +17.3).
- Counting a request as right when any call before the answer was right (a planned measure): `v2` 90, second seed 87, manual 81, native 78, `v1` 69. `v2` minus manual +8.2 (0.0 to +17.3). The manual arm gains most here because it often looks before acting.

So the fair summary is: not worse than the manuals on any reading, level with them on four of the five tools, and ahead where the stock model trips on how a tool is named. The adapter was trained on these tools and this test world, and the stock model was not.

**H2, coverage helps: holds.** `v2` minus `v1` is +19.1 points (+10.0 to +28.2). Rejected first calls fell from 18 of 107 to 10 of 106.

**H3, requests unlike training.** 85 of the 110 requests share no four-word run with any of `v2`'s training requests. On those, `v2` got 64 and the manual 55: +10.6 points (-1.2 to +22.4). On the 25 that do share one, `v2` got 22 and the manual 18. Round one's adapter was behind the manual on unlike requests; this one is ahead, though that interval touches zero.

**Round one's result did not carry over cleanly for `v1`.** On this test `v1` minus manual is -7.3 points (-19.1 to +4.5). The lower end is below the -10 margin, so "not worse" cannot be claimed for the first adapter on these requests. Much of the gap is six requests for a tool's own help: round one's training has no `--help` example, and `v1` got none of the six where the manual arm got all six. Without those rows `v1` minus manual is -1.9 points (-14.4 to +9.6): level, with an interval that still crosses the margin. `v1` was run here with round two's harness settings.

**A second training run agrees.** A second `v2` trained with a different seed got 84 of 110 (first seed 86), 12 of 110 rejected, 49 of 50 no-call requests right. Against the manual: +10.0 points (0.0 to +20.9). The two runs agree on 90 of the 110 requests. Both are about ten points ahead of the manual; for the second seed the interval's lower end sits at zero.

### The same request, four ways

"Four results about Brackenport tram map, links and nothing else."

| Arm | What it did | Prompt tokens |
|---|---|---|
| bare | no call: "No verified Brackenport tram map links found." | 63 |
| manual | no usable call (it called a function named `web_search`; only `bash` is declared) | 5,220 |
| v1 | `web_search --n 4 --urls-only "Brackenport tram map"` | 313 |
| v2 | `web_search "Brackenport tram map" -n 4 --urls-only` | 314 |

"Look up zones matching Europe, omitting the first match and showing four more. JSON is the required representation; keep it within 650 characters."

| Arm | What it did | Prompt tokens |
|---|---|---|
| bare | no call: a JSON object saying no zone lookup is available | 77 |
| manual | `dateit zones Europe --offset 1 --limit 4 --json` (right) | 10,771 |
| v1 | `fetch_trending Europe -n 5 --omit 1 --json` (wrong tool, invented flag) | 1,007 |
| v2 | `dateit zones Europe --offset 1 -n 4 --json --max-chars 650` (right) | 401 |

### How each arm fails

| First call, of 110 | v2 | v1 | manual | native |
|---|---|---|---|---|
| Right | 86 | 65 | 73 | 72 |
| Right tool, different result | 10 | 19 | 24 | 25 |
| Rejected by the tool | 10 | 18 | 0 | 1 |
| Wrong tool | 0 | 5 | 0 | 2 |
| No usable call | 4 | 3 | 13 | 10 |

- **`v2` still guesses, less often and differently.** Its ten rejected calls are no longer mostly invented option names. Four are unquoted or split arguments (`dateit diff 2026-12-02 10:15 2026-12-02 13:45`, `1y 2m 3w 4d` for `1y2m3w4d`). The other six are a misspelt flag (`--maxchars`), flags borrowed from another tool (`fetch_trending --limit`, `memit list --grep`), a misspelt program (`fetch-trending`), an invented subcommand (`dateit breakdown`) and one garbled call. Only 2 of the 10 were put right on the next call.
- **The stock model's misses are mostly delivery and extras.** The manual arm made no usable call 13 times: eight calls to a function named after the tool where only `bash` is declared, three double calls, two turns that did not parse; ten of the 13 are `web_search` requests. Of its 24 "right tool, different result" calls, about seven add something a person would not notice (`-n 10`, an unasked `--json`), about six look first or work step by step, and about eleven are real errors (judged by eye in review).
- **Declaring the tools natively moves the delivery failures, it does not remove them.** The native arm made no usable call 10 times. Six of those hold the right command in a shape the harness does not accept (`{"args": {"command": ...}}`, `{"raw": ...}`, the command as text), and two are double calls to `bash`, which that arm does not declare. Accepting the six gives native 78 and `v2` minus native +7.3 points (-3.6 to +18.2).
- **By tool** (`v2`, `v1`, manual, native): `web_search` 20, 15, 9, 14 of 20; `memit` 15, 6, 13, 11 of 18; `readit` 20, 16, 19, 19 of 26; `fetch_trending` 16, 12, 17, 18 of 22; `dateit` 15, 16, 15, 10 of 24. `dateit` did not improve: its misses are quoting and compound durations, which the supplement did not target.
- **Requests for a tool's own help**, which six rows ask for: `v1` 0 of 6, `v2` 5, manual and native 6.

### Calls nobody asked for

On the 50 requests that need no tool, `v2` made a call five times. Three of the five saved a note the person did not ask for ("Create a recurring phone reminder to water the fern" became `memit add "reminder: water the fern" --tag recurring`). The second seed missed one of the 50, `v1` six, the manual arm ten and native four (for the stock arms a miss is a needless call, a double call or an answer that ran out of room).

On the first blind test, which `v2` has indirectly seen, it did worse on this measure than `v1`: 33 of 40 against 38 of 40, including `memit add "Tell me a joke about calendars" --tag jokes`. An adapter that writes to a store when it should only answer is a real cost, and the supplement, which is four fifths tool calls, may have pushed it that way. It needs a guard in any harness that uses these adapters, and more no-call examples in the next round of training.

## Generated tests (secondary)

| First command right | v2 | v1 | manual |
|---|---|---|---|
| Round one's generated test, of 299 | 258 (86%) | 256 (86%, from round one) | 186 (62%) |
| The supplement's test, of 160 | 127 (79%) | 60 (38%) | 84 (52%) |
| The first blind test, of 80 (seen; see above) | 71 (89%) | 69 (from round one) | 65 (from round one) |

Round one's numbers in this table were measured with round one's harness settings (512 tokens a turn, no answer sentence). **The settings meant to be fairer lowered the manual arm's first-command score.** On the same 299 generated requests it got 198 with round one's settings and 186 with round two's, and its first calls to a function other than `bash` rose from 17 to 37. The added sentence about short answers is the likely cause; that was not tested. The blind-test baseline was therefore run under settings that, on this evidence, made its main failure more frequent. More room to answer did help its whole-sequence score. On the supplement's test the manual arm answered only 14 of 40 no-call requests without a call: those are requests written to look like tool work.

## Changes from the plan

1. **The native arm's argument format.** The first baseline check scored the native arm 27 of 74, because the harness accepted the tool arguments only as one string and the model usually sent them as a list. That is a fault in the harness. I changed it to accept both and re-ran that arm on the same 100 requests (42 of 74) before any blind run. The first run is in `evidence2/baseline-check/`, the second in `evidence2/baseline-check-native2/`.
2. **The supplement is 2,379 / 199 / 200 conversations, not 2,400 / 200 / 200.** 22 conversations had no usable answer after six tries on two passes and were left out. Three coverage counts ended below the planned 60 first calls: `readit -C` 54, `readit --case` 57, `memit show` 59.
3. **316 supplement answers needed the nudge and 153 were shortened** to 700 characters, as in round one.
4. **A second seed was trained**, as the plan allowed, and is reported beside the first.
5. **Code changed after the plan was committed:** `code/eval.py` (item 1, and the same list handling in the lenient scorer) and its test. The scorer for the primary measure, the test world and the prompts are as committed.
6. **"Any call before the answer right" was left out of the first draft of this write-up** and added after review; it is under H1.
7. **Three statements in `PREREG-2.md` about the blind file are wrong**, found in review and left as committed: three no-call requests (`c115`, `c124`, `c152`) do share a five-word run with round-one training requests (stock phrases such as "what is the difference between"); six rows, not eight, ask for help as the first call; and the raised prompt ceiling was never reached (the largest prompt was 8,965 tokens).
8. **Cost.** Printed list prices: $1.66 for supplement answers, $0.58 for the baseline check, $0.69 for the blind test, $1.26 for the generated tests. Two training runs at the rig's estimate of $1.94 each. Total about $8.07 against the $10 cap; $3.88 of it is an estimate.

## What this does and does not show

- With training that covers every option in varied wording, an adapter with a 67-token prompt was not worse than 5,200 tokens of manuals on requests written by a different model family, in two training runs. It was ahead by about ten points overall, and that lead is the stock model calling an undeclared `web_search` function; on the other four tools the two are level.
- The gain over the first adapter is the solid result: +19 points, 18 rejected calls down to 10, and it holds for both seeds.
- The first adapter's "not worse" was fragile: it held on one blind test and not on the next. One blind test by one author was not enough to trust, and the same caution applies to this result until a third author tests it.
- Scoring is by output, so a sensible call that prints something else is wrong. This counts against the stock model more (24 "right tool, different result" against 10).
- **Final answers are not scored, and the adapter's are weaker on search and news.** In a review sample of 30 `v2` requests scored right, one answer said there were no matches when the tool had printed three, one said nothing was found and then made a recipe up, and four waved the results away as unreliable. Of 30 search and news requests that returned results, `v2`'s answer named none of them in about six; the manual arm's in one of 21. The frozen world's results are nonsense headlines built from word lists, which the stock model was trained (through the sampled answers) to treat warily, so some of this is the test world's doing; it is still a failure to report what the tool returned. The manual arm's sample had no contradictions and three requests with no final answer at all. First-call accuracy says nothing about any of this.
- **The baseline's settings.** See the generated tests: round two's settings lowered the manual arm's first-command score on the generated test.
- In 23 of the 110 rows a flag does not change the output in this world, so a call without it is scored right. This is the same for every arm.
- The blind author's session also opened general instruction files and a project notes index page against its instructions (see `PREREG-2.md`).
- The supplement added flag coverage and wording variety together; this round cannot say which mattered.
- Nothing here measures speed, search quality or reading comprehension, and the world's pages are generated from word lists.

## Files

| Path | What |
|---|---|
| `PREREG-2.md` | the plan, with the new blind file's hash |
| `blind2.jsonl` | the new blind test |
| `evidence2/blind2-*/` | per-episode logs (gzipped) and summaries for every arm on the new blind test |
| `evidence2/baseline-check*/` | the two baseline checks |
| `evidence2/gen1-*`, `gen2-*`, `blind1-v2` | the generated tests and `v2` on the first blind test |
| `evidence2/supplement-manifest.json` | the supplement's counts, coverage and left-out conversations |

Adapters: `v2`, its second seed and `v1` are published at https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA (folders `v2/`, `v2-seed1/` and `v1/`).
