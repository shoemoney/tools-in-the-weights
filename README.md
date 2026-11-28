<h1 align="center"><img src="docs/media/banner.svg" width="1000" alt="Tools in the Weights. A thick manual of 5,201 tokens shrinks to a 63-token sliver that plugs into a chip. Five command-line tools trained into a model, tested against the manuals."></h1>

<p align="center"><b>I trained five command-line tools into a small AI model.<br>It now starts on 63 tokens instead of 5,201, in 0.6 seconds instead of 8.8,<br>and it gets more commands right.</b></p>

<p align="center">
<img alt="model: Inkling 2 Mini" src="https://img.shields.io/badge/model-Inkling%202%20Mini-6f42c1">
<img alt="trained on Tinker" src="https://img.shields.io/badge/trained%20on-Tinker-0a7ea4">
<img alt="prompt: 63 tokens instead of 5,201" src="https://img.shields.io/badge/prompt-63%20tokens%20instead%20of%205%2C201-2ea44f">
<img alt="training: $2.29 per run" src="https://img.shields.io/badge/training-%242.29%20per%20run-f0b429">
<img alt="starts 15x faster on a Mac" src="https://img.shields.io/badge/starts-15x%20faster%20on%20a%20Mac-2ea44f">
<img alt="blind tests: 3" src="https://img.shields.io/badge/blind%20tests-3-informational">
<img alt="tests: 252 passing" src="https://img.shields.io/badge/tests-252%20passing-2ea44f">
<img alt="license: MIT, CC BY 4.0, Apache 2.0" src="https://img.shields.io/badge/license-MIT%20%C2%B7%20CC%20BY%204.0%20%C2%B7%20Apache%202.0-lightgrey">
</p>

| | 📘 Tools explained in the prompt (the usual way) | 🧠 Tools trained into the model |
|---|---|---|
| 🔤 Tokens it reads before it starts | 5,201 | **63** (83x fewer) |
| ⏱️ Wait before its first word, on a Mac, nothing cached | 8.8 seconds | **0.6 seconds** (15x faster) |
| 🏁 Command written and ready to run, same Mac | 12.3 seconds | **2.8 seconds** (4x faster) |
| ✅ Right command, on 140 requests it had never seen | 102 | **108** (more accurate on all three training runs) |
| 🤚 Left its tools alone when none was needed, of 60 | 48 | **60** |
| 💵 Cost | the manuals in every prompt, forever | **$2.29** of training, once |

> 😖 **Pain:** I gave a small model five tools the usual way, by pasting their manuals into the prompt. It worked, and it was slow: 5,201 tokens to read before every answer, 8.8 seconds on my Mac before its first word. I only call it a few times a day, so nothing stays cached and every call starts cold.
>
> ✨ **Potential:** what if the tools were trained into the model itself, so the manual never went into the prompt at all?
>
> ✅ **Proof:** it works. **63 tokens** instead of 5,201. **0.6 seconds** before its first word instead of 8.8. And it is more accurate: **108** right against 102 on 140 requests it had never seen, ahead on all three training runs. One training run cost **$2.29**. Try it: `git clone https://github.com/shoemoney/tools-in-the-weights && cd tools-in-the-weights && ./setup.sh`

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="docs/media/chart-scoreboard.svg">
<img src="docs/media/side-by-side.gif" width="900" alt="Side by side replay: on the first request the stock model reads 5,195 tokens with its manuals and the trained model reads 57; this cut shows three of the four requests in the full video. They write the same date command; asked to order a pizza the stock model lists the saved notes while the trained model just answers; and the stock model calls a search function it was never given while the trained model runs the search. The fourth request, which the trained model gets wrong, is in the full video linked below. Then a stopwatch on a Mac: 8.8 seconds against 0.6 before the first word, and 12.3 against 2.8 to a written command. A scoreboard follows: 102 against 108 right first commands, 48 against 60 requests left alone, 5,201 against 63 tokens.">
</picture>
</p>
<p align="center"><sub>The full side-by-side video, 91 seconds: four real test requests, including the one the trained model gets wrong, then the stopwatch and the scoreboard: <a href="docs/media/side-by-side.mp4">side-by-side.mp4</a></sub></p>

<p align="center"><a href="#-the-story">📖 The story</a> · <a href="#-results">📊 Results</a> · <a href="#️-the-stopwatch">⏱️ The stopwatch</a> · <a href="#-how-i-tested-it">🔬 How I tested it</a> · <a href="#-do-it-yourself">🚀 Do it yourself</a></p>

> [!IMPORTANT]
> **Faster, smaller, and more accurate on every run.** Three training runs got 108, 104 and 112 commands right out of 140, against 102 and 103 for the stock model with the manuals. The fine print: each gap is a handful of requests, small enough that luck could explain it, and most of the lead comes from one tool. The numbers are all below. What is solid: the prompt is 98.8% smaller, the model starts 15 times sooner on a Mac with nothing cached, and it reaches for tools nobody asked for far less often (it left them alone on 60 and 57 of 60 requests on its two training runs, against 48). What it cost: it invents an option now and then, and one tool got worse. Everything is laid out below, including what I got wrong along the way.

## 📖 The story

**I liked the model, so I gave it chores.** I first played with the Thinking Machines Inkling 2 model while writing my book [*AI Memory*](https://shoemoneybooks.com), available for free. I really liked the model, so it was the first one I called on when I was setting up a local agent to run some routine tasks a few times a day: check what is trending on a topic, search the web, read a page, work out a date, remember a note.

**But the stock model did not know how to do the tasks.** A model on its own cannot see today's news or today's date, and it forgets everything between sessions. On the test below it got 0 of 140.

**So I built scripts and tools it could call.** For instance `fetch_trending`: you give it a topic as an argument and it makes a simple web request to public news feeds, looking for what is trending. The others search the web, read a page, do date math and keep notes. All five are [listed below](#️-the-five-tools).

**Then I wrote the instructions on how to use each one. I call this writing the manual.** A tool is useless to a model that does not know how to call it. For each tool the manual is the text it prints when you ask it for help:

- one line on what the tool is for
- the exact shape of a command
- every option, with its limits and its default
- what the output looks like
- what each exit code means
- how to get more help
- a handful of examples

Two of the tools, dates and notes, have subcommands (18 between them), and each subcommand has a help page of its own. Together the manuals for these five small tools come to about **5,200 tokens**, which is several pages. The usual way to give a model tools is to paste all of it into the prompt, in front of every request.

<details>
<summary>📘 See one page of the manual: what the notes tool prints for <code>memit --help</code></summary>

```
memit: notes that last. Save a fact now, find it in a later session.

usage: memit COMMAND [ARGS] [--json]

commands:
  add TEXT          save a note, prints "saved ID"
  find QUERY        search notes, best match first
  list              recent notes, newest first
  show ID           one note in full
  update ID [TEXT]  change a note's text, tags or subject
  forget ID         delete one note
  tags              every tag with its count
  stats             counts, oldest, newest, database path

also accepted: remember, save (add); recall, search (find); ls (list);
  get (show); edit (update); delete, rm (forget). Quotes around TEXT are optional.
exit codes: 0 ok, 1 failed (no such note), 2 bad call, 3 no results
database: $ITKIT_HOME/memit.db (default ~/.local/share/itkit/memit.db)
"memit COMMAND --help" lists that command's flags.

examples:
  memit add "Priya Nair prefers tea over coffee" --tag people --about "Priya Nair"
  memit add "Budget meeting moved to Friday 2pm" --tag work,calendar
  memit find "budget meetings" --since 7d
  memit list --tag work --limit 3
  memit show 1
  memit update 1 "Priya Nair prefers green tea" --tag people,drinks
  memit tags
  memit forget 2
```

Each of its eight commands has a page like this of its own. The model has to take in all of it, for all five tools, before it can answer.

</details>

**It worked, and it took a looooong time.** While it could now run the tools and get the results I wanted, the model had to read all 5,200 tokens before it could write a single word. On my Mac Studio that is **8.8 seconds of waiting** before anything happens, and 12.3 seconds before the command is written. There is a trick called prompt caching that keeps a prompt the model has already read in memory, and with the manuals cached the wait fell to a quarter of a second. But because I was only calling this 3 or 4 times a day, the prompt was never cached. Every call started cold.

**So I wondered: could I train these tools into the weights?** The answer is yes. I generated 8,171 short example conversations (a request, the right command, what the tool printed, the answer) and used Thinking Machines' Tinker service to train them into the model. What comes out is a small add-on file, an adapter, that sits on top of the model. One training run cost $2.29. With it the prompt is one sentence of instruction plus my request. My results: **63 tokens instead of 5,201, the first word in 0.6 seconds instead of 8.8, and the command written in 2.8 seconds instead of 12.3.**

The rest of this page is how I checked that it still gets the commands right, what it cost, and how to do it yourself.

## 🧭 Contents

<table>
<tr>
<td><a href="#-the-story">📖 The story</a></td>
<td><a href="#-words-you-need-plain-english">🔤 Words you need</a></td>
</tr>
<tr>
<td><a href="#️-the-stopwatch">⏱️ The stopwatch</a></td>
<td><a href="#-the-idea-in-one-picture">💡 The idea in one picture</a></td>
</tr>
<tr>
<td><a href="#️-the-five-tools">🛠️ The five tools</a></td>
<td><a href="#-how-i-tested-it">🔬 How I tested it</a></td>
</tr>
<tr>
<td><a href="#-results">📊 Results</a></td>
<td><a href="#-what-it-proves--what-it-does-not">✅ What it proves, ❌ what it does not</a></td>
</tr>
<tr>
<td><a href="#-four-things-i-did-not-expect">🤯 Four things I did not expect</a></td>
<td><a href="#-do-it-yourself">🚀 Do it yourself</a></td>
</tr>
<tr>
<td><a href="#-where-everything-is">📦 Where everything is</a></td>
<td><a href="#-mistakes-and-limits">🧾 Mistakes and limits</a></td>
</tr>
<tr>
<td><a href="#-credits-and-licence">🙏 Credits and licence</a></td>
<td></td>
</tr>
</table>

## 📖 Words you need (plain English)

You do not need a machine learning background to follow this. These are the only terms used.

| Word | What it means here |
|---|---|
| 🤖 **Model** | The AI program that reads text and writes text back. This study uses **Inkling 2 Mini**, an open model from Thinking Machines Lab that anyone may download. |
| 💬 **Prompt** | Everything the model is given to read before it answers: your question plus any instructions placed in front of it. |
| 🔤 **Token** | The unit a model reads and writes in. A token is a small piece of text, roughly three quarters of an English word. Models are billed per token, and reading more tokens takes more time. |
| 🔧 **Tool** | A small program the model can ask to have run for it, because a model alone cannot see today's date, search the web or remember a note. Here every tool is a **command-line tool**: you type its name and some options, it prints text. |
| ⌨️ **Command** | One line that runs a tool, for example `dateit nth 3 thursday 2027-11` ("what date is the third Thursday of November 2027?"). |
| 📘 **Manual** | The instructions that explain a tool: its `--help` text, listing every option. For the five tools here the manuals add up to about 5,200 tokens. The usual way to give a model a tool is to paste the manual into the prompt on every request. |
| 📦 **Stock model** | The model exactly as its makers released it, with no extra training from me. |
| ⚖️ **Weights** | The billions of numbers inside a model that hold what it knows. "Tools in the weights" means the knowledge of the tools lives in those numbers and not in the prompt. |
| 🎓 **Fine-tuning** (training) | Showing a model thousands of examples so its weights shift and it picks up a new skill. |
| 🧩 **LoRA adapter** | A small add-on file of extra weights produced by fine-tuning. The big model stays untouched; the adapter clips on top. Mine is 1.5 GB against a 19.5 GB model. |
| 🏋️ **Tinker** | Thinking Machines Lab's paid service that does the fine-tuning on their computers, so you need no graphics card of your own. |

<details>
<summary>🧪 Seven more words, for the testing sections (blind test, frozen world, arm, baseline, within the noise, seed, pre-registration)</summary>

| Word | What it means here |
|---|---|
| 🙈 **Blind test** | A list of requests written by someone who never saw the training examples, kept sealed until the model is finished. It checks that the model learned the tools and did not just memorise my wording. |
| 🧊 **Frozen world** | A sealed test environment where the date never changes and every web address returns the same made-up page every time. It lets me run the model's commands for real and get the same result on every run. |
| 🥊 **Arm** | One contestant in the comparison: a model plus a way of prompting it. |
| 📏 **Baseline** | The contestant to beat. Here: the stock model reading the full manuals. |
| 🎲 **Within the noise** | A gap small enough that luck could explain it. I give a range with each difference; if the range includes zero, the gap is not proven. |
| 🌱 **Seed** | The starting number for the randomness in training. Train twice with two seeds and you get two slightly different models. |
| 📝 **Pre-registration** | Writing down what you will measure and what counts as success *before* you see any results, so you cannot move the goalposts afterwards. |

</details>

## 💡 The idea in one picture

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/media/diagrams/idea-dark.png">
<img src="docs/media/diagrams/idea-light.png" width="760" alt="Two ways to give a model tools. The usual way: your request of about 10 tokens plus five manuals of about 5,200 tokens, sent on every request, are read by the stock model, 5,201 tokens in all, before it writes a command. This study: your request plus one short instruction of about 50 tokens are read by the trained model, 63 tokens in all, before it writes a command. Both commands are then checked for the same result.">
</picture>
</p>

A person who has used a tool for a year does not open the manual each time. I wanted to know whether a model can get to the same place: learn the tools once, in training, and then work from a prompt with no tool text in it.

The question matters most for small models running on your own computer, where every extra token in the prompt is time you sit and wait: 8.8 seconds against 0.6 on my Mac. [The stopwatch](#️-the-stopwatch) has the details.

## 🛠️ The five tools

All five are real programs you can install and use. They are free and need no account or API key. Their source is in [`tools/`](tools/).

- 📰 **`fetch_trending`**: Current news headlines for one or more topics
  - Everyday request: "2 each for trucks and games"
  - The command a model should write: `fetch_trending -n 2 trucks games`
- 🔎 **`web_search`**: Web search results
  - Everyday request: "quick search on fountain pen ink for sketching, 3 urls"
  - The command a model should write: `web_search -n 3 --urls-only fountain pen ink for sketching`
- 📄 **`readit`**: Reads a web page as clean text; can search inside it or continue where it stopped
  - Everyday request: "what does that page say about the museum?"
  - The command a model should write: `readit --grep museum https://...`
- 📅 **`dateit`**: Dates, time zones and date arithmetic
  - Everyday request: "third thursday of november 2027"
  - The command a model should write: `dateit nth 3 thursday 2027-11`
- 🗒️ **`memit`**: Saves notes and finds them again
  - Everyday request: "pull up the passport note"
  - The command a model should write: `memit find passport`

Between them the tools have 18 subcommands and about 40 options. That is what the 5,200 tokens of manual describe, and what the trained model has to carry in its weights.

## 🔬 How I tested it

### 🥊 The contestants

Same model underneath, same requests, one try each.

| Contestant | Model | What is in its prompt | First prompt |
|---|---|---|---|
| 🧠 **Trained** | Inkling 2 Mini + my adapter | One short instruction. No tool is declared, no manual. | 63 tokens |
| 📘 **Stock + manuals** (the baseline) | Inkling 2 Mini as released | A general "run a command" tool, the same instruction, and the five full manuals | 5,201 tokens |
| 🧰 Stock + tools as functions | Inkling 2 Mini as released | Each tool declared separately with its manual, plus "keep the answer short" | 6,193 tokens |
| 🫥 Stock + nothing | Inkling 2 Mini as released | The trained model's prompt exactly | 63 tokens |

To be fair to the stock model, the baseline is whichever stock setup scored best *on the test itself*.

### 🎯 How a command is scored: I run it

I do not compare the text of the command with an answer key, because there are many right ways to type the same thing. I **run** what the model wrote, inside the frozen world, and check that it prints what a reference command prints.

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/media/diagrams/scoring-dark.png">
<img src="docs/media/diagrams/scoring-light.png" width="760" alt="How a command is scored. The request goes to the model, the model writes a command, the frozen world runs it and returns the output, and the model answers. The scorer runs the reference command in the same world; the first command is right when the output and exit code are the same.">
</picture>
</p>

So `web_search -n 3 "pen ink"` and `web_search "pen ink" -n 3` both count, and a command with an invented option fails because the tool rejects it.

### 🙈 Three sealed tests, three rounds

A model can look brilliant on requests that resemble its training examples. So each round ended with a **blind test**: requests written by a language model that was given the manuals and the rules of the test world and never saw my training data, with the file's fingerprint (its SHA-256 hash) recorded before any training or testing.

Reading a blind test's failures to improve the training "spends" it, so every round needed a fresh one.

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/media/diagrams/rounds-dark.png">
<img src="docs/media/diagrams/rounds-light.png" width="640" alt="The three rounds. Round 1: 3,996 training conversations, adapter v1, blind test 1 of 120 requests, which found invented options on unfamiliar wording. Round 2: 2,379 more conversations, adapter v2, blind test 2 of 160 requests by a new author, which found a tool sometimes run when nobody asked. Round 3: 1,796 more conversations, half needing no tool, adapter v3 trained twice, blind test 3 of 200 requests.">
</picture>
</p>

Each round's plan was written and committed before its results existed: [`PREREG.md`](study/PREREG.md), [`PREREG-2.md`](study/PREREG-2.md), [`PREREG-3.md`](study/PREREG-3.md).

<details>
<summary>🏗️ How the training conversations were made</summary>

1. A generator writes thousands of everyday requests for every tool, option and subcommand, in many wordings, together with the right command for each.
2. Every command is **actually run** in the frozen world, so the tool output in each conversation is real.
3. The final answer of each conversation is written by the stock model itself after it sees the tool's output. The model is being taught to write the command; its way of answering is its own.
4. Requests that need no tool at all are mixed in ("write a limerick", "set an alarm"), with a plain answer and no command, so the model also learns when to keep its hands off.
5. Any generated request that shares five words in a row with a request in a blind test that already existed is thrown out. Training data made in earlier rounds could not be checked against a later test: 16 of the third test's 200 requests share five words in a row with it, and the results are also reported without those.

The generator is in [`study/code/`](study/code/) and the finished data is on Hugging Face.

</details>

## 📊 Results

### 🏁 The third blind test: 200 requests nobody had seen

140 requests need a tool; 60 need none. "Trained" is adapter v3, the first of its two training runs.

<p align="center">
<img src="docs/media/chart-scoreboard.svg" width="560" alt="Bar chart of the third blind test, trained model against stock model with manuals. Right first command: 108 against 102 of 140. No tool call when none was needed: 60 against 48 of 60. Tokens read before the first word: 63 against 5,201.">
</p>

<p align="center"><sub>The three headline rows of the table below, drawn to scale. On a phone, swipe the table sideways to see every column.</sub></p>

| | 🧠 Trained | 📘 Stock + manuals | 🧰 Stock + functions | 🫥 Stock + nothing |
|---|---|---|---|---|
| ✅ Right first command, of 140 | **108** (77%) | 102 (73%) | 88 (63%) | 0 |
| 🤚 No tool call when none was needed, of 60 | **60** | 48 | 50 | 59 |
| 🎯 Whole job done exactly as the reference, of 140 | **106** | 72 | 67 | 0 |
| 💬 Finished with an answer, of 200 | **197** | 170 | not counted | not counted |
| 🚫 First calls the tool rejected as malformed | 6 of 134 | **1 of 129** | 1 of 125 | no calls |
| 🔤 Tokens read before the first word | **63** | 5,201 | 6,193 | 63 |
| 🔤 Tokens read per request, all turns | **363** | 11,492 | 12,900 | 63 |
| 💵 List price for all 200 requests | **$0.022** | $0.383 | $0.422 | $0.034 |

How to read it:

- **Right first command, 108 against 102.** A lead of 4.3 points, with a range of -5.0 to +13.6. The range includes zero, so on this one test the lead could be luck. The second training run (104) and my later rerun (112 against 103) came out ahead too. A loss of more than 10 points is ruled out, which was the bar I set in advance.
- **The stock model with nothing scored 0.** It has no way to know the tools exist. That row is the evidence that the trained model's skill comes from its weights.
- **No tool when none was needed, 60 against 48.** A 20-point lead with a range of +10 to +30. This one is real.
- **The price.** The trained model reads 3% of the tokens. A service that remembers a repeated prompt (prompt caching) would shrink the price gap a lot, so treat $0.022 against $0.383 as the uncached case.

### ⏱️ The stopwatch

Both contestants on the same Mac Studio (M1 Ultra, 64 GB), running a 4-bit build of Inkling 2 Mini: one with the trained adapter loaded and no manuals, the other stock with the manuals in the prompt. The model is already in memory, nothing is cached between requests, and the prompts are the exact ones from the test, for twelve of its requests.

| Contestant | Tokens to read | ⏱️ First word | 🏁 Command written |
|---|---|---|---|
| 🧠 Trained model, no manuals | 60 | **0.59 s** (0.50 to 0.63) | **2.77 s** (2.29 to 3.35) |
| 📘 Stock model + the five manuals | 5,198 | 8.78 s (8.76 to 8.80) | 12.25 s (10.84 to 14.64) |
| 📘 The same, with the manuals already cached in memory | 5,198 | 0.26 s (0.21 to 0.46) | not timed |

Each number is the middle one of twelve requests, with the lowest and highest in brackets. The scripts, the raw results and how to run them on your own Mac are in [`study/timing/`](study/timing/).

How to read it:

- **Reading the manuals is the wait.** This Mac reads about 590 tokens a second, so 5,200 tokens is nearly nine seconds before the first word. With sixty tokens the first word comes in about 0.6 seconds.
- **The trained model is done before the other one starts.** It has the whole command written 2.8 seconds after the request arrives. The stock model is still reading its manuals then, and finishes at 12.3 seconds.
- **The adapter is not free.** It is loaded beside the model as an add-on, and that slowed the writing from 23 tokens a second to 17. That cost is already inside the 2.8 seconds.
- **This is a stopwatch, not a second accuracy test.** The Mac runs a compressed (4-bit) copy of the model. On these twelve requests it called the right tool every time and wrote the same command as the Tinker run on eight; the other four differ in an option, a search word or the order of options. Every accuracy number on this page comes from the 200-request test on Tinker.
- **A cache hides it, while the cache lasts.** With the manuals kept in memory from an earlier request the stock model starts in a quarter of a second. An agent that runs a few times a day does not get that: every call starts cold.
- **In the cloud it is money, not time.** On Tinker's servers both versions returned their first turn in about 2.3 seconds (24 timed requests each). Big server GPUs read 5,200 tokens in a blink. There the manuals cost about 17 times more per request.
- **A slower computer waits longer.** These numbers are one machine. A laptop reads more slowly than a Mac Studio, so the gap grows.

This was measured after the study was finished and is not part of its plans. The scripts and the raw timings are in [`study/timing/`](study/timing/).

### 🔧 Tool by tool

Right first commands on the third blind test.

<p align="center">
<img src="docs/media/chart-tools.svg" width="560" alt="Bar chart of right first commands per tool on the third blind test, trained against stock with manuals: dateit 26 and 21 of 30, readit 26 and 24 of 32, web_search 20 and 12 of 26, fetch_trending 19 and 23 of 28, memit 17 and 22 of 24.">
</p>

<details>
<summary>🔢 The same numbers as a table</summary>

| Tool | Requests | 🧠 Trained | 📘 Stock + manuals | Who is ahead |
|---|---|---|---|---|
| 📅 `dateit` | 30 | 26 | 21 | 🧠 trained |
| 📄 `readit` | 32 | 26 | 24 | 🧠 trained |
| 🔎 `web_search` | 26 | 20 | 12 | 🧠 trained (see the surprise below) |
| 📰 `fetch_trending` | 28 | 19 | 23 | 📘 manuals |
| 🗒️ `memit` | 24 | 17 | 22 | 📘 manuals |
| **All five** | **140** | **108** | **102** | 🧠 trained, by 6 |

</details>

> [!NOTE]
> Leave `web_search` out and the stock model is slightly ahead: 88 against 90.

### 📈 All three rounds

Each row is that round's newest adapter on that round's fresh blind test, against the stock model reading the manuals.

<p align="center">
<img src="docs/media/chart-rounds.svg" width="560" alt="Bar chart of all three rounds, trained against stock with manuals. Right first command: 69 and 65 of 80, 86 and 73 of 110, 108 and 102 of 140. No needless tool call: 38 and 30 of 40, 45 and 40 of 50, 60 and 48 of 60.">
</p>

<details>
<summary>🔢 The same numbers as a table</summary>

| Round | Blind test | 🧠 Trained: right first command | 📘 Stock + manuals | 🧠 Trained: no needless call | 📘 Stock + manuals |
|---|---|---|---|---|---|
| 1 | 120 requests (80 tool, 40 none) | 69 of 80 | 65 of 80 | 38 of 40 | 30 of 40 |
| 2 | 160 requests (110 tool, 50 none) | 86 of 110 | 73 of 110 | 45 of 50 | 40 of 50 |
| 3 | 200 requests (140 tool, 60 none) | 108 of 140 | 102 of 140 | 60 of 60 | 48 of 60 |

</details>

> [!WARNING]
> The round-1 adapter did **not** hold up on blind test 2 (65 of 110, behind the manuals' 73). That is why there is a round 2, and why one blind test is never enough.

<details>
<summary>🔢 The four questions I fixed in advance for round 3, with their answers</summary>

Differences are in percentage points, paired over the same requests, with a 95% range from 10,000 bootstrap draws.

| Question | First training run | Second training run | Verdict |
|---|---|---|---|
| Is the trained model no worse than the manuals (not more than 10 points behind)? | +4.3 (-5.0 to +13.6) | +1.4 (-7.9 to +10.0) | ✅ Not worse, the bar I set. Ahead on both runs, inside the noise. |
| The same, leaving out the 26 `web_search` requests | -1.8 (-11.4 to +7.9) | -3.5 (-14.0 to +6.2) | ⚠️ The 10-point bar is not met without that tool |
| Did round 3 lose ground against round 2's adapter? | +3.6 (-3.6 to +10.7) | +0.7 (-6.4 to +7.9) | ✅ No ground lost |
| Fewer needless calls than round 2's adapter? | +6.7 (+1.7 to +13.3) | +1.7 (-6.7 to +10.0) | ✅ on one run, ❌ not shown on the other |
| Do its answers report the tool's output more often? | 0.0 (-4.1 to +5.0) | -2.4 (-5.6 to 0.0) | ❌ Not shown. Round 2 was already at 95%. |

Full write-ups: [`RESULTS.md`](study/RESULTS.md), [`RESULTS-2.md`](study/RESULTS-2.md), [`RESULTS-3.md`](study/RESULTS-3.md).

</details>

## ✅ What it proves, ❌ what it does not

| ✅ Shown | ❌ Not shown |
|---|---|
| A model can carry five tools in its weights and use them from a 63-token prompt about as accurately as the stock model reading 5,201 tokens of manuals. Tested on three blind tests. | That training **beats** the manuals. The 4-point lead is inside the noise. |
| The trained model is far better at leaving tools alone when none is needed (60 of 60 against 48 of 60). | That this holds on every training run. The second run of the same recipe scored 57 of 60. |
| It finishes the whole job more often (106 against 72 exact, 197 against 170 answered). | That its final answers are better. My automatic check could not tell the contestants apart. |
| The knowledge is in the weights: the same model without the adapter and without manuals scores 0. | That it is faster **everywhere**. On cloud servers both versions took about 2.3 seconds, and with the manuals cached the stock model starts just as fast. The saving in time is for cold starts on your own hardware. |
| It starts 15 times sooner on a Mac with nothing cached: 0.6 seconds before the first word against 8.8, and the command is written in 2.8 seconds against 12.3. And it costs a few dollars: $2.29 of training per run, about $23 for all three rounds including my mistakes. | That it carries over to other tools, other models, or the real, messy internet. The tools ran against a made-up web. |

## 🤯 Four things I did not expect

**1. 🏷️ A tool's name can trip the stock model.** In round 2 the trained model looked 12 points ahead. Almost all of that was one tool. Given the manual for a program called `web_search`, the stock model kept trying to call a *function* called `web_search`, which it had never been given, and nothing ran. On the other four tools the two were level. If you name a tool like something the model already expects to exist, it may reach for the version in its head. I report the result with and without that tool for this reason.

**2. 🍕 The stock model gets handsy.** Asked to order a pizza, play some jazz or phone a sister, the stock model with the manuals went through the saved notes, or went looking around the computer for a music player. The trained model said it could not do that and moved on. Some of this is my test's doing: the stock model is handed a general "run any command" tool, and exploring is what a helpful assistant does with one.

**3. 🎲 Two training runs disagree as much as two versions do.** I trained the round-3 recipe twice. The runs scored 108 and 104 on commands and 60 and 57 on leaving tools alone, and disagreed on 26 of the 140 tool requests. (A third run, made later while testing the guide, scored 112 and 59.) That spread is as large as the improvement I was trying to measure between rounds. One training run proves little.

**4. 🔍 Count the baseline's tokens before you believe your own win.** In round 3 the trained model first looked 10 points ahead. The stock model's prompt was 2,844 tokens where it should have been 5,201: I had handed it the short manuals by mistake. With the full manuals the lead fell to 4. Both runs are published.

## 🚀 Do it yourself

The full walk-through, with what you should see at every step and a troubleshooting table, is in **[REPRODUCE.md](REPRODUCE.md)**. The short version:

| Step | What you do | Cost |
|---|---|---|
| 1️⃣ | `git clone https://github.com/shoemoney/tools-in-the-weights && cd tools-in-the-weights && ./setup.sh` | free |
| 2️⃣ | Run the five tools by hand in the frozen world | free |
| 3️⃣ | Download the training data from Hugging Face | free |
| 4️⃣ | Recompute every round-three number on this page from my saved logs | free |
| 5️⃣ | Get a Tinker key | free to sign up |
| 6️⃣ | Ask what training will cost (it prints the price first) | free |
| 7️⃣ | Train your own adapter | $2.29, plus up to about $1.40 for its progress checks |
| 8️⃣ | Run the blind test on the stock model and on yours | about $0.40 |

I followed the guide myself from a clean checkout before publishing it: setup took under four minutes, training 37 minutes, and the fresh adapter scored 112 of 140 against 103 for the stock model with the manuals, and 59 of 60 against 48. That rerun came after the study was finished, so it sits in an addendum to [`RESULTS-3.md`](study/RESULTS-3.md) and not in the tables above.

You need Linux or macOS, Python 3.11 or newer and Go 1.26 or newer. You do **not** need a graphics card: the model runs on Tinker's servers.

```bash
git clone https://github.com/shoemoney/tools-in-the-weights
cd tools-in-the-weights
./setup.sh          # builds the tools, runs 253 tests, costs nothing
```

> [!TIP]
> Steps 1 to 4 let you check my arithmetic without an account or a cent. Steps 5 to 8 train the model from my data and test it, for under $5.

## 📦 Where everything is

| What | Where |
|---|---|
| 📓 This write-up, the plans, the results, the test rig, the five tools | this repository |
| ⚖️ The trained adapters: v1, v2 (two runs), v3 (two runs) | 🤗 [`shoemoney/Inkling-2-Mini-five-tools-LoRA`](https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA) |
| 📚 The training conversations, the three blind tests, every per-request log | 🤗 [`shoemoney/tools-in-the-weights`](https://huggingface.co/datasets/shoemoney/tools-in-the-weights) |
| 🧬 The base model | 🤗 [`thinkingmachines/Inkling-2-Mini`](https://huggingface.co/thinkingmachines/Inkling-2-Mini) |

```
tools-in-the-weights/
├── README.md            you are here
├── REPRODUCE.md         step by step, with expected output
├── setup.sh             one-time setup, free
├── study/
│   ├── PREREG*.md       the three plans, written before each round's results
│   ├── RESULTS*.md      the three full write-ups
│   ├── blind*.jsonl     the three blind tests
│   ├── code/            generator, frozen world, scorer, training, evaluation
│   ├── world/           the rules of the frozen world
│   ├── evidence*/       every request I ran, with the full conversation
│   └── analyse3.py      turns the logs into the tables above
├── tools/               the five tools at the exact versions tested
└── docs/media/          the video, the GIF and the script that renders them
```

## 🧾 Mistakes and limits

I would sooner you heard these from me.

- **I ran the baseline wrong once** (the short manuals, above). The correct run was made after the trained model's scores existed. Only the manual setting changed, and both runs are published in `study/evidence3/`.
- **My first training data had a bug.** In round 1 some of the sampled answers were the model's private scratch notes and not its answer. I caught it by reading the data before training, and fixed and regenerated it. That, and three sampling runs that aborted, is why sampling cost several times its estimate in round 1.
- **The third blind test is less independent than the second.** Its author was the same family of language model that wrote the first blind test, whose misses shaped the later training data. The outside model I had planned failed to run, and the second test's author was not available that day. 49 of its 140 tool requests share four words in a row with a training request, against 24 of 110 on the second test (web addresses aside). I split the result by that overlap and saw no sign the trained model leans on it, but the ranges are wide.
- **`memit` got worse in round 3** (22 of 24 down to 17 of 24, on both training runs). The misses are mixed-up option names. I do not know which training change caused it.
- **The trained model sometimes invents things.** Once it wrote `bun buy 2 trucks 2 games`, a program that does not exist. The video keeps that take in.
- **"Right" is strict.** A sensible command the test's author did not list is scored wrong. This counts against the stock model more often than against the trained one.
- **A made-up web.** Search results and news pages in the frozen world are invented, which makes scoring repeatable and says nothing about search quality on the real internet.
- **Speed was timed on one Mac only**, after the study, and only up to the first written command: how long before the first word, and how long until the command is written. Running the tool and writing the final answer were not timed.
- **Not measured:** other models, other tools.

<details>
<summary>✏️ What was edited for the public copies of the plans and results</summary>

The plans and results in `study/` are the working documents. For this release, folder paths on my machines were replaced with paths inside this repository, the private addresses of my training runs were replaced with the Hugging Face location of the same adapters, twelve phrases about how the blind tests were written were reworded, and three notes were adjusted for this layout (two now name `RIG.md`, and one says that two earlier studies are not included here). No hypothesis, measure, margin or number was changed. The blind files are byte-for-byte the files that were tested; the third one's SHA-256 is `e04e6d3fefff42dfde200bc5370d5a9a90cf2b74ce7e83f070a85dc08206610e`, as recorded in `PREREG-3.md` before the runs.

</details>

## 🙏 Credits and licence

- 🧬 **[Thinking Machines Lab](https://thinkingmachines.ai)** made **Inkling 2 Mini** and released it openly under Apache 2.0, and built **Tinker**, which did every training run and every test here. This study exists because both are open to tinkerers.
- 📚 The training loop, the prompt formats and the cost estimates come from the open **[Tinker cookbook](https://github.com/thinking-machines-lab/tinker-cookbook)**.
- ⚖️ **Licences:** code is MIT ([`LICENSE`](LICENSE)). The write-ups, the training data and the blind tests are CC BY 4.0 ([`LICENSE-TEXT`](LICENSE-TEXT)). The adapters are Apache 2.0, the same as the model they attach to.

---

> [!TIP]
> Found a hole in the method? Open an issue. Being shown where I am wrong is the reason this is public.

<p align="center">
<a href="REPRODUCE.md">🚀 Reproduce it</a> &nbsp;·&nbsp;
<a href="study/RESULTS-3.md">📊 Round 3 results</a> &nbsp;·&nbsp;
<a href="https://huggingface.co/datasets/shoemoney/tools-in-the-weights">📚 Data</a> &nbsp;·&nbsp;
<a href="https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA">⚖️ Adapters</a> &nbsp;·&nbsp;
<a href="#">⬆️ Back to top</a>
</p>

<p align="center"><sub>Made by <a href="https://github.com/shoemoney">Jeremy Schoemaker</a> in Texas, one blind test at a time. 🤠 No manuals were read in the making of 108 commands.</sub></p>
