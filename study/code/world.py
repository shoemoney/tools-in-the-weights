"""Run one of the five real tools inside a frozen world.

``run(command_line, world)`` never starts a shell: the line is split with shlex, the first word must be
one of the five tools, and the real binary runs for at most 20 seconds with stdin closed and an
environment built from scratch (frozen clocks, this episode's note folder, the fake web's address).
"""

from __future__ import annotations

import shlex
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import fakeweb
import tools

ITKIT_NOW = "2026-11-26T12:00:00-06:00"
WEB_NOW = "2026-11-26T18:00:00Z"
TIMEOUT = 20
REFUSED = 126
TIMED_OUT = 124
MAX_COMMAND_CHARS = 4000


@dataclass(frozen=True)
class Result:
    stdout: str
    stderr: str
    code: int
    refused: bool = False


@dataclass(frozen=True)
class World:
    """One episode: a private note folder and the address of this process's fake web."""

    home: Path
    replay: str


class SetupError(RuntimeError):
    pass


def refusal(command_line: str) -> str | None:
    """Why a line is not run, or None. Operators outside quotes mean the author expected a shell."""
    if not command_line.strip():
        return "empty command"
    if len(command_line) > MAX_COMMAND_CHARS:
        return "command too long"
    quote, escaped = "", False
    for ch in command_line:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch in "|&;<>()`\n\r":
            return f"shell operator {ch!r} is not available: one tool per command, no pipes or redirects"
    if quote:
        return "unterminated quote"
    return None


def parse(command_line: str) -> list[str]:
    """argv for a runnable line; ValueError with the reason otherwise."""
    why = refusal(command_line)
    if why:
        raise ValueError(why)
    try:
        argv = shlex.split(command_line)
    except ValueError as exc:
        raise ValueError(f"unparseable command: {exc}") from None
    if not argv or argv[0] not in tools.TOOLS:
        raise ValueError(f"{argv[0] if argv else 'nothing'!r} is not one of the tools: {', '.join(tools.TOOLS)}")
    return argv


def environment(world: World) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(world.home),
        "TZ": "UTC",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "ITKIT_NOW": ITKIT_NOW,
        "ITKIT_HOME": str(world.home),
        "LLM_WEB_TOOLS_NOW": WEB_NOW,
        "LLM_WEB_TOOLS_REPLAY": world.replay,
    }


HOME_SHOWN = "/home/user/.local/share/itkit"


def shown(raw: bytes, world: World) -> str:
    """Decode tool output; this episode's private folder is always displayed as the same path."""
    return raw.decode("utf-8", "replace").replace(str(world.home), HOME_SHOWN)


def run(command_line: str, world: World) -> Result:
    """Run one tool command in ``world``. Anything that is not exactly one tool call is refused unrun."""
    try:
        argv = parse(command_line)
    except ValueError as exc:
        return Result("", f"refused: {exc}", REFUSED, refused=True)
    try:
        done = subprocess.run(
            [str(tools.binary(argv[0])), *argv[1:]],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=TIMEOUT,
            env=environment(world),
            cwd=world.home,
        )
    except subprocess.TimeoutExpired:
        return Result("", f"timed out after {TIMEOUT} s", TIMED_OUT)
    except (OSError, FileNotFoundError) as exc:
        return Result("", f"could not start {argv[0]}: {exc}", 127)
    return Result(shown(done.stdout, world), shown(done.stderr, world), done.returncode)


def tool_text(result: Result) -> str:
    """What the model is shown for a call: stdout, then stderr, then the exit code when it is not 0."""
    parts = [p.rstrip("\n") for p in (result.stdout, result.stderr) if p.strip()]
    if result.code != 0:
        parts.append(f"[exit {result.code}]")
    return "\n".join(parts) if parts else "(no output)"


@contextmanager
def episode(setup: Sequence[str] = ()) -> Iterator[World]:
    """A fresh episode: an empty note folder, pre-loaded with the ``setup`` commands (memit add ...)."""
    with tempfile.TemporaryDirectory(prefix="tools-episode-") as tmp:
        world = World(Path(tmp), fakeweb.start())
        for command in setup:
            result = run(command, world)
            if result.code != 0:
                raise SetupError(f"setup command failed: {command!r}: {result.stderr.strip()}")
        yield world


def state(world: World) -> str:
    """The notes in this episode as JSON (what a state-changing command must also agree on)."""
    out = run("memit list --json --limit 1000", world)
    return out.stdout if out.code in (0, 3) else f"{out.code}:{out.stderr}"
