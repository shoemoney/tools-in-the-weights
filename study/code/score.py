"""Score by execution: a request is right when the command the model wrote, actually run, prints what a reference
command prints in the same frozen world."""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass

import tools
import world as W
from data import Task
from callsig import signature
from sameness import canon_key, note_bag


def normalize(text: str) -> str:
    """Strip trailing whitespace per line and casefold (a topic echoed as `AI` equals `ai`); nothing else."""
    return "\n".join(line.rstrip().casefold() for line in text.splitlines())


def _loose_json(value):
    if isinstance(value, dict):
        out = {k: _loose_json(v) for k, v in value.items()}
        if isinstance(value.get("text"), str):
            out["text"] = list(note_bag(value["text"]))
        for key in ("tags", "about"):
            if key in out:
                out[key] = json.loads(json.dumps(out[key]).casefold())
        return out
    if isinstance(value, list):
        return [_loose_json(v) for v in value]
    return value


def loose_state(state: str) -> str:
    """Notes as ids, casefolded tags and subject, and the text as a bag of content words (sameness.note_bag)."""
    try:
        data = json.loads(state)
    except ValueError:
        return normalize(state)
    for note in data.get("notes", []):
        note.pop("created_at", None)
        note.pop("updated_at", None)
    return json.dumps(_loose_json(data), sort_keys=True)


def loose_notes_stdout(stdout: str) -> str:
    """Compare the notes a memit command prints by id, date, tags and subject exactly (casefolded) and by the bag of
    content words of the text: the indented text line of find, list and show, or the `text` field of --json."""
    try:
        return json.dumps(_loose_json(json.loads(stdout)), sort_keys=True)
    except ValueError:
        pass
    out = []
    for line in stdout.splitlines():
        if line.startswith("  ") and not line.startswith("  ... "):
            out.append("  " + " ".join(note_bag(line)))
        else:
            out.append(line.rstrip().casefold())
    return "\n".join(out)


ERROR_FETCHING = re.compile(r"error fetching '([^']*)'")


def fetch_text(text: str) -> str:
    """fetch_trending echoes the topic as typed (a `topic` field in --json, an `Error fetching '<topic>'` line): compare
    it in the query normal form, so `truck` and `trucks` given as the same topic are equal. Order stays strict."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and isinstance(item.get("topic"), str):
                item["topic"] = canon_key(item["topic"])
        text = json.dumps(data, sort_keys=True).casefold()
    return ERROR_FETCHING.sub(lambda m: f"error fetching '{canon_key(m.group(1))}'", text)


def first_word(command: str | None) -> str | None:
    """The tool a command line names (``None`` when it does not parse)."""
    if not command:
        return None
    try:
        return W.parse(command)[0]
    except ValueError:
        parts = command.split()
        return parts[0] if parts else None


@dataclass(frozen=True)
class Step:
    code: int
    stdout: str
    stderr: str
    state: str | None  # notes after the step, for memit commands
    sig: str | None  # what a no-result (exit 3) call asked for
    refused: bool


_cache: dict[tuple[tuple[str, ...], tuple[str, ...]], tuple[Step, ...]] = {}
_lock = threading.Lock()


def outcome(setup: tuple[str, ...], commands: tuple[str, ...]) -> tuple[Step, ...]:
    """Run ``commands`` one after another in one fresh episode (with ``setup`` pre-loaded); cached."""
    key = (setup, commands)
    with _lock:
        if key in _cache:
            return _cache[key]
    steps: list[Step] = []
    with W.episode(setup) as world:
        for command in commands:
            result = W.run(command, world)
            tool = first_word(command)
            is_memit = tool == "memit" and not result.refused
            out, err = normalize(result.stdout), normalize(result.stderr)
            if is_memit:
                out = loose_notes_stdout(result.stdout)
            elif tool == "fetch_trending":
                out, err = fetch_text(out), fetch_text(err)
            steps.append(
                Step(
                    result.code,
                    out,
                    err,
                    loose_state(W.state(world)) if is_memit else None,
                    signature(command) if result.code == 3 and not result.refused else None,
                    result.refused,
                )
            )
    with _lock:
        _cache[key] = tuple(steps)
    return _cache[key]


def well_formed(command: str | None) -> bool:
    """A call the tool accepted: parsed, and did not exit 2 (a malformed call)."""
    if command is None:
        return False
    try:
        W.parse(command)
    except ValueError:
        return False
    steps = outcome((), (command,))
    return steps[0].code != 2


def same(a: tuple[Step, ...], b: tuple[Step, ...]) -> bool:
    return len(a) == len(b) and all(not x.refused and not y.refused and x == y for x, y in zip(a, b, strict=True))


@dataclass(frozen=True)
class Verdict:
    right: bool
    well_formed: bool
    tool: str | None
    reason: str = ""


def first_command_right(task: Task, model_command: str | None) -> Verdict:
    """Is the model's first call (``None`` = it answered with no call) right for this task?"""
    tool = first_word(model_command)
    if model_command is None:
        return Verdict(not task.reference, False, None, "" if not task.reference else "answered without a call")
    if not task.reference:
        return Verdict(False, well_formed(model_command), tool, "called a tool where none was needed")
    setup = tuple(task.setup)
    try:
        W.parse(model_command)
    except ValueError as exc:
        return Verdict(False, False, tool, str(exc))
    got = outcome(setup, (model_command,))
    ok = well_formed(model_command)
    for ref in task.reference:
        if same(got, outcome(setup, (ref,))):
            return Verdict(True, ok, tool)
    return Verdict(False, ok, tool, f"exit {got[0].code}, output differs from every reference")


def sequence_right(task: Task, commands: list[str]) -> bool:
    """The model's calls, in order, match the task's reference chain exactly (no extra calls)."""
    if task.then_answer and len(commands) == 1:  # a plain statement after the first call is also right
        return first_command_right(task, commands[0]).right
    if len(commands) != task.steps:
        return False
    if not commands:
        return True
    setup = tuple(task.setup)
    if any(first_word(c) is None for c in commands):
        return False
    got = outcome(setup, tuple(commands))
    if got[0].refused or any(s.refused for s in got):
        return False
    if len(commands) == 1:
        return first_command_right(task, commands[0]).right
    return any(
        same(got, outcome(setup, (ref, nxt))) for ref in task.reference for nxt in task.then
    )


def second_command_right(task: Task, commands: list[str]) -> bool:
    """Whether the second call is right given the first (execution of both, in order)."""
    if len(commands) < 2 or not task.then:
        return False
    setup = tuple(task.setup)
    got = outcome(setup, tuple(commands[:2]))
    return any(same(got, outcome(setup, (ref, nxt))) for ref in task.reference for nxt in task.then)
