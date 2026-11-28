"""The five tools, in one place: names, the folder each binary lives in, and how to read a manual from it.

When the other developer's work lands (`web_read` renamed to `readit`, new flags), only this table changes.
"""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repository root
LLM_BIN = ROOT / "tools" / "llm_web_tools" / "bin"
ITKIT_BIN = ROOT / "tools" / "itkit" / "bin"

TOOLS = ["fetch_trending", "web_search", "readit", "dateit", "memit"]
BIN_DIR = {
    "fetch_trending": LLM_BIN,
    "web_search": LLM_BIN,
    "readit": LLM_BIN,
    "dateit": ITKIT_BIN,
    "memit": ITKIT_BIN,
}
# Used only while the renamed binary does not exist yet: the old name of the page reader.
FALLBACK_BINARY = {"readit": "web_read"}
# Setting TOOLSKIT_BIN_DIR to a folder makes any tool found there win over BIN_DIR.
OVERRIDE_ENV = "TOOLSKIT_BIN_DIR"


def binary(tool: str) -> Path:
    """The executable that runs ``tool``; raises FileNotFoundError when there is none."""
    if tool not in TOOLS:
        raise KeyError(tool)
    override = os.environ.get(OVERRIDE_ENV)
    if override and (Path(override) / tool).exists():
        return Path(override) / tool
    folder = BIN_DIR[tool]
    for name in (tool, FALLBACK_BINARY.get(tool)):
        if name and (folder / name).exists():
            return folder / name
    raise FileNotFoundError(f"no binary for {tool} in {folder}")


def uses_fallback(tool: str) -> bool:
    return binary(tool).name != tool


@lru_cache(maxsize=None)
def manual(tool: str) -> str:
    """The tool's own ``--help`` text, read from the binary (never written down here)."""
    out = subprocess.run(
        [str(binary(tool)), "--help"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        env={"PATH": "/usr/bin:/bin", "TZ": "UTC", "ITKIT_NOW": "2026-11-26T12:00:00-06:00"},
    ).stdout.strip()
    if uses_fallback(tool):
        out = out.replace(binary(tool).name, tool)
    return out


SUBCOMMAND_TOOLS = ("dateit", "memit")
MANUAL_ENV = "TOOLSKIT_MANUAL"  # "top" (default): each tool's --help; "full": plus every subcommand's --help


@lru_cache(maxsize=None)
def subcommand_manuals(tool: str) -> str:
    """``TOOL SUB --help`` for every subcommand named in the tool's own help, in the order it lists them."""
    names = []
    for line in manual(tool).splitlines():
        words = line.split()
        if line.startswith("  ") and not line.startswith("   ") and words and words[0].isalpha() and words[0].islower():
            names.append(words[0])
    parts = []
    for name in dict.fromkeys(names):
        out = subprocess.run(
            [str(binary(tool)), name, "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=20,
            env={"PATH": "/usr/bin:/bin", "TZ": "UTC", "ITKIT_NOW": "2026-11-26T12:00:00-06:00"},
        )
        if out.returncode == 0 and out.stdout.strip():
            parts.append(out.stdout.strip())
    return "\n\n".join(parts)


def manual_text(tool: str, full: bool | None = None) -> str:
    """One tool's manual as the manual arm shows it (its ``--help``; with ``full``, plus every subcommand's)."""
    if full is None:
        full = os.environ.get(MANUAL_ENV, "top") == "full"
    text = manual(tool)
    if full and tool in SUBCOMMAND_TOOLS:
        text = f"{text}\n\n{subcommand_manuals(tool)}"
    return text


def manuals(full: bool | None = None) -> str:
    """All five manuals, each under its own heading, as the manual arm shows them."""
    return "\n\n".join(f"## {tool}\n{manual_text(tool, full)}" for tool in TOOLS)


# ---- how each tool's command line is read ----------------------------------------------------------------------
# Flag name without its dashes (`-n` and `--n` are the same) -> whether it takes a value. Kept beside the tool list
# because scoring a no-result call must know which words are flag values and which are the thing asked for; a test
# checks every flag in the five manuals (and each dateit/memit subcommand's manual) against this table.
FLAGS: dict[str, dict[str, bool]] = {
    "fetch_trending": {"n": True, "hours": True, "max-chars": True, "urls-only": False, "markdown": False, "json": False, "h": False, "help": False},
    "web_search": {"n": True, "max-chars": True, "searxng": True, "urls-only": False, "json": False, "h": False, "help": False},
    "readit": {"max-chars": True, "offset": True, "grep": True, "C": True, "case": False, "links": False, "json": False, "h": False, "help": False},
    "dateit": {"tz": True, "from": True, "to": True, "unit": True, "offset": True, "limit": True, "n": True, "count": True, "max-chars": True, "json": False, "h": False, "help": False},
    "memit": {"tag": True, "tags": True, "t": True, "about": True, "subject": True, "since": True, "limit": True, "n": True, "offset": True, "max-chars": True, "json": False, "h": False, "help": False},
}
# Other spellings of the same flag or subcommand.
FLAG_ALIASES = {"tags": "tag", "t": "tag", "subject": "about"}
SUBCOMMANDS: dict[str, list[str]] = {
    "dateit": ["now", "convert", "add", "diff", "info", "nth", "next", "prev", "unix", "zones"],
    "memit": ["add", "find", "list", "show", "update", "forget", "tags", "stats"],
}
SUBCOMMAND_ALIASES = {
    "memit": {"remember": "add", "save": "add", "recall": "find", "search": "find", "ls": "list", "get": "show", "edit": "update", "delete": "forget", "rm": "forget"},
}
