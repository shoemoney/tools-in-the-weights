"""What a no-result call asked for. An exit 3 (`no results`) prints nothing about the question, so two calls that both
find nothing are the same call only if they are the same tool, subcommand and arguments."""

from __future__ import annotations

import json
import re

import tools
import world as W
from sameness import canon_key

NEGATIVE_DURATION = re.compile(r"-\d+[a-z]*")  # dateit durations such as -3w are words, not flags


def split_call(command: str) -> tuple[str, str, list[str], dict[str, list[str]]]:
    """(tool, subcommand, non-flag words, flag values by canonical flag name). ValueError for a refused line."""
    argv = W.parse(command)
    tool, flags = argv[0], tools.FLAGS[argv[0]]
    words: list[str] = []
    values: dict[str, list[str]] = {}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a.startswith("-") and len(a) > 1 and not NEGATIVE_DURATION.fullmatch(a):
            name, eq, val = a.lstrip("-").partition("=")
            if flags.get(name):
                if not eq:
                    i += 1
                    val = argv[i] if i < len(argv) else ""
                values.setdefault(tools.FLAG_ALIASES.get(name, name), []).append(val)
        else:
            words.append(a)
        i += 1
    sub = ""
    if tool in tools.SUBCOMMANDS and words:
        sub = words.pop(0).casefold()
        sub = tools.SUBCOMMAND_ALIASES.get(tool, {}).get(sub, sub)
    return tool, sub, words, values


def signature(command: str) -> str:
    """Tool, subcommand and non-flag arguments in their normal forms: the URL exact; search query, topics and memit
    find words by sameness.canon_key; the --grep pattern, --tag and --about values casefolded."""
    tool, sub, words, values = split_call(command)
    if tool == "fetch_trending":
        args: object = [canon_key(w) for w in words]  # topic order is the order asked for
    elif tool == "web_search" or (tool, sub) == ("memit", "find") or (tool, sub) == ("dateit", "zones"):
        args = canon_key(" ".join(words))
    elif tool == "readit":
        args = words  # the URL, exactly
    else:
        args = [w.casefold() for w in words]
    keep = {k: sorted(v.casefold() for val in vs for v in val.split(",")) if k == "tag" else [x.casefold() for x in vs] for k, vs in values.items() if k in ("grep", "tag", "about")}
    return json.dumps([tool, sub, args, keep], sort_keys=True)


def flag_names(command: str) -> list[str]:
    """Every flag in a command, by name without dashes (`-n` and `--n` are both `n`), in order."""
    argv = W.parse(command)
    out = []
    for a in argv[1:]:
        if a.startswith("-") and len(a) > 1 and not NEGATIVE_DURATION.fullmatch(a):
            out.append(a.lstrip("-").partition("=")[0])
    return out
