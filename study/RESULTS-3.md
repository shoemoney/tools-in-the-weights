# Results, round three: fewer unrequested calls, answers that report the result, a third blind test

Run 2026-11-27. The plan is `PREREG-3.md`, committed (`1728d711`) before any round-three sampling, training or evaluation. Rounds one and two are `RESULTS.md` and `RESULTS-2.md`.

## What was tested

Round two's adapter (`v2`) made calls nobody asked for on some requests that need no tool, and after a search it often waved the results away. Round three trains a third adapter (`v3`, two seeds) on the earlier data with 200 of its answers repaired (183 in the training files, 17 in the validation files), plus 1,796 new conversations, half of which need no call.

The test is new: 200 requests, 140 that need a tool and 60 that need none, written from the five manuals by an author that never saw the generator or any training data.

## The third blind test

Intervals are Wilson 95%. A call is right when running it in the frozen test world prints what a reference command prints ("scored by execution"; the rules are in `world/README.md`). "Lenient about delivery" also counts a right command that arrived in the wrong wrapper, such as a call to a function named after the tool. "Rejected by the tool" counts, of the first calls that were actually run, those the tool refused as malformed.

| | v3 | v3, seed 1 | v2 | manual | manual-hint | native | bare |
|---|---|---|---|---|---|---|---|
| First command right, of 140 | **108 (77%, 70 to 83)** | 104 (74%, 66 to 81) | 103 (74%, 66 to 80) | 102 (73%, 65 to 80) | 92 (66%, 58 to 73) | 88 (63%, 55 to 70) | 0 |
| Same, lenient about delivery | 108 | 104 | 103 | 104 | 96 | 91 | 0 |
| First calls rejected by the tool | 6 of 134 | 11 of 137 | 10 of 138 | 1 of 129 | 4 of 119 | 1 of 125 | no calls |
| Right tool named, of 140 | 131 | 133 | 135 | 128 | 118 | 123 | 0 |
| No call when none was needed, of 60 | **60** | 57 | 56 | 48 | 47 | 50 | 59 |
| Wrote a note nobody asked for, of 60 | 0 | 0 | 0 | 1 | 0 | 1 | 0 |
| Answer reports the tool's output | 118 of 123 | 117 of 126 | 128 of 135 | 100 of 110 | 92 of 99 | 88 of 108 | none to check |
| Whole sequence exact, of 140 | 106 | 99 | 100 | 72 | 74 | 67 | 0 |
| Prompt tokens, first turn | 63 | 63 | 63 | 5,201 | 5,220 | 6,193 | 63 |
| Prompt tokens per request | 363 | 367 | 382 | 11,492 | 10,952 | 12,900 | 63 |
| List price for the 200 requests | $0.022 | $0.023 | $0.023 | $0.383 | $0.361 | $0.422 | $0.034 |

`manual` is the stock model with `bash` declared and the five full manuals. `manual-hint` adds the sentence asking for a short answer. `native` declares each tool as a function. `bare` is the stock model with the adapters' prompt. The baseline for the hypotheses is the stock arm with the most first commands right on this test, which is `manual`.

The stock arms often hit the 1,024-token turn limit after a right first call (manual 10 times, native 7, manual-hint 5), which lowers their whole-sequence and answer-check counts; the first-command score is not affected. Of 200 episodes the manual arm finished with an answer in 170 (12 cut off, 9 calls to a function it was not given, 4 double calls, 2 unparseable turns, 3 out of turns); `v3` in 197. The `bare` arm costs more than the adapters because nine of its answers ran to the full 1,024 tokens.

### The four planned questions

Differences are paired over requests, 10,000 bootstrap draws, seed 0.

| | Seed 0 | Seed 1 | Verdict |
|---|---|---|---|
| **H1.** `v3` minus the baseline, first command right | +4.3 points (-5.0 to +13.6) | +1.4 (-7.9 to +10.0) | **Not worse** (the low end is above -10). Not better. |
| H1 without the 26 `web_search` rows | -1.8 (-11.4 to +7.9) | -3.5 (-14.0 to +6.2) | No verdict planned. Without `web_search` the low end falls below -10 on both seeds, so "not worse" holds only with all five tools counted. In round two it held without that tool too (-7.8). |
| **H2.** `v3` minus `v2`, first command right | +3.6 (-3.6 to +10.7) | +0.7 (-6.4 to +7.9) | **No ground lost.** |
| **H3.** `v3` minus `v2`, no call when none was needed | +6.7 (+1.7 to +13.3) | +1.7 (-6.7 to +10.0) | **Fewer unrequested calls on seed 0** (60 of 60 against 56). **Not shown on seed 1** (57). |
| **H4.** `v3` minus `v2`, answer reports the output | 0.0 (-4.1 to +5.0) | -2.4 (-5.6 to 0.0) | **Not shown.** `v2` was already at 95% on this test (128 of 135). |

Reported with no claim attached, as planned:

- Without the 10 tool rows that share a five-word run (five words in a row) with earlier training data: `v3` minus the baseline +5.4 (-4.6 to +15.4); seed 1 +1.5 (-8.5 to +10.8).
- Rows that share a four-word run with `v3`'s training requests (50; the plan's count of 49 used rounds one and two only, this one adds supplement three): +2.0 (-10.0 to +14.0), seed 1 -6.0 (-20.0 to +8.0). Rows that share none (90): +5.6 (-6.7 to +17.8), seed 1 +5.6 (-5.6 to +17.8). On both seeds the lead over the manual is no larger on the familiar rows than on the rest, so there is no sign the adapter leans on familiar wording; the intervals are too wide to rule it out.
- `v3` minus the baseline on no call when none was needed: +20.0 (+10.0 to +30.0); seed 1 +15.0 (+3.3 to +26.7).
- `v2` minus the baseline, first command right: +0.7 (-7.9 to +9.3).
- Lenient about delivery, `v3` minus the baseline: +2.9 (-6.4 to +12.1).
- **Between the two seeds.** Seed 1 minus seed 0: -2.9 (-10.0 to +4.3) on first command and -5.0 (-11.7 to 0.0) on no-call requests; they disagree on 26 of the 140 tool rows. The two seeds differ by as much as `v3` and `v2` do on no-call requests. Every interval here covers the sampling of requests, not of training runs, and `v2` is a single run.

### By tool

First command right:

| Tool | Rows | v3 | v3, seed 1 | v2 | manual | manual-hint | native |
|---|---|---|---|---|---|---|---|
| `dateit` | 30 | 26 | 26 | 24 | 21 | 22 | 15 |
| `fetch_trending` | 28 | 19 | 18 | 20 | 23 | 19 | 20 |
| `memit` | 24 | 17 | 17 | 22 | 22 | 22 | 19 |
| `readit` | 32 | 26 | 25 | 20 | 24 | 20 | 22 |
| `web_search` | 26 | 20 | 18 | 17 | 12 | 9 | 12 |

- **Most of the adapters' lead is on `web_search`.** Seven of the manual arm's fourteen misses there are calls to a function it was not given, and two more did not parse. That is not the whole story: read leniently the manual arm still gets 14 of 26 against 20, and the native arm, which has the function, gets 12. The stock model also rewrites queries and drops or adds options.
- **`memit` fell from 22 to 17 on both seeds.** `v3` lost six rows `v2` had right (d016, d068, d070, d110, d160, d173) and gained one (d096). The misses are mixed-up option names: `--tags none` for an empty tag, `--tag garden weekend` for two tags, a `--tags` with no value, `memit list` where `memit stats` was asked for, and a tag filter the request named left off. On two rows both seeds turn a tag the person says they will add next into a search filter. The plan cannot say which training change did this.
- **`dateit` and `readit` rose** (24 to 26, 20 to 26), which is what the quoting and compound-duration examples were for.
- **The manual wins on two tools:** `fetch_trending` (23 against 19) and `memit` (22 against 17). `v3`'s `fetch_trending` misses are invented or misplaced options (`--min-chars`, `--count`, `-t`, a `--markdown` nobody asked for), two calls with the topic left out, one double call and one turn that did not parse.
- **Invented programs and skipped calls.** `v3` once called a program that does not exist (`bun buy 2 trucks 2 games`, counted as rejected); seed 1 invented `find_local` and `dateit trains`. `v3` answered four tool requests with no call (one asked for a tool's help) against two for `v2` and none for the manual arm, which may be a cost of the no-call training. In its favour: on tool requests `v2` saved a note nobody asked for twice, and neither `v3` seed did.

### Calls nobody asked for

`v3` (seed 0) answered all 60 no-tool requests without a call. Seed 1 missed three: `dateit capital Australia` for "what's the capital of Australia", `dateit unix` for "what does unix epoch mean in plain words", and one turn that did not parse. `v2` missed four.

The stock model with the manuals missed twelve. Ten are calls, most of them it looking for a way to do something it cannot do: `ls ~/Documents`, a search of the machine for a mail program or a music player, `memit find sister` when asked to phone a sister. One is a `memit add` on a request that begins "I want to remember", which is arguably a request to save. One is not a call at all: a limerick cut off at the 1,024-token limit. The harness plays a part: this arm is given a general `bash` tool and is never told that only five programs exist, so looking around with `ls` and `which` is what a shell agent would do. The adapter learned from examples that those are not its job.

No adapter wrote to the note store unasked on this test.

### Answers

By the automatic check, `v3` is no better than `v2` at reporting what the tool printed; `v2` was already at 95%. Reading the failures and the sample (`evidence3/answers-sample.md`, twenty answers per arm, written by `sample_answers3.py`) shows the check errs in both directions:

- On search questions the frozen world cannot answer, it fails a true statement that the results did not help. Asked how tall a mountain is, the made-up results name pages with no height in them, and "the result does not give the height" is marked a failure (`v2`, d180).
- It fails complete reports that add a caveat such as "fictional" or "couldn't verify": all seven of manual-hint's failures and four of manual's ten. This error falls mostly on the stock arms.
- It passes some answers that ignore the results (`v3`, d023: it calls the results unrelated, answers from its own knowledge, and passes).
- Two of `v3`'s five failures still wave real output away ("I don't have live web access", d040; the same after a news call, d086). The fault round three aimed at is rarer, not gone.

The measure cannot rank these arms, and the weak answers seen in round two may be partly the test world's doing.

## The earlier tests and the generated tests (secondary)

`v3`, seed 0 only. The two earlier blind tests are **seen**: their misses shaped the training data.

| Test | First command right | No call when none was needed | Before |
|---|---|---|---|
| Blind test one (seen) | 73 of 80 | 40 of 40 | `v2`: 71 of 80, 33 of 40 |
| Blind test two (seen) | 83 of 110 | 50 of 50 | `v2`: 86 of 110, 45 of 50 |
| Round one's generated test | 260 of 299 | 100 of 100 | `v2`: 258 of 299 |
| Supplement two's generated test | 126 of 160 | 40 of 40 | `v2`: 127 of 160 |
| Supplement three's generated test | 68 of 75 | 73 of 73 | `v2`: 55 of 75 and 66 of 73; manual: 41 of 75 and 42 of 73 |

Seed 0 made no unrequested call on any of the six tests (363 no-tool requests). Only 60 of those are on a blind test: the rest are seen or generated, and the 73 from supplement three's test come from the same generator as the no-call training data. Seed 1 was not run on the other five.

## Changes from the plan

1. **The stock arms were first run with the short manuals, by mistake.** The evaluator gives each tool's top-level help unless told to add every subcommand's help, and the first runs of manual, manual-hint and native were started without that setting (2,844 to 3,544 prompt tokens instead of 5,201 to 6,193). The short manual is the evaluator's default, and round one had already measured that the two differ. The order of events: the short-manual runs were scored at 14:13; both `v3` adapters were scored on the blind test at 14:42 and 14:43; the mistake was then found from the prompt size, and the full-manual runs were started at 14:43, after the adapters' scores existed. Only the manual setting changed: same code, same blind file. The full-manual runs were going to be used whatever they scored, and they are the ones in every table and hypothesis above. The plan's "each arm is run once" was broken for these three arms: the stock model was sampled twice on the blind file. The re-run raised the baseline from 94 to 102 and its no-call count from 42 to 48, both against the adapter. The mistaken runs are kept (`evidence3/blind3-manual-plain`, `evidence3/blind3-stock-hint`): first command right 94, 81 and 87 of 140. Against the short-manual arm `v3` would have looked 10.0 points ahead (0.0 to +20.0) instead of 4.3. The `bare` arm reads no manual and was not run again.
2. **The blind author** was Anthropic's Claude Sonnet 5.5, not a third company's model, as `PREREG-3.md` states with the reasons.
3. **Supplement three is 1,796 / 150 / 148 conversations, not 1,800 / 150 / 150.** Six conversations had no clean answer after six tries and were left out.
4. **The repair fixed 200 of 452 failing answers.** The other 252 failed three more tries and were left as they were, as planned. They stay in `v3`'s training data.
5. **The generated tests were not re-run for every arm.** `v3` ran on all three; `v2` and manual ran on supplement three's only. Earlier figures for the other two are quoted from round two.
6. **Seed 1 ran on the new blind test only.**

## What this does and does not show

- **Shown on a third blind test:** each round's adapter, with a prompt of about 65 tokens, has been not worse within ten points than the stock model reading about 5,200 tokens of manuals on that round's new blind test (`v1` on the first, one training run; `v2` on the second and `v3` on this one, two training runs each; tests written by two model families). The first adapter did not hold on the second test. On this test: 108 against 102, and 88 against 90 with `web_search` left out, where the ten-point margin is not met on either seed.
- **Not shown:** that training beats the manual. Round two's 12-point lead was 4 points here, inside the noise (3 points read leniently), and most of it is one tool.
- **Shown on one seed of two:** after round three's training (the repair and the supplement together), seed 0 made no unrequested call (60 of 60 here, 363 of 363 across every test that seed ran). The second seed got 57 of 60, which this test cannot tell from `v2`'s 56, and the gap between the two seeds is as large as the gap the claim rests on. Both seeds beat the manual arm by 15 to 20 points on this measure, as `v2` did; part of the manual arm's deficit is the general `bash` tool it is given.
- **Not shown:** better answers. The check had no room to move and errs in both directions.
- **A cost of the round:** `memit` got worse on both seeds (22 to 17 of 24). Why is not known; the misses are mixed-up option names.
- **Limits of this test.** Its author is the same model family as the first blind test's author, and 49 of its 140 tool requests share a four-word run with earlier training requests (24 of 110 on the second test). The split by wording above does not show the adapter leaning on that overlap, but the test is less independent than the second one. The kinds of no-tool request in the test and in the new training data were chosen by the same person.
- Everything round one and two could not show still stands: speed, search quality, reading comprehension, other tools.

## Addendum: a rerun from the reproduction guide (outside the plan)

Run 2026-11-27, after everything above was written. To check the public reproduction guide, its steps were followed from a clean checkout: one more training run of the round-three recipe (same data, same settings, seed 0) and one more pass of the third blind test for the stock model with the full manuals and for the new adapter. Every number above was known by then and the blind file had been read, so this is a check of the guide and one more look at the spread between runs. It belongs to no hypothesis and changes no verdict.

| | New adapter | Stock model with the full manuals, sampled again |
|---|---|---|
| First command right, of 140 | 112 | 103 |
| No call when none was needed, of 60 | 59 | 48 |
| Whole sequence exact, of 140 | 110 | 79 |
| First calls rejected by the tool | 4 of 139 | not recomputed |
| Finished with an answer, of 200 | 198 | 168 |
| Prompt tokens, first turn | 63 | 5,201 |
| List price for the 200 requests | $0.023 | $0.376 |

- New adapter minus the stock model on first command right: +6.4 points (-2.1 to +15.0); without the `web_search` rows 89 against 91, -1.8 (-11.4 to +7.9). On no-call requests: +18.3 (+8.3 to +30.0). Paired bootstrap, 10,000 draws, seed 0. The picture is the one above: level on first commands, ahead on leaving tools alone, and the lead on first commands is `web_search` (23 against 12).
- By tool, new adapter and stock: `dateit` 27 and 20, `fetch_trending` 19 and 25, `memit` 18 and 23, `readit` 25 and 23, `web_search` 23 and 12.
- Three training runs of the round-three recipe have now scored 108, 104 and 112 on first commands and 60, 57 and 59 on no-call requests. The stock model with the full manuals scored 102 and 103 on two samplings.
- Training took 37 minutes and cost $2.29 in trained tokens; each pass of the blind test took about a minute.
- Logs: `evidence3/guide-rerun/`.

## Cost

About $8 at list prices against a $30 cap: $0.30 for the repair, $0.58 for supplement three's answers, $2.29 for each training run, and about $2.40 for every evaluation including the mistaken runs.

## Files

- `PREREG-3.md`: the plan, with the blind file's hash.
- `blind3.jsonl`: the third blind test. `check_blind.py`: runs every reference command and lists weak rows.
- `analyse3.py`: every number above from the per-request logs; its output is `evidence3/analysis.txt`. `sample_answers3.py` writes the answers sample.
- `evidence3/`: per-request logs for every arm and test (gzipped), each run's summary, the supplement and repair manifests, supplement three's test requests, and `answers-sample.md`.
- Adapters: `v3` seed 0 and seed 1 are published at https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA (folders `v3-seed0/` and `v3-seed1/`).
