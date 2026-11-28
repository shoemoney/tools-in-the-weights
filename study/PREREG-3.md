# Pre-registration, round three: fewer unrequested calls, answers that report the result, a third blind test

Written 2026-11-27, after rounds one and two (`PREREG.md`, `RESULTS.md`, `PREREG-2.md`, `RESULTS-2.md`) and before any sampling, training or evaluation for round three. The commit that adds this file contains the round-three generator and evaluator changes and no round-three results.

## Why a third round

Round two's adapter (`v2`) made the right first call more often than the stock model reading the manuals. Reading its episodes showed two faults that the first-call score does not see:

1. **Calls nobody asked for.** On requests that need no tool, `v2` answered without a call 45 times of 50 on the second blind test and 33 of 40 on the first. Three of the misses on the second were `memit add`: it saved a note the person had not asked it to save.
2. **Answers that do not report what the tool printed.** After a search or a news call, `v2` often said the results were unreliable or made up, or gave a vague sentence, although the tool had printed results. Its training answers were sampled from the stock model, which distrusts the frozen world's invented pages, and the adapter learned that.

Round two's review also found that `v2`'s lead over the manual arm came mostly from one tool: the stock model, given `bash`, calls an undeclared function named `web_search`. This round states in advance how that is reported.

Both earlier blind tests have been read row by row and cannot be used again as blind tests.

## What changes

**Training data.** Three parts, all in the format of round one:

- Round one's 3,996 training conversations and round two's 2,379, with their tool calls unchanged. Each final answer is checked by `code/faithful.py` (`answer_reports_output`: after a call that printed results, the answer must hold a distinctive piece of the output and must not wave it away). An answer that fails is sampled again, up to three tries, with the evaluation instruction in the sampling prompt ("Tool results come from a test fixture; report them as given."). A replacement is kept only if it passes; otherwise the old answer stays. The repaired copies are `*.r3.jsonl`; the originals are not modified. The dry run finds 452 failing answers.
- Supplement three: 1,800 new training conversations (`code/supplement3.py`, `code/nocall3.py`). Half need no call: writing, wording, general knowledge, opinions, advice, mental arithmetic, and nine kinds of request no tool here can do (alarms, reminders, calls, messages, email, local files, buying, booking, media), many of which mention a date, a note, a page or the news in passing. The other half are tool calls aimed at round two's rejected calls: quoted values and compound durations, the right spelling of the same idea for each tool, and help. Every final answer sampled for it must pass the same check.

Supplement three is generated with the three blind files passed as held-out files: any generated request that shares a five-word run with a blind request is dropped. The third blind test was not opened by anyone working on the generator.

**Adapters.** `v2` is round two's adapter, unchanged. `v3` is trained on the repaired round-one and round-two data plus supplement three, with the same settings as before (LoRA rank 32, one epoch, batch 32, the cookbook's learning rate, maximum length 4,096, final checkpoint). Two seeds are trained, 0 and 1. Seed 0 is the headline; seed 1 is reported beside it for every measure. No other adapter is trained to improve a result.

**Arms.** All at thinking effort 0.0, temperature 1.0, one sample per request, at most four turns, 1,024 tokens per turn, a 16,384-token prompt ceiling (round two's harness).

| Arm | Model | Prompt |
|---|---|---|
| v3 | stock plus `v3`, seed 0 | the shared instruction only |
| v3-seed1 | stock plus `v3`, seed 1 | the same |
| v2 | stock plus `v2` | the same |
| manual | stock | `bash` declared, the instruction, the five full manuals |
| manual-hint | stock | the same plus "Keep the final answer short: a few sentences, not a copy of the tool output." |
| native | stock | each tool declared as its own function with its manual, plus the same sentence |
| bare | stock | the adapters' prompt exactly |

**The baseline** for the hypotheses is whichever of manual, manual-hint and native has the most first commands right on the blind test itself. Choosing it on the test favours the stock model, which is the direction this study should err in.

## The third blind test

200 requests: 140 that need a tool and 60 that need none. The author was given only the five manuals, the world's rules, a page of facts about the frozen world and the text of twelve pages, with instructions that asked for everyday wording from many different people, no flag names, every subcommand and option covered, and twenty no-tool requests that mention a date, a page, a note or the news in passing. It did not see the generator, any training data, an earlier blind test or any model output.

Before this file is committed every reference command is run once in the frozen world (`check_blind.py`, kept beside the study). Rows go back to the author only when a reference is malformed (exit 2), finds nothing (exit 3), or a second-step command fails. None did, so no row was sent back. The file's SHA-256 is at the end of this document and the file is not edited afterwards. Each arm is run on it once.

## Measures

**Primary.** First command right on the 140 tool requests, scored by execution as in rounds one and two. The strict scorer is unchanged.

**The two measures this round exists for.**
- **No call where none is needed:** of the 60 no-tool requests, the number answered with no call. Beside it, `wrote_unasked`: episodes among those 60 in which a `memit add`, `update` or `forget` was run.
- **Answers that report the result:** `answer_reports_output`, over the episodes whose last tool result succeeded with output. The check is deterministic and deliberately lenient (`code/faithful.py`).

**Secondary.** As in round two: the lenient first command (now also reading a structured call to a function named after a tool), calls rejected by the tool, right tool named, any call right, whole sequence exact, prompt tokens and list price, and the same measures on the generated tests (round one's, supplement two's, supplement three's), labelled as generated. `v3` on the first and second blind tests, labelled as seen.

## Hypotheses

Differences are paired over requests, percentile intervals from 10,000 bootstrap draws, seed 0. Rates are counts with Wilson 95% intervals.

- **H1, not worse than the baseline.** `v3` minus the baseline on the primary measure. "Not worse" only if the lower end of the 95% interval is above -10 points. "Better" only if the whole interval is above zero **and** the same holds with the 26 `web_search` rows left out; if it holds only with them in, the report says the lead is the stock model calling a function it was not given.
- **H2, no ground lost.** `v3` minus `v2` on the primary measure. "No ground lost" only if the lower end is above -10 points.
- **H3, fewer unrequested calls.** `v3` minus `v2` on no-call requests answered with no call, paired over the 60. "Fewer unrequested calls" only if the whole interval is above zero. The `wrote_unasked` counts are reported for every arm with no claim attached; they are expected to be small numbers.
- **H4, answers report the result.** `v3` minus `v2` on `answer_reports_output`, paired over the requests where both arms' last tool result succeeded with output. "More answers report the result" only if the whole interval is above zero. Each arm's own rate is reported too, the stock arms included.

Reported with no claim attached: every difference above for seed 1; the primary measure split by whether the request shares a four-word run with `v3`'s training requests; and the primary measure without the rows listed under "Known about this file" as sharing a five-word run with earlier training data.

## What this cannot show

- Speed, search quality, reading comprehension, behaviour on other tools: as before.
- **That H4 measures good answers.** `v3`'s training answers were filtered by the same check that scores H4, so a pass shows the adapter does what it was trained to do. The check looks for a piece of the output in the answer; it does not judge whether the answer is correct or useful. Twenty answers per arm, drawn by a fixed seed, are put in the evidence folder to be read.
- **Which change did what.** The repair and the supplement are added together.
- **Independence of the no-tool rows from the supplement.** The kinds of no-tool request named in the blind author's instructions (alarms, reminders, messages, local files, buying, booking, media, calls) and the kinds generated in supplement three were both chosen by the study's designer from round two's findings. The wording was written independently; the categories were not.
- **Independence of the blind author.** See below.

## Budget

Tinker spend for round three is capped at $30 at list prices. Every paid step prints its bound or estimate first; the dry runs give $0.75 for the repair and $3.81 for supplement three's answers. If the cap would be passed, the round stops and reports what it has.

## Changes after this commit

Listed in the round-three results under "Changes from the plan".

## Blind file

`blind3.jsonl`, SHA-256: `e04e6d3fefff42dfde200bc5370d5a9a90cf2b74ce7e83f070a85dc08206610e`

200 rows: 60 with no call, and by tool `readit` 32, `dateit` 30, `fetch_trending` 28, `web_search` 26, `memit` 24. Every reference command was run in the frozen world before this commit: 156 exit 0, four exit 1 by design (a missing page, a refused page, a page that needs JavaScript, a PDF; each row accepts a plain statement afterwards), none exits 2 or 3. Nine rows have a second step. No row was sent back to the author.

Known about this file, stated in advance:

- **The author is the same model family that wrote the first blind test** (Anthropic's Claude Sonnet 5.5), whose misses shaped the later training data. The plan was a third company's model (Moonshot's Kimi); its command-line client failed twice with no output, and OpenAI's model, which wrote the second blind test, was not available that day. So this test is less independent of the generator's habits of wording than the second was, and the overlap numbers below show it. The author's session could read general instruction files on the machine; it reports opening only its instructions and the files in its folder.
- **Wording overlap with earlier training data.** Web addresses aside, 49 of the 140 tool requests share a four-word run with a round-one or round-two training request (the second blind test: 24 of 110), and 10 share a five-word run; of the 60 no-tool requests, 14 and 6. Those training conversations were generated before this file existed and stay in `v3`'s training set, and they were in `v2`'s. Comparisons between `v3` and `v2` are not affected; comparisons with the stock model are, which is why the primary measure is also reported without those rows.
- **Flags that change nothing.** In 22 rows one flag does not change the output in this world (`-n` in nine, `--hours` in eight, `--limit` and `--since` in two each, `-C`, `--case` and `--tz` in one each). A call without that flag prints the same and is scored right, for every arm. These rows are weaker tests of those flags. Rows: d007, d020, d041, d042, d048, d082, d086, d096, d103, d119, d126, d135, d141, d147, d148, d164, d165, d166, d170, d177, d197, d200.
- The author reports that several `memit` options appear in fewer than two first-call rows (`--max-chars`, `forget` and `update` as first calls, `tags --json` and `--offset`, `stats --json`, `list --offset` and `--max-chars`), and that it could not see the part of one long page that an offset row points into (d115; the reference runs and exits 0).
- Three rows ask for a tool's built-in help. Nineteen rows list more than one acceptable first command.
- The tools are the same binaries as in rounds one and two (`llm_web_tools` at `cb97819`, `itkit` at `988b57c`). Later commits to those repositories change documentation only.
