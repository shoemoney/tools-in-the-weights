# 🧪 Reproduce it, step by step

This page takes you from an empty folder to the numbers in the README. Every command is copy and paste. Steps 1 to 4 are free and need no account. Steps 5 to 8 use Tinker, the paid training service, and cost under $5 in total.

New to the words used here (model, prompt, token, adapter)? Read the [glossary in the README](README.md#-words-you-need-plain-english) first. It takes three minutes.

| Step | What you do | Cost | Time |
|---|---|---|---|
| 1 | Get the code and run the setup script | free | about 5 minutes |
| 2 | Try the five tools by hand | free | 2 minutes |
| 3 | Download the training data and the tests | free | 1 minute |
| 4 | Recompute every round-three number in the README from my logs | free | 1 minute |
| 5 | Get a Tinker key | free to sign up | 5 minutes |
| 6 | Ask what training will cost | free | 1 minute |
| 7 | Train your own copy of the model | $2.29 for training, plus up to about $1.40 for its progress checks | about 40 minutes |
| 8 | Run the blind test on both models | about $0.40 | a few minutes |

## What you need first

- A computer with **Linux or macOS**. On Windows, use WSL (the Linux shell Microsoft ships).
- **git**, **Python 3.11 or newer**, and **Go 1.26 or newer** (https://go.dev/dl/). Check with `python3 --version` and `go version`.
- About 3 GB of free disk space. No graphics card is needed: the model runs on Tinker's servers, not on your machine.

## Step 1: get the code and set it up (free)

```bash
git clone https://github.com/shoemoney/tools-in-the-weights
cd tools-in-the-weights
./setup.sh
```

The script makes a private Python environment in `.venv/`, installs the Tinker cookbook, builds the three Go tools, downloads the model's tokenizer (the small file that turns text into tokens) and runs the tests. Nothing in this step talks to a paid service.

**You should see** a line starting `252 passed, 1 skipped` (the skipped test checks my original round-one files, which are not on your machine) and then:

```
Setup done: the five tools run and every test passed. Next: REPRODUCE.md, step 3.
```

Every later command is run from the repository's top folder unless it says otherwise. Set two shortcuts there now; the later steps use them:

```bash
export REPO=$PWD PY=$PWD/.venv/bin/python
```

If you open a new terminal window, `cd` back to the folder and run that line again.

## Step 2: try the five tools by hand (free)

The study never lets the tools touch the real internet. They run inside a "frozen world": the date is always Thursday 2026-11-26 and every web address returns the same made-up page every time. That is what makes the scoring repeatable. Try it:

```bash
cd $REPO/study/code
PYTHONPATH=$PWD $PY - <<'EOF'
import world as W
with W.episode([]) as w:
    for command in ["dateit nth 3 thursday 2027-11",
                    "web_search -n 2 --urls-only sourdough starter",
                    "fetch_trending -n 2 space",
                    "memit add 'Bring the tarp to the allotment' --tag garden",
                    "memit list"]:
        print("$", command)
        print(W.tool_text(W.run(command, w)))
EOF
cd $REPO
```

**You should see** `2027-11-18 (Thursday)` for the first command, two addresses ending in `.example` for the search, two made-up headlines, and your note listed back. The rules of this world are in [`study/world/README.md`](study/world/README.md).

To read a tool's manual, the same text the "stock" model is given, run for example `tools/itkit/bin/dateit --help`.

## Step 3: download the data (free)

```bash
cd $REPO
.venv/bin/hf download shoemoney/tools-in-the-weights --repo-type dataset --local-dir data
```

This puts the training conversations, the validation and test files and their manifests in `data/` (about 70 MB, with a copy of the blind tests and the logs). The three blind tests are also already in `study/` (`blind.jsonl`, `blind2.jsonl`, `blind3.jsonl`).

Open one training example to see what the model learns from:

```bash
head -n 1 data/train3.jsonl | $PY -m json.tool | head -n 40
```

It is a short conversation: a one-sentence instruction, a request and the reply. This first one has no command in it, on purpose: half of round three's examples teach the model when *not* to reach for a tool. In the others the reply is a command, followed by what the tool printed and a final answer.

## Step 4: recompute the round-three numbers from my logs (free)

Every request I ran is saved, with the full conversation, in `study/evidence3/`. This step rebuilds the README's round-three tables (the scoreboard, the tool-by-tool table and the planned comparisons) from those files, so you can check my arithmetic without spending anything.

```bash
cd $REPO
mkdir -p logs
cp -r study/evidence3/blind3-* logs/
gunzip -r logs
$PY study/analyse3.py logs data > my-analysis.txt
diff my-analysis.txt study/evidence3/analysis.txt && echo "identical"
```

**You should see** `identical`. Open `my-analysis.txt`: the first table is the scoreboard (108, 104, 103, 102, 92, 88, 0), followed by the four planned comparisons with their ranges.

## Step 5: get a Tinker key

Tinker is the training service from Thinking Machines Lab, the lab that made the model. Sign up at https://thinkingmachines.ai/tinker, add a few dollars of credit, create an API key in the console and put it in your shell:

```bash
export TINKER_API_KEY=paste-your-key-here
```

Keep the key out of files you share. Training prints its price before it spends anything (step 6). The blind test in step 8 reports what it cost after it has run: about $0.40 for both models.

## Step 6: ask what training will cost (free)

```bash
cd $REPO/study/code
export PYTHONPATH=$PWD DATA=$REPO/data
$PY train.py data_path=$DATA \
  base_train=$DATA/train.r3.jsonl base_valid=$DATA/valid.r3.jsonl \
  extra_train=$DATA/train2.r3.jsonl,$DATA/train3.jsonl \
  extra_valid=$DATA/valid2.r3.jsonl,$DATA/valid3.jsonl \
  dry_run=True
```

**You should see** `"train": 8171` near the top and, at the bottom, `"steps": 256`, `"training_estimate_usd": 2.28941925` and `"validation_estimate_usd": 1.373928`. The first is the price of the training itself. The second is the estimated price of the progress checks the run makes on the held-back examples along the way. Nothing has been spent yet.

## Step 7: train ($2.29, plus up to about $1.40 for progress checks)

The same command without `dry_run=True`, plus a folder for the logs:

```bash
$PY train.py data_path=$DATA \
  base_train=$DATA/train.r3.jsonl base_valid=$DATA/valid.r3.jsonl \
  extra_train=$DATA/train2.r3.jsonl,$DATA/train3.jsonl \
  extra_valid=$DATA/valid2.r3.jsonl,$DATA/valid3.jsonl \
  log_path=$REPO/logs/my-v3
```

These are the study's settings: LoRA rank 32, one pass over the data, batches of 32, learning rate 0.00054, 256 steps, seed 0. Add `seed=1` for the second run I report.

When it finishes, your adapter's address is in the log folder:

```bash
export ADAPTER=$(grep -o 'tinker://[^"]*sampler_weights/final' $REPO/logs/my-v3/checkpoints.jsonl | tail -n 1)
echo $ADAPTER
```

## Step 8: run the blind test (about $0.40)

First the stock model reading the full manuals. `TOOLSKIT_MANUAL=full` matters: without it the stock model gets a shorter manual and scores lower (I made that mistake once; see "Changes from the plan" in [`study/RESULTS-3.md`](study/RESULTS-3.md)).

```bash
export TOOLSKIT_MANUAL=full
$PY eval.py --data-path $DATA --test-file ../blind3.jsonl \
  --arms manual --max-tokens 1024 --max-prompt-tokens 16384 \
  --log-path $REPO/logs/mine/blind3-manual-plain-full
```

Then your trained model, with no manuals:

```bash
$PY eval.py --data-path $DATA --test-file ../blind3.jsonl \
  --model-path $ADAPTER --adapter-label v3 --arms adapter \
  --max-tokens 1024 --max-prompt-tokens 16384 \
  --log-path $REPO/logs/mine/blind3-v3
```

Each run prints a summary when it ends. Look for `first_command_right` (mine: 102 of 140 for the stock model, 108 of 140 for the trained one) and `no_tool_right` (mine: 48 and 60 of 60). To check the prompt sizes before spending, add `--dry-run` to either command: it prints the first request's prompt size for each contestant, which should be about 5,200 tokens for `manual` and about 60 for `adapter`. My stock-model run cost $0.38 and the trained-model run $0.02 at list prices.

**Your numbers will not match mine exactly.** The model picks its words with some randomness, each request is run once, and two training runs on the same data differ (mine scored 108 and 104). A result within a few requests of mine is a successful reproduction.

**I followed this guide myself.** On 2026-11-27 I ran steps 1 to 8 from a clean checkout, exactly as written. Training took 37 minutes and each test run about a minute. The stock model with the manuals scored 103 of 140 and 48 of 60; the freshly trained adapter scored 112 of 140 and 59 of 60. That run was made after the study was finished, so it is reported as an addendum in [`study/RESULTS-3.md`](study/RESULTS-3.md) and is not in the study's tables. Its logs are in `study/evidence3/guide-rerun/`.

## Going further

- **The other arms.** `--arms manual,native --answer-hint` runs two stock setups, the manual one and one with the tools declared as functions, each with a "keep it short" line added; `--arms bare` runs it with no manuals at all (it scores 0).
- **Use my trained adapters instead of training.** They are at https://huggingface.co/shoemoney/Inkling-2-Mini-five-tools-LoRA, one folder per training run. They are LoRA files in the format Tinker exports.
- **Rebuild the training data from nothing.** [`study/RIG.md`](study/RIG.md) has the commands for all three rounds. The requests and commands are generated on your machine for free; the final answers are sampled from the stock model on Tinker, which cost me about $4.60 at list prices across the three rounds, plus about $2 of round-one runs that aborted.
- **The plans.** `study/PREREG.md`, `PREREG-2.md` and `PREREG-3.md` were written before each round's results existed. `study/RESULTS*.md` are the full write-ups.

## If something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| `Go is not installed` | `setup.sh` could not find Go | Install it from https://go.dev/dl/ and run `./setup.sh` again |
| `Python 3.11 or newer is needed` | Your default Python is older | `PYTHON=/path/to/python3.12 ./setup.sh` |
| `no binary for readit in ...` | The Go tools are not built | `(cd tools/llm_web_tools && make build)` |
| `ModuleNotFoundError: No module named 'world'` | The command was run from the wrong folder | `cd $REPO/study/code` and `export PYTHONPATH=$PWD` |
| `$PY: command not found` or an empty `$REPO` | A new terminal window lost the shortcuts | `cd` to the repository folder and run `export REPO=$PWD PY=$PWD/.venv/bin/python` |
| `TINKER_API_KEY` missing or refused | No key in this shell | Do step 5 again in the same terminal window |
| The stock model's first prompt is about 2,800 tokens, not 5,200 | `TOOLSKIT_MANUAL=full` is not set | `export TOOLSKIT_MANUAL=full` and run it again |
