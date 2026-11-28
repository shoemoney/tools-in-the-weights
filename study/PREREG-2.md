# Pre-registration, round two: wider training coverage, a fairer baseline, a new blind test

Written 2026-11-26, after round one (`PREREG.md`, `RESULTS.md`) and before any sampling, training or evaluation for round two. The commit that adds this file contains no round-two results.

## Why a second round

Round one showed that an adapter can replace the manuals for five real tools without losing more than 10 points on the first call. It also showed three things this round is built to test:

1. The adapter invents flags when a request is worded unlike its training or uses an option training barely covered (7 of 79 first calls rejected).
2. Its lead came from requests that resemble training; on the rest it was slightly behind the manual.
3. The harness handicapped the stock model in ways that had nothing to do with the tools: only `bash` was declared while five programs were described, answers were cut at 512 tokens, and prompts were refused above 8,192 tokens.

The first blind test has now been read row by row, so it cannot be used again as a blind test.

## What changes

**Training data.** Round one's 3,996 training conversations, unchanged, plus a supplement of 2,400 written to cover every flag and subcommand (each as the first call in at least 60 conversations) and to ask for each option in many different everyday wordings. The supplement also adds requests that no tool can do. `README.md` describes it; the generator is `code/supplement.py` and `code/wordings.py`. Its own test split uses only option wordings and carrier sentences kept out of its training split. The supplement was designed from round one's findings, including the adapter's misses on the first blind test; it was not shown the new blind test.

**Adapters.** `v1` is round one's adapter, unchanged. `v2` is trained once on round one's data plus the supplement, with round one's settings (LoRA rank 32, one epoch, batch 32, the cookbook's learning rate, maximum length 4,096, final checkpoint, seed 0). No second `v2` is trained to improve a result. A second seed may be trained if money allows and is then reported beside the first.

**Arms.** All at thinking effort 0.0, temperature 1.0, one sample per request, at most four turns.

| Arm | Model | Prompt |
|---|---|---|
| v2 | stock plus the `v2` adapter | the shared instruction only |
| v1 | stock plus the `v1` adapter | the same |
| manual | stock | `bash` declared, the instruction, one line per turn rule, the five full manuals (round one's arm) |
| native | stock | each of the five tools declared as its own function, with its full manual as the description and one string argument |
| bare | stock | the adapters' prompt exactly |

**Harness, for every arm:** 1,024 tokens per turn (was 512) and a 16,384-token prompt ceiling (was 8,192). **For the manual and native arms only:** one added sentence, "Keep the final answer short: a few sentences, not a copy of the tool output.", because the adapters learned brevity from training answers capped at 700 characters and the stock model was running out of tokens copying tool output.

**Which baseline.** The manual and native arms are both run on the first 100 requests of round one's generated test with these settings. The one with more first commands right is "the baseline" for the hypotheses (a tie goes to manual). Both are run on the blind test and both are reported.

## The new blind test

160 requests: 110 that need a tool and 50 that need none. Written by a language model from a different company than the one whose model wrote the first blind test (OpenAI's `gpt-6.1-sol`), given only the five manuals, the world's rules, a page of facts about the frozen world and the text of twelve pages. It did not see the generator, any training data, the first blind test or any model output. Its instructions required every flag and subcommand to appear in at least two rows and required each row to be able to tell a right call from a wrong one.

Before this file is committed the rig runs every reference command once. Rows are sent back to the author when a reference is malformed (exit 2) or when the row cannot test what it means to (a reference that finds nothing, alternatives that should agree and do not). Each such row is listed below with the reason. The supplement generator drops any request that shares a five-word run with a request in either blind file. The file's SHA-256 is recorded at the end of this document and the file is not edited afterwards. Each arm is run on it once.

## Measures

**Primary.** First command right on the 110 tool requests, scored by execution exactly as in round one (`world/README.md`, "What counts as the same call"; the scorer is unchanged).

**Secondary.**
- The lenient first command: the first turn's first command however it was delivered (first of several calls in one turn, a call under the wrong function name, or a turn whose text is one command line), scored the same way.
- First calls rejected by the tool (exit 2), of the calls made.
- Right tool named. No-call requests answered with no call, of 50.
- Any call before the answer right. Whole sequence exact.
- The split by resemblance to training: requests that share a four-word run (lower-cased, punctuation dropped) with any training request of that adapter, against the rest.
- Prompt tokens on the first turn and per request; list price.
- All of the above on round one's generated test and on the supplement's test split, labelled as generated.
- `v2` on the first blind test, labelled as seen: its misses shaped the supplement.

## Hypotheses

Differences are paired over the 110 requests, percentile intervals from 10,000 bootstrap draws, seed 0.

- **H1, not worse than the baseline.** `v2` minus the baseline on the primary measure. "Not worse" is claimed only if the lower end of the 95% interval is above -10 points.
- **H2, coverage helps.** `v2` minus `v1` on the primary measure. "Better than v1" is claimed only if the whole interval is above zero. The count of rejected first calls is reported for both beside it.
- **H3, unlike-training requests.** On the requests that share no four-word run with `v2`'s training data, `v2` minus the baseline is reported with its interval. No claim is attached in advance; this is the number round one could not give.
- **Better than the baseline** is claimed only if H1's whole interval is above zero, and then with the note that the adapter was trained on this world and these tools.

Rates are reported as counts with Wilson 95% intervals.

## What this cannot show

- Speed, search quality, reading comprehension, or behaviour on other tools: as round one.
- That the two blind authors are independent of each other in any deep sense: both are language models working from the same manuals.
- Variation between training runs, unless the second seed is trained.
- Whether the gain from the supplement comes from flag coverage or from wording variety; they were added together.

## Budget

Tinker spend for round two is capped at $10 at list prices. Every paid step prints its bound or estimate first. If the cap would be passed, the round stops and reports what it has.

## Changes after this commit

Listed in the round-two results under "Changes from the plan".

## Blind file

`blind2.jsonl`, SHA-256: `3cd8230e9ae5aadccd9c252ed3f3091016719605fccaab90190c53ac107184b7`

160 rows: 50 with no call, and by tool `readit` 26, `dateit` 24, `fetch_trending` 22, `web_search` 20, `memit` 18. Every reference command was run in the frozen world before this commit; none exits 2.

Sent back to the author once, before any model was run on any request:
- `c017` and `c027`: the topic and the query happened to find nothing in this world, so the count, the time window and the links-only option were not tested. The author chose other subject words.
- `c106` and `c108`: the request asked for JSON and the reference omitted `--json`. The author corrected the references.

Known about this file, stated in advance:
- The author's session also opened general instruction files on the machine and the index page of a folder of project notes before writing, against its instructions. The index has one line naming the two tool kits; it has no requests, no training data and no results. The author reports opening no source code, training data or earlier test.
- Eight rows ask for a tool's built-in help. The instructions asked for every flag to be covered and the author included `--help`.
- In 23 rows one or more flags do not change the output in this world (a time zone that does not move a date, a character budget larger than the output, a filter every note passes). A call without that flag prints the same and is scored right, for every arm. Scoring is by output, as planned; these rows are weaker tests of those flags.
- The author's wording is more formal than the first blind test's and often uses the manual's own nouns ("offset", "JSON", "subject").
- No request shares a five-word run with round one's training requests (checked; round one's data was generated before this file existed). 14 of the 110 tool requests share a four-word run with them.

Settings as run: the manual and native arms get the full manuals (5,200 and 6,183 prompt tokens on the first turn with the answer sentence); the adapters and the bare arm get 55 to 82.
