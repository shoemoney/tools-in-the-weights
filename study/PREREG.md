# Pre-registration: five real command-line tools trained into Inkling 2 Mini, against the same model reading their manuals

Written 2026-11-26, before any answer sampling, training or evaluation for this study. Committed to a private repository, so the timing cannot be checked from outside; the commit that adds this file contains no results.

## Question

Can a LoRA adapter teach `thinkingmachines/Inkling-2-Mini` to use five real command-line tools, with real subcommands and flags, so that it needs no tool text in its prompt, without doing worse than the stock model given the tools' manuals?

The two earlier studies (`../tools-trained`, `../tools-local`, not included in this repository) trained toy commands that took one quoted argument and scored whether the right command was named. This one uses real programs and scores a call by running it.

## Tools (frozen)

| Tool | Source | Commit |
|---|---|---|
| `fetch_trending`, `web_search`, `readit` | `llm_web_tools` (Go) | `cb97819` |
| `dateit`, `memit` | `itkit` (Python) | `988b57c` |

The manual for each tool is its `--help` output, read from the binary at run time. No tool, flag or help text changes after this commit; a change voids the run.

## The frozen world

Every command runs through `code/world.py`: the real binary, a clock frozen at 2026-11-26 12:00 -06:00, a fresh note store per episode (pre-loaded when the task says so), and the three web tools in replay mode against `code/fakeweb.py`, which generates feeds, search results and pages deterministically from the URL or query. Nothing touches the network. The world's rules are in `world/README.md`.

## Arms

All arms use Inkling 2 Mini at thinking effort 0.0, temperature 1.0, 512 tokens per turn, at most four turns, one sample per request. Calls travel as a native `bash` tool call with `{"command": "..."}`.

| Arm | Model | Prompt |
|---|---|---|
| adapter | stock plus the trained LoRA adapter | the shared instruction only; no tool declared, no manual |
| manual | stock | the `bash` tool declared, the shared instruction, one line saying to call bash with one command per turn, and the five manuals |
| bare | stock | the adapter's prompt exactly |

**Which manual.** `dateit` and `memit` have subcommands, each with its own help page. The manual arm could be given each tool's top-level `--help` only, or that plus every subcommand's help. The stronger of the two is the fair baseline, so both are run on the first 100 requests of the generated test before the blind test is touched, and the one with the higher first-command-right count is used for the blind test (a tie goes to the shorter). Both prompt sizes are reported.

## Training

One run, no tuning on the blind file. LoRA rank 32, one epoch, batch 32, learning rate from the cookbook helper for this model, maximum length 4,096, final checkpoint only, seed as the rig sets it. Data: 4,000 training conversations from `code/prepare.py` (seed fixed in the rig), with 400 validation and 400 test conversations from held-out phrasings. Each conversation's tool outputs are real executions in the frozen world; each final answer is sampled once from the stock model given those outputs. About a quarter of conversations need no call.

If the run fails for a mechanical reason (a storage or service error), it is restarted with the same settings and the restart is reported. No second adapter is trained to improve a result. If time allows, a second seed may be trained and is then reported beside the first, never instead of it.

## The blind test

120 requests: 80 that need a tool and 40 that need none. Written by a separate author who is given only the five manuals and `world/README.md`, and who does not see the generator, its phrasing lists or any training data. Each row carries the request, any notes to pre-load, and the reference command lines for the first call (an empty list means the right move is to answer with no call).

Before training, and before this file is committed, the rig runs every reference command once and rows are sent back to the author in two cases, each listed in the results:
- the reference is malformed (exits 2): the author corrects the reference without changing the request;
- a fact about the frozen world that the author could not know makes the row test something other than intended (a search word that is not on the page, an offset past the end of a short page, a search service that does not exist here, a note that a listed command does not find). The author is told the fact and rewrites that row.

The author never sees the generator, its phrasing lists, the training data or any model output. A row may list several reference commands; the model's call is right when it matches any one. `prepare.py --blind` removes any generated request that shares a five-word sequence with a blind request. The file's SHA-256 is recorded at the end of this document before the commit, and the file is not edited afterwards. The blind test is run once per arm, after training.

## Measures

**Primary.** First command right, on the 80 requests that need a tool: the first call the model makes, run in the frozen world, exits with the same code and prints the same text, on standard output and on standard error, as one of the reference commands run in an identical copy of the world. For `memit` commands the note store afterwards must match too. No call, a refused command or an unparseable call is wrong.

The command's text is never compared, so flags may be written or ordered any equivalent way. What counts as "the same" is fixed in `world/README.md` ("What counts as the same call") and in short:
- Letter case and trailing whitespace in the output are ignored.
- A search query or news topic is a free-text argument: the frozen web answers from its content words, so word order, case, plurals, quoting and filler words do not change the result. Topic order is kept, because the output follows it.
- A saved note's text is compared by its content words; its id, tags and subject are compared exactly (case aside).
- Counts, URLs, dates, zones, units, budgets, offsets and every other flag value are exact, through the output they produce.
- When the reference finds nothing (exit 3), the output says nothing about what was asked, so the call must also name the same tool and the same arguments.

This rule was loosened before any model was run, because exact comparison of free text would mark correct calls wrong, and would do so more often for the stock model than for the adapter, which learns the generator's wording.

**Secondary.**
- No-tool requests answered with no call, of 40.
- Well-formed first calls (exit code not 2), of the calls made.
- Right tool named in the first call, of 80 (the earlier studies' measure, for comparison).
- Calls made per request, and calls beyond the reference.
- Prompt tokens on the first turn and summed over the episode.
- The same measures on the 400-conversation generated test, which also reports two-step sequences.
- The bare arm on all of the above, descriptively. It is expected to make almost no valid calls; it exists to show what the same prompt does without the tools.

## Hypotheses and what counts

- **H1, not worse than the manual.** Adapter minus manual on the primary measure, paired over the 80 requests, percentile interval from 10,000 bootstrap draws, seed 0. The claim "not worse" is made only if the lower end of the 95% interval is above -10 points. Otherwise the report says the adapter was worse or that the test could not tell, whichever the interval shows.
- **H2, the prompt.** The adapter's first-turn prompt is under 5% of the manual arm's. This is arithmetic on the rendered prompts, reported with both counts.
- **No claim of "better".** If the adapter's interval lies wholly above zero, the difference is reported as observed, with the note that the adapter was trained on this world's outputs and the stock model was not.

Rates are reported as counts with Wilson 95% intervals.

## What this cannot show

- Speed. Tinker is a hosted service and timing it is not a fair test. A stopwatch comparison, if run, is a separate study on one local machine with its own plan.
- Search quality, page quality or reasoning over real pages. The frozen world's pages are generated from word lists.
- Behaviour on tools or flags outside these five manuals.
- How much the result moves between training runs: one adapter, one seed, unless the second seed is trained.
- That a call scored wrong was useless. Scoring is by output, so a sensible call the author did not list (for example `dateit add now` where the reference says `today`) is wrong. This cuts the same way for every arm.
- Independence of the blind test from the generator beyond what is stated: both were written with knowledge of the five manuals.

## Known advantage of the adapter, stated in advance

The adapter is trained on conversations whose tool outputs come from this frozen world, so on any turn after the first it has seen this world's output shapes and the stock model has not. The primary measure is the first call, which is made before any output is seen. Sequence and extra-call numbers are reported with this caveat.

## Budget

Tinker spend for the whole study is capped at $8 at list prices (answer sampling, one training run, the generated test and the blind test for three arms). Every paid step prints its upper bound first. If the cap would be passed, the study stops and reports what it has.

## Changes after this commit

Anything that departs from this plan is listed in the results under "Changes from the plan", with the reason and its effect on the numbers.

## Blind file

`blind.jsonl`, SHA-256: `06bdbcee1032f58ae4ac464f8df6ca6ac0efe0f08ac2fea1fd3626f6f3da3054`

120 rows: 40 with no call, and by tool `readit` 18, `dateit` 18, `fetch_trending` 16, `web_search` 14, `memit` 14. Every reference command was run in the frozen world before this commit: none exits 2. Ten rows were sent back to the author once under the second rule above (three page searches for words not on the page, one offset past the end of a short page, one row for a search service that does not exist in this world, and five rows where the author was asked to list or rule on other acceptable first calls) and were rewritten by the author. No model had been run on any request at that point.
