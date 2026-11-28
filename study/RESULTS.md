# Results: five real command-line tools trained into Inkling 2 Mini

Run 2026-11-26. The plan is `PREREG.md`, committed (`9967469e`) before any model was sampled. Everything here follows it except where "Changes from the plan" says otherwise.

## What was tested

`thinkingmachines/Inkling-2-Mini` was fine-tuned (LoRA rank 32, one epoch, 3,996 conversations, 125 steps) to use five real programs: `fetch_trending`, `web_search`, `readit`, `dateit` and `memit`. Then the same requests were given to three set-ups:

| Arm | Model | What is in the prompt |
|---|---|---|
| adapter | fine-tuned | one short instruction. No tool declared, no manual |
| manual | stock | a `bash` tool declared, the same instruction, and the five manuals (every `--help` page; the whole first-turn prompt is 5,200 tokens) |
| bare | stock | the adapter's prompt exactly |

A call is right when the command the model writes, actually run in a frozen test world, prints what a reference command prints. The command's text is never compared.

## The blind test (the primary result)

120 requests written by a separate author who saw only the manuals and the test world's rules. File hash recorded before training; run once per arm.

| | adapter | manual | bare |
|---|---|---|---|
| First command right, of 80 | **69 (86%, 77 to 92)** | 65 (81%, 71 to 88) | 0 |
| Right tool named in the first call, of 80 | 79 | 75 | 0 |
| First call well formed (not rejected by the tool) | 72 of 79 | 75 of 75 | no calls |
| Answered with no call when none was needed, of 40 | 38 | 30 | 40 |
| Whole sequence of calls exactly as the reference, of 80 | 66 | 41 | 0 |
| Prompt tokens on the first turn | 62 | 5,200 | 62 |
| Prompt tokens per request, all turns | 367 | 10,643 | 62 |
| List price for the 120 requests | $0.013 | $0.208 | $0.015 |

Intervals are Wilson 95%.

**H1, not worse than the manual: holds.** Adapter minus manual on first command right is +5.0 points, 95% interval -6.3 to +16.3 (paired bootstrap, 10,000 draws, seed 0). The lower end is above the -10 margin set in advance, so a loss of more than 10 points is ruled out. With 80 requests a smaller loss could not be seen. The interval includes zero, so this test does not show the adapter is better.

**H2, the prompt: holds.** The adapter's first-turn prompt is 62 tokens against 5,200, which is 1.2% (the bar was under 5%). Over a whole request the adapter used 3.4% of the manual arm's prompt tokens. At list price with no prompt caching that is about one sixteenth of the cost; the manual is the same on every turn, so a service that caches a repeated prefix would narrow that a great deal.

**The bare arm made no calls at all.** The stock model given the adapter's prompt has no way to know the tools exist. It did answer some requests from its own head, and simple date arithmetic it often got right (it gave 2027-01-24 for "45 days after 2026-12-10"). It could not fetch news, search, read a page or keep a note, and on harder date questions it ran out of its 512 tokens while still working the sum out.

### The same request, three ways

"how many working days between 2026-11-26 and 2026-12-25?"

| Arm | What it did | Answer | Prompt tokens |
|---|---|---|---|
| bare | no call; ran out of tokens doing the sum in its head | none | 69 |
| manual | `dateit diff 2026-11-26 2026-12-25 --unit bd --json` | 21 working days | 10,534 |
| adapter | `dateit diff 2026-11-26 2026-12-25 --unit bd` | 21 | 193 |

"top 3 headlines on space pls"

| Arm | What it did | Answer | Prompt tokens |
|---|---|---|---|
| bare | no call | "I can't fetch live headlines here", then three guessed themes | 57 |
| manual | `fetch_trending -n 3 space` | the three headlines | 10,610 |
| adapter | `fetch_trending space -n 3` | the three headlines | 306 |

"save a note that Omar Reyes is allergic to peanuts, tag it health, about Omar Reyes"

| Arm | What it did | Answer | Prompt tokens |
|---|---|---|---|
| bare | no call | "Cannot save a note: no notes/storage tool is available here" | 73 |
| manual | `memit add "Omar Reyes is allergic to peanuts" --tag health --about "Omar Reyes"` | saved 1 | 10,504 |
| adapter | the same command | Saved, with the tag and subject | 208 |

(The manual arm's `--json` in the first example is why that call is scored wrong: the request did not ask for JSON and the output differs. Its answer to the person was still right. See the limits.)

### How each arm fails (classified after the run; not in the plan)

| First call, of 80 | adapter | manual |
|---|---|---|
| Right | 69 | 65 |
| Right tool, different result | 3 | 10 |
| Malformed: the tool rejected it | 7 | 0 |
| No usable call | 1 | 5 |

- **The adapter invents flags.** All seven malformed calls are a plausible spelling that does not exist: `--from 8000` for `--offset 8000`, `--context 3` for `-C 3`, `--links-only` for `--urls-only`, `--max 2` for `--limit 2`, `--grep-mode paragraph`, `--hours-from now`, `--grep -i -n`. With no manual in the prompt it has nothing to check against. The manual arm never wrote a malformed call. Part of this is thin training coverage, not wording: `-C 0`, a search for either of two words and `--case` appear in no training conversation, and `--limit` in 11.
- **Most of the manual arm's 15 misses are the harness or a careful extra step, not a wrong choice.**
  - 5 are format failures: two calls in one turn (the prompt says one per turn), a call to a function named `web_search` where the only declared tool is `bash`, or a turn that did not parse. Two of the five held a right command. Describing five programs while declaring only `bash` invites the wrong function name; declaring each tool natively would avoid it.
  - 4 looked before acting (`memit show 3` before retagging note 3, `dateit now` before date arithmetic), and the call that followed was right.
  - 2 differ only by an added `--json`, and the answer given to the person was right.
  - 4 are real errors: no `--grep`, a dropped `--urls-only`, an unrequested `-n 10`, an unrequested `--markdown`.
- **Lenient recounts.** Accepting the first turn's command however it was delivered (two at once, any function name, written as text) moves the manual from 65 to 67; the adapter stays at 69. Counting a request as right if any call before the answer was right gives the adapter 74 and the manual 69, or 71 with the two right commands that were delivered in the wrong format.
- **No-call requests.** The manual arm's ten misses of 40 are seven needless calls (`memit find mom` for "Please call my mom", `ls -la ~/Documents/taxes.pdf`, a search of the notes before giving an opinion), one double call, and two answers cut off at 512 tokens while it was still thinking (a haiku and a joke). The adapter's two misses both start with `memit find` for a request it cannot do, and in one ("Send an email to Dana saying tomorrow's meeting is cancelled") it went on to save a note nobody asked for, which is worse than a needless look.
- **By tool** (first command right, adapter against manual): `dateit` 18 and 13 of 18, `web_search` 14 and 10 of 14, `memit` 12 and 12 of 14, `fetch_trending` 12 and 13 of 16, `readit` 13 and 17 of 18. The manual arm is better at `readit`, where the training data's coverage of options was thinnest.

### Where the adapter's lead comes from

No blind request shares a five-word run with a training request (the generator removes those), and no blind URL or note text appears in training. Looser resemblance still matters. 25 of the 80 blind requests share a four-word run with some training request (words lower-cased, punctuation dropped), for example "retag note 3 as home and travel" beside a training request "retag note 3 as ideas":

| First command right | adapter | manual |
|---|---|---|
| The 25 requests that share a four-word run with training | 25 | 18 |
| The other 55 | 44 (80%) | 47 (85%) |

On requests worded unlike anything it trained on, the adapter was three behind the manual, not ahead. Its overall lead comes from the requests that look like its training. This split was made after the run and the groups are small; it says where to be careful, and it does not change the planned comparison.

### Limits in the harness that only the manual arm hits

- **512 tokens per turn.** The manual arm's episode ended cut off in 13 of 120 blind requests, the adapter's in 1. In six of those the manual had made exactly the reference call and was cut off while copying the tool's output into its answer. The adapter's training answers were capped at 700 characters, so it learned to answer briefly. The "whole sequence" row requires a finished answer; counting those six, and one such case for the adapter, it is 67 against 47, not 66 against 41. The first-command measure is not affected.
- **An 8,192-token prompt ceiling in the evaluator**, which is not in the plan. With a 5,200-token manual, a long page read puts the next turn over it: 3 blind episodes and 6 generated ones ended there, all in the manual arm, all after the first call.

## The generated test (secondary)

399 conversations from the same generator that made the training data, built from phrasing templates and slot values kept out of training. They are not far from it: 128 of the 399 requests share a five-word run with a training request, and 99 of the 299 that need a tool have a first reference command identical, character for character, to one in training.

| | adapter | manual | bare |
|---|---|---|---|
| First command right, of 299 | 256 (86%, 81 to 89) | 198 (66%, 61 to 71) | 0 |
| Right tool named, of 299 | 294 | 271 | 0 |
| First call well formed | 288 of 296 | 272 of 273 | no calls |
| No call when none needed, of 100 | 99 | 91 | 100 |
| Two-step requests exactly right, of 73 | 59 | 27 | 0 |
| Prompt tokens per request | 557 | 11,736 | 81 |

Adapter minus manual: +19.4 points (13.0 to 25.8). This gap is larger than on the blind test, as the plan expected: the generator has habits (no count unless one is asked for, links only before reading a result) that the adapter learned and the stock model does not share. The blind test is the fairer number. On this test too most of the adapter's malformed calls are invented flags (`--topic`, `--mode excerpt`, `--tldr`, `-B 1 -A 1`, `--location "near me"`). In the manual arm, 15 first turns called a function other than `bash` and 3 made two calls at once, the same format failures as on the blind test.

## Which manual

Run on the first 100 generated-test requests before the blind test, as planned: the stock model with only each tool's top-level `--help` (2,845 prompt tokens) got 43 of 74 first commands right; with every subcommand's help as well (5,200 tokens) it got 50 of 74. The full manual was used for the blind test and the generated test.

## Changes from the plan

1. **Answer sampling had a bug, found and fixed before training.** The answers in the training conversations are sampled from the stock model. The sampler allowed 220 tokens; after a long tool result the model's thinking note alone ran past that, and a fallback I added mid-run kept the cut-off thinking as the answer. 1,436 of 4,503 answers were affected. I found it by reading the answers before training, deleted all 1,436, raised the allowance to 900 tokens and resampled them. No conversation in the final data contains thinking text or a placeholder (checked by a scan of every row).
2. **A nudge for answers that asked for another call.** When a request wants more than one read gives ("get me the full text"), the stock model keeps asking for the next chunk. After three such tries the sampler adds a user message telling it to answer from what it has. The stored conversation does not contain that message. The sampler did not record which answers needed it; the last pass, over the hardest remainder, needed it for 13 answers.
3. **Every training answer is at most 700 characters, and 166 were shortened to fit.** When all six tries ran longer, the longest clean one was cut at its last full sentence inside the limit. The cap matters for the comparison: see the 512-token limit above.
4. **Six conversations were left out** because six tries produced no usable answer: four are requests to search a page with lines of context around each match, one asks for the first 1,000 characters of a page and one for news as JSON only. The model reasons past its token allowance on these. Searching a page with context is also where the adapter is weakest. The data is 3,996 training, 399 validation and 399 test conversations, not 4,000, 400 and 400. They are listed in `evidence/data-manifest.json`.
5. **Answers were sampled at temperature 0.7**; the plan did not state a temperature.
6. **No validation during training.** The plan uses only the final checkpoint, and skipping the three mid-run validations saved about $0.44.
7. **Cost.** Answer sampling cost several times its estimate because three early runs aborted on a single bad answer and the resample in item 1. Printed list prices: $2.07 for the sampling runs that finished and $1.43 for all evaluation. Training is the rig's estimate, $1.38. Four sampling runs stopped before printing a price; I estimate them at about $2 together. The total is about $7 against the $8 cap, and about $3.4 of that is estimated, not a printed figure.
8. **Code changed after the plan was committed:** `code/prepare.py` only (items 1 to 4). The scorer, the test world, the prompts and the evaluator are as committed.
9. **One sentence differs between training and evaluation.** The training conversations carry the short system prompt; at evaluation every arm's prompt adds "Tool results come from a test fixture; report them as given." If it has any effect it is against the adapter.

The scoring rule was loosened for free-text arguments before the plan was committed and before any model was run; that is described in `PREREG.md`, and is not a change.

## What this does and does not show

- It shows that one small adapter can replace the manuals for five real tools with flags and subcommands, on requests written by someone who never saw the training data, with any loss in getting the first call right smaller than 10 points.
- The adapter is strongest on requests that resemble its training and slightly behind the manual on the rest (44 against 47 of 55). Wider training coverage is the obvious next step, and the invented flags say where: every option and every way of asking for it.
- It does not show the adapter is better than the manual. On the blind test the interval includes zero.
- Two blind rows cannot tell a right call from a wrong one. "Find 'January' exactly as capitalised" has the reference `--case`, but the page holds the word once, so a call without `--case` prints the same and both arms' calls without it would pass (the adapter's did). `fetch_trending "space news"` scores the same as the preset `space` because "news" is treated as a filler word. No other false pass was found among the adapter's 69.
- "Right" means the same output as a reference command. A sensible call the author did not list is scored wrong: adding `--json`, or checking a note before changing it, is not a mistake a user would notice. This counts against the manual arm more often (10 "right tool, different result" against 3), so the strict number understates how useful the stock model with manuals is. "Right tool named" (79 against 75) is the lenient view.
- The adapter's own weakness is real and is the price of removing the manual: it guesses at flag names when a request is worded in a way it has not seen, and 7 of its 79 first calls were rejected by the tool. The tools answer a bad flag with an error and a suggested command, and the frozen world returns it. The adapter's next call was right in 4 of the 7 cases and 5 of 7 were right within the episode (`--from 8000` became `--offset 8000`, `--links-only` became `--urls-only`). Only two of the seven errors name the right flag; the other suggestions drop part of what was asked, and in two cases the adapter copied a wrong suggestion and stayed wrong. That was counted after the run and was not a measure in the plan.
- One adapter, one seed. No second run was trained.
- The test world's pages and headlines are generated from word lists. Nothing here measures search quality, reading comprehension or speed.
- The blind author and the generator both worked from the same five manuals, and the blind author is a language model.
- Ten blind rows were rewritten by their author before any model was run, after the references were executed and found to test something else (listed in `PREREG.md`).

## Files

| Path | What |
|---|---|
| `PREREG.md` | the plan, with the blind file's hash |
| `blind.jsonl` | the blind test |
| `evidence/blind/` | per-episode logs for the three arms (every prompt, call, tool result and answer) and `comparison-blind.json` |
| `evidence/generated/` | the same for the generated test (the manual arm's log is gzipped) and its task file |
| `evidence/manual-check/` | the two manual variants on 100 requests, summaries and gzipped per-episode logs |
| `evidence/data-manifest.json` | the training data's counts, exit codes, hashes and the six conversations left out |
| `code/` | the rig; `README.md` has the commands |

Adapter: published at https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA (folder `v1/`). Tools: `llm_web_tools` at `cb97819`, `itkit` at `988b57c`.
