# tools-kit: the test rig for the five-real-tools fine-tuning study

Fine-tune `thinkingmachines/Inkling-2-Mini` (LoRA, through Tinker) so that it uses five real command-line tools with no tool text in its prompt, then compare the arms on the same requests (three in round one, a fourth for round two):

| arm | model | prompt |
|---|---|---|
| `adapter` | fine-tuned | system message with no tool text at all |
| `manual` | stock | a `bash` tool declared through the renderer, and the five `--help` texts in the system message |
| `bare` | stock | the adapter's prompt: nothing declared, no manuals |
| `native` | stock | each of the five tools declared as its own function (name = the tool, description = its manual, one string parameter `args`); round two |

A request is right when the command the model writes, **actually run**, prints the same thing as a reference command run in the same frozen world. The rig scores by execution, not by matching strings.

It keeps the earlier study's structure (`tinker_cookbook/recipes/trained_tools`): the `bash` tool call with `{"command": "..."}`, the system instruction, the `Sample` format and loaders, the Tinker calls, the loss on every assistant turn, the one-sample-per-request statistics. The old modules are imported where unchanged (`Sample`, `ToolsDatasetBuilder`, `render_sample`, `load_splits`, `INSTRUCTION`).

## Layout

```
code/      the modules and their tests (pytest)
world/     what the frozen world does (README.md), the special URLs, one example page
```

| module | job |
|---|---|
| `tools.py` | **the one table**: tool names, the folder of each binary, the manuals read from the binaries |
| `world.py` | `run(command_line, world)`, `episode(setup)`: the executor |
| `fakeweb.py`, `lexicon.py` | the frozen web (replay protocol, generated pages and feeds) |
| `score.py` | `first_command_right`, `sequence_right`: scoring by execution |
| `pools.py`, `phrasings.py`, `tasks.py`, `notools.py` | the intent table: slot fillers, 12+ phrasings per intent, reference-command builders |
| `prepare.py` | generate the conversations with real executions; sample answers; the coverage table; `--supplement` for round two |
| `supplement3.py`, `nocall3.py`, `faithful.py` | round three: the third supplement (half no-call, quoting, the right flag per tool, help), its no-call kinds, the check that an answer reports the tool's output |
| `supplement.py`, `wordings.py` | round two: the coverage supplement's entry table, planner and no-call generators; the option wordings and carrier sentences |
| `prompts.py`, `data.py`, `overlap.py` | the four arms; `Task` and loaders; the 5-word blocker |
| `train.py`, `eval.py` | the old launcher and evaluator, pointed at the new data and scoring |

## Setup

```bash
# from the repository root, after the install steps in REPRODUCE.md
PY=$PWD/.venv/bin/python
DATA=$PWD/data
export PYTHONDONTWRITEBYTECODE=1
cd study/code
export PYTHONPATH=$PWD
```

The web tools run in replay mode against the fake web (`LLM_WEB_TOOLS_REPLAY`), so nothing here touches the network. `TOOLSKIT_BIN_DIR=<folder>` makes a tool found there win over the table in `tools.py`, for trying a different build.

## Steps

| step | command | cost |
|---|---|---|
| tests | `$PY -m pytest` (about 40 s; offline) | free |
| coverage table | `$PY prepare.py --output $DATA --dry-run` | free, no network |
| generate offline, to prove every reference command runs | `$PY prepare.py --output $DATA --placeholders` (about 25 s) | free; **not for training** (`train.py` refuses it) |
| generate for real | `$PY prepare.py --output $DATA --budget-usd 1.0` (needs `TINKER_API_KEY`) | samples about 4,500 answers once from the stock model; it prints the upper bound first and refuses above the budget. The old recipe's 1,600 short answers cost about $0.15; these answers see tool output, so expect roughly three to four times that |
| train estimate | `$PY train.py data_path=$DATA dry_run=True` | free (reads the public pricing file; no key) |
| train | `$PY train.py data_path=$DATA wandb_name=mini-r32` | the old run (457k trained tokens) cost about $0.35; this set has about 1.57M, so roughly $1.2 plus validation |
| eval prompts | `$PY eval.py --dry-run [--test-file F]` | free: prompt tokens per arm for the first request |
| eval | `$PY eval.py --data-path $DATA --model-path <ADAPTER> [--limit N]` | the old eval cost about $0.40; the manual arm sends about 2,800 prompt tokens on every turn, so expect about $1; `--limit 20` first |
| blind test | `... eval.py --data-path $DATA --model-path ... --test-file ../blind.jsonl` | as above |

Dry runs and tests never call Tinker and need no key. Generating answers and training print an estimate or an upper bound before spending; `eval.py` reports what a run cost when it finishes. The real numbers come from the pricing file at run time.

`prepare` writes `train.jsonl`, `valid.jsonl`, `test.jsonl` (4,000, 400 and 400 conversations in the old `Sample` format), a `*.tasks.jsonl` sidecar for each (the `Task` rows: request, setup, reference, then), and `manifest.json` (counts, commands run, failures, hashes). `--blind PATH` drops any generated request that shares a run of five words with a request in that file; `--sizes train=400,valid=40,test=40` makes a small set.

## Round two

Round one's adapter invented flags on wordings it had not seen and ran `memit find` where no tool was needed. Round two adds a **coverage supplement**, a fairer evaluator and a trainer that takes both data sets. Nothing in round one changes: `prepare.py` without `--supplement` writes the same bytes, and the existing tests pass.

| step | command | cost |
|---|---|---|
| supplement coverage table | `$PY prepare.py --output $DATA --supplement --dry-run` | free; needs round one's `*.tasks.jsonl` in `$DATA` (or `--v1-dir`), otherwise it draws round one's requests again |
| generate offline | `$PY prepare.py --output $DATA --supplement --placeholders --blind A.jsonl --blind B.jsonl` | free; **not for training**; run twice, the output is byte-identical |
| generate for real | `$PY prepare.py --output $DATA --supplement --budget-usd 1.0` (needs `TINKER_API_KEY`) | about 1,100 answers (the supplement's 20% no-call rows mostly carry fixed refusals); own cache `answers2.jsonl`, 900-token allowance, 700-character cap, six tries as in round one |
| train on both | `$PY train.py data_path=$DATA extra_train=$DATA/train2.jsonl extra_valid=$DATA/valid2.jsonl dry_run=True` | free; prints the combined token count and price. Drop `dry_run` to train |
| eval, stock arms only | `$PY eval.py --data-path $DATA --test-file $DATA/test2.jsonl --arms manual,native,bare --answer-hint` | no adapter and no `--model-path` needed |
| eval, two adapters | `... --adapter-label r1` then `... --adapter-label r2` | logs and the comparison file carry the label, so the two runs do not overwrite each other |

**The supplement** (`train2.jsonl`, `valid2.jsonl`, `test2.jsonl` with `.tasks.jsonl` sidecars and `manifest2.json`; 2,400 / 200 / 200 conversations, seeds of their own). Same executed-in-the-world conversations and answer slots as round one, but the first call is chosen so that **every flag and every subcommand option in the manuals is the first call of at least 60 training conversations**, alone and in pairs: for example `readit --case`, `-C 0`, a grep with `a|b`, `--offset` without a budget, `memit find --limit/--about/--since/--offset/--max-chars`, every `memit list` filter, `--json` on each subcommand that takes it, `dateit --tz` on each subcommand that takes it, `diff --unit` with every unit, and `fetch_trending --hours` with `-n`. `prepare.py --supplement --dry-run` prints the table, and `test_round2.py` fails if any flag or subcommand named in the manuals has fewer than 60 first-call occurrences. `-h` and `--help` are counted over all five tools together (60 each in total, not per tool); the other flags are counted per tool.

A request is a **task core** ("read {url}") plus one or two **option wordings** (`wordings.py`: 20 or more everyday ways to ask for each option, none of them the flag's own name) plus a **carrier sentence** ("Could you ...? ..., please"). A quarter of the wordings, cores and carriers is held out of training: `test2` uses only those, and `valid2` the held-out ones plus half as many training ones. About 20% of every split needs no call: questions that look like they need a tool and do not ("what does URL stand for", "shorten this headline", "how many days in 9 weeks") and things no tool can do (send mail, call, open a local file, set an alarm), each answered with a plain statement. The free-text conventions of round one hold (no count unless asked for, defaults when not stated). The five-word blocker applies against every `--blind` file (repeatable) and against every round-one request, with web addresses ignored for the round-one check because both sets draw their addresses from one pool.

**Sampler marks.** An answer that was only obtained after the "that is enough reading" nudge is written to the cache with `"nudged": true`; a shortened one with `"trimmed": true`. `manifest2.json` (and `manifest.json` for round one) carries `answers_nudged`, `answers_shortened` and `answers_left_out`.

**Evaluator.**

- `native` arm: each tool is a function whose description is that tool's full manual and whose one string parameter `args` holds everything after the name; the harness runs `<name> <args>`. A call to `bash` or an undeclared name is invalid in this arm. Token counts include the declarations.
- `--answer-hint` (`manual` and `native` only) adds "Keep the final answer short: a few sentences, not a copy of the tool output." to the system message. The summary lists `answer_hint_arms`, each episode row has `answer_hint`.
- `first_command_right_lenient`, beside the strict score for every arm: the first turn's first command however it was delivered (the first of several parallel calls, a wrongly named function whose arguments hold a command or `args`, or a turn whose text is exactly one command line), scored by execution. The summary also has the paired bootstrap of lenient scores.
- `--max-prompt-tokens` (default 8,192), `--model-path` optional unless the adapter arm runs, `--adapter-label NAME`. Default arms are still `adapter,manual,bare`, so round one's command behaves as before; `--dry-run` shows all four.

## Round three

Round two's adapter sometimes called a tool (and three times saved a note) where none was asked for; its rejected calls were unquoted values with spaces, split compound durations, misspelt or borrowed flags; and its answers after a search or news call sometimes ignored or dismissed what the tool printed, which it had learned from sampled training answers that were written without the fixture sentence. Round three adds a third supplement, an answer check and a repair of the old answers, new evaluator scores, and a trainer that takes several files. Rounds one and two are untouched: their commands give the same bytes.

```bash
PY=$PWD/../../.venv/bin/python                    # run from study/code
DATA=$PWD/../../data                              # round one's and two's files are here
# 1. free checks
$PY prepare.py --output $DATA --supplement3 --dry-run                # coverage table, no-call kinds, token estimate
$PY prepare.py --output $DATA --repair-answers --dry-run [--price]   # how many answers fail, by tool, five examples, the cost bound
# 2. offline generation (proves every reference command runs; byte-identical on a second run; not for training)
$PY prepare.py --output /tmp/s3 --supplement3 --placeholders --v1-dir $DATA --blind A.jsonl --blind B.jsonl
# 3. for real (needs TINKER_API_KEY; each prints its upper bound first)
$PY prepare.py --output $DATA --supplement3 --blind A.jsonl --blind B.jsonl --budget-usd 2.0
$PY prepare.py --output $DATA --repair-answers --budget-usd 1.0      # writes train.r3.jsonl valid.r3.jsonl train2.r3.jsonl valid2.r3.jsonl + manifest.r3.json
# 4. train on the repaired round one and two plus supplement three
$PY train.py data_path=$DATA base_train=$DATA/train.r3.jsonl base_valid=$DATA/valid.r3.jsonl \
   extra_train=$DATA/train2.r3.jsonl,$DATA/train3.jsonl extra_valid=$DATA/valid2.r3.jsonl,$DATA/valid3.jsonl dry_run=True   # rows, tokens and price of the combination
# 5. evaluate: the manual arm twice into different folders, with and without the answer hint
export TOOLSKIT_MANUAL=full   # the manual arm reads the full manuals; unset, it reads only each tool's top-level help
$PY eval.py --test-file $DATA/test3.jsonl --arms manual --log-path logs/manual-plain
$PY eval.py --test-file $DATA/test3.jsonl --arms manual --answer-hint --log-path logs/manual-hint
$PY eval.py --test-file $DATA/test3.jsonl --model-path <ADAPTER> --adapter-label v3 --arms adapter,manual,native,bare
```

**Supplement three** (`prepare.py --supplement3`; writes `train3.jsonl`, `valid3.jsonl`, `test3.jsonl`, sidecars, `manifest3.json`, cache `answers3.jsonl`; 1,800 / 150 / 150; its own seeds; `--blind` repeatable and applied, with the round-one and round-two requests, as in round two):

- **Half needs no call.** Creative writing that mentions a card, a note, a date or a reminder; "write / say / give me words for" requests; grammar and wording questions about calendars, notes, pages and news; general knowledge that mentions a year or a weekday; opinions; advice; mental arithmetic (fixed answers); and nine kinds no tool can do (alarms and timers, reminders, calls, messages, email, local files, buying, booking, media), each answered briefly with no call. Each kind has many templates, a quarter held out of training for `test3`. The data teaches: save or change a note only when asked to save, remember, note, update or delete; read a page only from a web address; a local path is not a page.
- **Quoting and values.** Date-times with a space are always quoted, multi-word values are quoted, compound durations are one token in every combination of `y m w d h min bd` (signed or not) and each unit also alone, and every `dateit` subcommand that takes a zone gets one. At least 80 first calls hold a quoted argument with a space and at least 60 a compound duration of two or more parts.
- **The right flag for this tool.** Six ideas (a count, a cap on output, a subject or topic filter, links only, a search inside the text, skipping ahead) are asked in the same everyday wording of every tool that has them: 20 pairs of idea and tool, 30 first calls each. The spelling is the tool's: `-n` for `fetch_trending` and `web_search`, `--limit`/`-n`/`--count` for `dateit zones`, `--limit`/`-n` for `memit`; a topic is the argument for `fetch_trending` and `--about` for `memit list`.
- **Help.** `-h` and `--help` for each tool and every `dateit` and `memit` subcommand: 23 targets, at least 10 first calls each, both spellings used (at least 3 of each per target in the test; the generator alternates them).
- `--dry-run` prints every count; `test_round3.py` fails if any is under its minimum.

**Answers that report the result.**

- `sample_answers(..., eval_system=True)` puts the full evaluation instruction (with "Tool results come from a test fixture; report them as given.") in the sampling prompt's system message; the stored conversation keeps the short training prompt. Supplement three and the repair use it.
- `faithful.answer_reports_output(tool_output, answer)` is a deterministic, conservative check (details in the module). A call that failed or printed `no results` passes unless the answer claims results; otherwise the answer must hold a distinctive piece of the output (an address or its host, three consecutive words, a number or date) and no dismissal. Supplement three's answers go through it while sampling: a failing answer is a failed try.
- `prepare.py --repair-answers` checks round one's and round two's final answers, resamples the failing ones (three tries, evaluation instruction, 900 tokens, 700 characters), keeps one only if it passes, and writes **copies** `NAME.r3.jsonl` with `manifest.r3.json` (checked, failing, repaired, still failing and left as they were, by tool). The originals are never modified; the cache is `answers-r3.jsonl`.

**Evaluator additions** (defaults unchanged): per episode and in the summary `answer_reports_output` (over episodes whose last tool result succeeded with output) and `wrote_unasked` (a `memit add`, `update` or `forget`, aliases included, was executed in an episode whose task needs no call; the summary has the count `k` and `n`); the lenient score also reads named values for a function named after a tool (`query`/`q`/`topic(s)`/`url`/`pattern`/`text`, `n`/`count`/`limit`/`max_results`, `max_chars`, `urls_only`, `json`, `hours`, `offset`, `tz`) and a command under `raw`/`command`/`cmd`/`input` or nested one level down. The strict score is untouched. `--arms manual` can be run twice into different `--log-path` folders, with and without `--answer-hint`.

**Trainer.** `extra_train=a,b,c` and `extra_valid=a,b,c` take several files (each valid file is validated separately as `validN/tools`); `base_train=` and `base_valid=` replace round one's train and valid files, for the repaired copies. Placeholder data is refused for every file (each `trainN.jsonl` looks for `manifestN.json`, `*.r3.jsonl` for `manifest.r3.json`), and a request shared between files is refused. The dry run prints rows, tokens and price of the combination and per file.

## Eval output

Per episode (in the JSONL log): the first call, whether it was right (by execution), whether it was well formed (exit code not 2), the calls made, whether the exact sequence was right (two-step tasks), whether the no-call tasks were answered with no call, prompt tokens per turn and summed, the final answer, and the whole transcript. The summary carries a Wilson interval for each rate (strict and lenient first-command right) and the paired bootstrap of adapter minus each stock arm on first-command right (10,000 draws, seed 0). The task rules, including a `followup` second user turn for "go on" and `then_answer`, are in `world/README.md`.

## The study's world

`world/README.md` lists everything the frozen world does: the date (Thursday 2026-11-26), what any URL returns, the special URLs, which topics and queries are empty, and the task file format. Short version for a blind-test author: any topic, query or URL works; every URL on a `.example` host is an article with planted facts; `missing.example` is 404, `private.example` is 403, `app.example` needs JavaScript, `hop.example/start` redirects twice, `long.example` is very long; about 1 query in 25 finds nothing.

## Wiring to the web tools

Written against the description of the changes in `llm_web_tools`, then checked against the binaries once they landed (`bin/readit` built 2026-11-26 17:33). The one table is `tools.py`: `TOOLS = ["fetch_trending", "web_search", "readit", "dateit", "memit"]`, `BIN_DIR` for each, and `FALLBACK_BINARY = {"readit": "web_read"}`, which is used only while `bin/readit` does not exist (the manual then has the name rewritten to `readit`) and can be deleted.

What the rig relies on, by name:

- Replay mode, `LLM_WEB_TOOLS_REPLAY`: every request becomes `GET <replay>/fetch?url=<original URL>&method=GET|POST[&body=<form body>]`; the answer is treated as the original URL's; a redirect's `Location` is the original absolute URL, followed through the same server; `.example` hosts need no DNS and pass the address guard.
- Clock, `LLM_WEB_TOOLS_NOW` (RFC 3339), read for ages and the `--hours` filter.
- `fetch_trending --hours N` and the age in each line; exit 3 with `no results` when a topic has nothing recent.
- `readit`, `--offset N`, `--grep PATTERN`, `-C N`, `--case`; exit 3 `no results` when `--grep` finds nothing.
- The continuation marker `[...truncated: N more chars. Continue with --offset M]`. `continue_commands` in `tasks.py` reads that (and itkit's `... cut: N more chars. NEXT: --offset M`) and merges the flags into the previous call, so a conversation that continues a page needs the marker; if the format changes, change that one function. Without a marker the 144 continuation conversations fail loudly and are counted in `manifest.json`.
- The 404 and 403 recovery rows take the second command from the reader's own error text (`... with: web_search ...`), found by `search_hint` in `tasks.py`.

If the tools change again, run `pytest` (40 s), then `prepare.py --output /tmp/rig-check --placeholders` (25 s): a changed flag or output shape shows up as `reference_commands_exiting_2` or `rejected_and_redrawn` in the manifest. Regenerate the data after any change to a tool's output.

## Known limits

- The generated test reuses the generator's slot pools (a quarter of each is held out of training), so it measures new phrasings and new combinations of fillers, not new tools or flags; the blind test is the check on phrasing the author never saw.
- The fake web tests none of search relevance, page quality or open-ended reasoning; the page texts are generated from word lists and read as templated prose.
- Training and the adapter's evaluation prompt differ by one sentence, as in the old recipe: conversations carry the short `SYSTEM` prompt, evaluation adds `FIXTURE` ("Tool results come from a test fixture; report them as given.").
