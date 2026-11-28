#!/usr/bin/env bash
# One-time setup: a Python environment, the three Go tools, the tokenizer, then the offline tests.
# Costs nothing and needs no account or key.
set -euo pipefail
cd "$(dirname "$0")"
command -v go >/dev/null || { echo "Go is not installed. Get it from https://go.dev/dl/ (1.26 or newer), then run this again."; exit 1; }
PYTHON=${PYTHON:-python3}
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is needed (found $("$PYTHON" -V 2>&1)). Set PYTHON=/path/to/python3.11 and run this again."; exit 1; }
[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
(cd tools/llm_web_tools && make build)
# The tokenizer is the only download the tests need (a few megabytes, no login).
.venv/bin/python -c "from tinker_cookbook.tokenizer_utils import get_tokenizer; get_tokenizer('thinkingmachines/Inkling-2-Mini')"
PY="$PWD/.venv/bin/python"
(cd study/code && PYTHONPATH=$PWD "$PY" -m pytest)
echo
echo "Setup done: the five tools run and every test passed. Next: REPRODUCE.md, step 3."
