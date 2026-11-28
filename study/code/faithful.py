"""A deterministic check that a final answer reports what the tool printed.

``answer_reports_output(tool_output, answer)`` is deliberately conservative: it prefers passing a fine answer over
failing it. Used three ways: to find sampled training answers that wave the tool's results away (``prepare.py
--repair-answers``), to reject such an answer while sampling supplement three, and as a per-episode evaluator score.

tool_output is the text the model was shown (``world.tool_text``): stdout, then stderr, then ``[exit N]`` when the call
did not exit 0.
"""

from __future__ import annotations

import re

URL = re.compile(r"https?://[^\s\"'<>)\]]+", re.I)
EXIT = re.compile(r"\[exit (\d+)\]\s*$")
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
NUMERIC = re.compile(r"[0-9][0-9:./,\-+]*[0-9]")  # 2026-12-02, 04:30, 1,234, 3.5 (two characters or more)

DISMISSALS = (
    "not reliable", "unreliable", "no reliable", "not a reliable", "fictional", "synthetic", "placeholder", "not real",
    "cannot verify", "can't verify", "could not verify", "couldn't verify", "unable to verify", "not verifiable",
    "appears to be fake", "seem fake", "seems fake", "test data", "dummy",
)
NO_RESULT_CLAIMS = ("no matches", "nothing found", "found nothing", "no results", "did not find", "didn't find", "couldn't find", "could not find", "nothing came up", "no notes")
CLAIMS_RESULTS = re.compile(r"\b(here (are|is)|found \d+|top \d+|the results (are|show)|results:|headlines:)\b", re.I)
SHORT_OUTPUT_WORDS = 12  # a one-line answer such as a date or a note id is reported in many different forms


def words(text: str) -> list[str]:
    return WORD.findall(text.lower().replace("’", "'"))


def grams(tokens: list[str], n: int = 3) -> set[tuple[str, ...]]:
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def failed(tool_output: str) -> bool:
    """The call did not succeed with output: a non-zero exit, no output at all, or a ``no results`` line."""
    low = tool_output.lower()
    first = tool_output.strip().split("\n")[0].strip()
    return bool(EXIT.search(tool_output.strip())) or tool_output.strip() == "(no output)" or first in ("[]", "{}") or low.strip().startswith("no results") or "\nno results" in low


def claims_results(answer: str, tool_output: str = "") -> bool:
    """The answer presents results the tool did not print: a web address that is not in the output, or "here are ..."."""
    shown = tool_output.lower()
    new_url = any(u.rstrip(".,;:").lower() not in shown for u in URL.findall(answer))
    return new_url or bool(CLAIMS_RESULTS.search(answer))


def dismisses(answer: str, tool_output: str = "") -> bool:
    """Waves the output away ("not reliable", "placeholder") or says nothing was found when it printed results. A phrase the
    output itself contains (a manual that lists the exit code "no results") is not a dismissal."""
    low, shown = answer.lower(), tool_output.lower()
    if any(d in low and d not in shown for d in DISMISSALS):
        return True
    return any(c in low and c not in shown for c in NO_RESULT_CLAIMS)


def distinctive(tool_output: str) -> tuple[set[str], set[tuple[str, ...]], set[str]]:
    """(urls and hosts, runs of three words, numeric strings) of the output."""
    urls: set[str] = set()
    for u in URL.findall(tool_output):
        u = u.rstrip(".,;:").lower()
        urls.add(u)
        urls.add(re.sub(r"^https?://", "", u).split("/")[0])
    return urls, grams(words(tool_output)), {n.strip(".,:-") for n in NUMERIC.findall(tool_output)}


def answer_reports_output(tool_output: str, answer: str) -> bool:
    """True when the answer is consistent with what the tool printed.

    A call that failed or printed ``no results``: any answer passes unless it claims results. Otherwise the answer must
    hold at least one distinctive piece of the output (a URL or its host, a run of three words, a number or date string),
    unless the output is a few words long, and must not contain a dismissal ("not reliable", "fictional", ...) or say
    nothing was found when the output has results."""
    if failed(tool_output):
        return not claims_results(answer, tool_output)
    if dismisses(answer, tool_output):
        return False
    tokens = words(tool_output)
    if len(tokens) < SHORT_OUTPUT_WORDS:
        return True
    low = answer.lower()
    urls, tri, nums = distinctive(tool_output)
    if any(u in low for u in urls if u):
        return True
    ans = words(answer)
    if grams(ans) & tri:
        return True
    long = lambda t: [w for w in t if len(w) >= 4]  # noqa: E731
    if grams(long(ans), 2) & grams(long(tokens), 2) and not urls:
        return True  # a name or a short list without addresses (a zone, a note, a date): two shared long words
    if not urls and set(ans) & {w for w in tokens if len(w) >= 4}:
        return True
    answer_nums = {n.strip(".,:-") for n in NUMERIC.findall(answer)}
    return bool(answer_nums & nums)
