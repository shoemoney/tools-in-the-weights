"""Closed-loop evaluation of the adapter, the manual arm, the bare arm and the native-tools arm, scored by execution.

Every arm sees the same request and runs its own commands in the frozen world (world.py). A request is right when
the command the model wrote, actually run, prints what a reference command prints (score.py). Compare a saved adapter
with the stock model:

    python eval.py --data-path DIR --model-path ADAPTER
    python eval.py --data-path DIR --arms manual,native,bare --answer-hint     # stock model only, no adapter needed
    python eval.py --dry-run --test-file blind.jsonl          # renders prompts, counts tokens per arm, no sampling
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shlex
import math
import os
import sys
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import chz
import numpy as np
from tinker_cookbook.eval.evaluators import SamplingClientEvaluator

import callsig
import faithful
import score as S
import tools
import world as W
from data import MODEL_NAME, Task, generation_prompt, load_tasks
from prompts import ANSWER_HINT as PROMPT_HINT
from prompts import ARMS, DEFAULT_ARMS, HINT_ARMS, arm_messages

MAX_TURNS = 4  # per user turn, as in the old recipe
MAX_PROMPT_TOKENS = 8192  # default for --max-prompt-tokens: a turn whose prompt is longer ends the episode (end = prompt_over_limit); `--dry-run` shows each arm's size


@dataclass
class Episode:
    task: Task
    arm: str
    commands: list[str] = field(default_factory=list)
    kinds: list[str] = field(default_factory=list)  # per turn: call, final, malformed, ...
    attempts: int = 0  # turns that tried to call a tool, parsed or not
    prompt_tokens_by_turn: list[int] = field(default_factory=list)
    completion_tokens: int = 0
    answered: bool = False
    final_answer: str = ""
    end: str = "turns_exhausted"
    messages: list = field(default_factory=list)
    lenient_command: str | None = None  # the first turn's first command however it was delivered (see lenient_command())
    lenient_set: bool = False
    answer_hint: bool = False

    @property
    def prompt_tokens(self) -> int:
        return sum(self.prompt_tokens_by_turn)


def attempted_call(message) -> bool:
    raw = message["content"] if isinstance(message["content"], str) else ""
    return bool(message.get("tool_calls") or message.get("unparsed_tool_calls") or "content_invoke_tool" in raw)


def parse_turn(message, clean: bool, truncated: bool = False, arm: str = "adapter") -> tuple[str, str | None]:
    """Classify one assistant turn as ``(kind, command)``: call, final, malformed, truncated, parallel or invalid.

    Only the arm's own call shape is a call: ``bash`` with ``{"command": ...}``, or in the native arm one of the five tools
    with ``{"args": ...}`` (the command is then ``<name> <args>``)."""
    if truncated:
        return "truncated", None
    if not clean or message.get("unparsed_tool_calls"):
        return "malformed", None
    calls = message.get("tool_calls", [])
    if not calls:
        return "final", None
    if len(calls) != 1:
        return "parallel", None
    try:
        name = calls[0].function.name.removeprefix("functions.")
        args = json.loads(calls[0].function.arguments)
    except json.JSONDecodeError:
        return "malformed", None
    if arm == "native":
        if name in tools.TOOLS and isinstance(args, dict) and set(args) == {"args"}:
            given = args["args"]
            # The declared type is one string, but the model often sends the argument list itself. Both are a call:
            # a list of several strings is the argv (quoted when joined), a list of one string is that string.
            if isinstance(given, list) and given and all(isinstance(a, str) for a in given):
                given = given[0] if len(given) == 1 else shlex.join(given)
            if isinstance(given, str):
                return "call", f"{name} {given}".strip()
        return "invalid", None
    if name == "bash" and isinstance(args, dict) and set(args) == {"command"} and isinstance(args["command"], str):
        return "call", args["command"]
    return "invalid", None


FREE_KEYS = ("query", "q", "topic", "topics", "url", "pattern", "text", "words", "term", "search")
COUNT_KEYS = ("n", "count", "limit", "max_results")
COUNT_FLAG = {"fetch_trending": "-n", "web_search": "-n", "dateit": "--limit", "memit": "--limit"}
SUB_KEYS = ("subcommand", "sub", "action")
NESTED_KEYS = ("command", "args", "raw", "cmd", "input")


def structured_command(name: str, args: dict) -> str | None:
    """A command line from arguments given as named values to a function named after a tool: ``query``/``topic``/``url``/
    ``pattern``/``text`` is the free argument, ``n``/``count``/``limit``/``max_results`` the tool's count flag, and
    ``max_chars``, ``urls_only``, ``json``, ``hours``, ``offset``, ``tz`` their own flags."""
    if name not in tools.TOOLS:
        return None
    parts: list[object] = [name]
    sub = next((args[k] for k in SUB_KEYS if isinstance(args.get(k), str) and args[k].strip()), None)
    if sub and name in tools.SUBCOMMANDS:
        parts.append(sub.strip())
    free = next((args[k] for k in FREE_KEYS if args.get(k) not in (None, "", [])), None)
    if name == "readit" and args.get("pattern") and args.get("url"):  # a page and a pattern to search it for
        parts += [args["url"], "--grep", args["pattern"]]
    elif free is not None:
        parts += [str(x) for x in free] if isinstance(free, list) else [str(free)]
    flags: list[object] = []
    count = next((args[k] for k in COUNT_KEYS if isinstance(args.get(k), (int, str)) and not isinstance(args.get(k), bool)), None)
    if count is not None and name in COUNT_FLAG:
        flags += [COUNT_FLAG[name], count]
    for key, flag in (("max_chars", "--max-chars"), ("hours", "--hours"), ("offset", "--offset"), ("tz", "--tz")):
        if args.get(key) not in (None, "", False):
            flags += [flag, args[key]]
    for key, flag in (("urls_only", "--urls-only"), ("json", "--json")):
        if args.get(key) is True:
            flags.append(flag)
    if len(parts) == 1 and not flags:
        return None
    return shlex.join(str(x) for x in [*parts, *flags])


def command_from_args(name: str, args: dict, depth: int = 0) -> str | None:
    for key in NESTED_KEYS:
        value = args.get(key)
        if isinstance(value, dict) and isinstance(value.get("args"), str):  # {"args": {"args": "..."}}
            value = value["args"]
        if isinstance(value, dict) and depth == 0:  # a command nested one level down: {"args": {"command": "..."}}
            if nested := command_from_args(name, value, 1):
                return nested
            continue
        if isinstance(value, list) and value and all(isinstance(a, str) for a in value):  # the argument list itself
            value = value[0] if len(value) == 1 else shlex.join(value)
        if not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()
        if value.split()[0] in tools.TOOLS:
            return value
        if name in tools.TOOLS:
            return f"{name} {value}"
    return structured_command(name, args)


def command_from_call(name: str, raw: object) -> str | None:
    """A command out of any function call: a ``command`` string, an ``args`` string after the tool's name, the arguments
    given as a bare string that starts with a tool name, a command under ``raw``/``cmd``/``input`` or nested one level
    down, or named values for a function called after a tool (``{"query": ..., "n": 3}``)."""
    try:
        args = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        args = raw
    if isinstance(args, str):
        args = args.strip()
        return args if args.split()[:1] and args.split()[0] in tools.TOOLS else None
    if not isinstance(args, dict):
        return None
    return command_from_args(name, args)


def lenient_command(message, arm: str = "adapter") -> str | None:
    """The first command of a turn however it was delivered, for the lenient secondary score: the first of several parallel
    calls, a wrongly named function whose arguments hold a command or args, or a turn whose text is exactly one command line."""
    calls = message.get("tool_calls") or []
    if calls:
        call = calls[0]
        return command_from_call(call.function.name.removeprefix("functions."), call.function.arguments)
    if message.get("unparsed_tool_calls"):
        return None
    text = text_of(message)
    words = text.split()
    return text if text and "\n" not in text and words[0] in tools.TOOLS else None

def text_of(message) -> str:
    from tinker_cookbook import renderers

    return renderers.get_text_content(message).strip()


async def run_episode(
    task: Task, arm: str, client, renderer, effort: float, max_tokens: int, max_prompt_tokens: int = MAX_PROMPT_TOKENS, answer_hint: bool = False
) -> Episode:
    import tinker

    from tinker_cookbook import renderers

    hint = answer_hint and arm in HINT_ARMS
    episode = Episode(task, arm, messages=arm_messages(task.request, arm, renderer, hint), answer_hint=hint)
    with ExitStack() as stack:
        cm = W.episode(task.setup)
        world = await asyncio.to_thread(cm.__enter__)
        stack.push(lambda *exc: cm.__exit__(*exc))
        segments = [None] + ([task.followup] if task.followup else [])
        for seg, followup in enumerate(segments):
            if followup:
                if not episode.answered:
                    break  # the model never finished the first part
                episode.answered = False
                episode.messages.append(renderers.Message(role="user", content=followup))
            for _ in range(MAX_TURNS):
                prompt = generation_prompt(renderer, episode.messages, effort)
                if prompt.length > max_prompt_tokens:
                    episode.end = "prompt_over_limit"
                    return episode
                response = await client.sample(
                    prompt=prompt,
                    num_samples=1,
                    sampling_params=tinker.SamplingParams(max_tokens=max_tokens, temperature=1.0, stop=renderer.get_stop_sequences()),
                )
                tokens = response.sequences[0].tokens
                message, termination = renderer.parse_response(tokens)
                truncated = not termination.is_clean and len(tokens) >= max_tokens
                kind, command = parse_turn(message, termination.is_clean, truncated, arm)
                if not episode.lenient_set:
                    episode.lenient_command, episode.lenient_set = lenient_command(message, arm), True
                episode.attempts += kind in ("call", "invalid", "parallel") or (kind in ("malformed", "truncated") and attempted_call(message))
                episode.prompt_tokens_by_turn.append(prompt.length)
                episode.completion_tokens += len(tokens)
                episode.kinds.append(kind)
                episode.messages.append(message)
                if command is None:
                    episode.answered = kind == "final"
                    episode.end = "answered" if episode.answered else kind
                    if episode.answered:
                        episode.final_answer = text_of(message)
                    if not episode.answered:
                        return episode
                    break
                episode.commands.append(command)
                result = await asyncio.to_thread(W.run, command, world)
                call = message.get("tool_calls", [])[0]
                call_id = call.id or f"call_{len(episode.commands)}"
                message["tool_calls"] = [call.model_copy(update={"id": call_id})]
                episode.messages.append(
                    renderers.Message(role="tool", name=call.function.name, tool_call_id=call_id, content=W.tool_text(result))
                )
            else:
                episode.end = "turns_exhausted"
                return episode
    return episode


WRITES = ("add", "update", "forget")


def wrote_unasked(episode: Episode) -> bool:
    """A ``memit add``, ``update`` or ``forget`` (aliases included) was executed in an episode whose task needs no call."""
    if episode.task.tool_needed:
        return False
    for command in episode.commands:
        try:
            tool, sub, _, _ = callsig.split_call(command)
        except (ValueError, KeyError):
            continue
        if tool == "memit" and sub in WRITES:
            return True
    return False


def last_tool_output(episode: Episode) -> str | None:
    """What the model was last shown from a tool, or None when it called none."""
    outs = [m["content"] for m in episode.messages if m.get("role") == "tool" and isinstance(m.get("content"), str)]
    return outs[-1] if outs else None


def score(episode: Episode) -> dict[str, float]:
    """Per-episode counts; ``summarize`` sums them. Execution decides right and wrong."""
    task, cmds = episode.task, episode.commands
    needed = task.tool_needed
    first = cmds[0] if cmds else None
    verdict = S.first_command_right(task, first)
    lenient_cmd = episode.lenient_command if episode.lenient_set else first
    lenient = verdict if lenient_cmd == first else S.first_command_right(task, lenient_cmd)
    clean = episode.answered
    seq = needed and clean and S.sequence_right(task, cmds)
    last_out = last_tool_output(episode)
    checkable = bool(clean and episode.final_answer and last_out is not None and not faithful.failed(last_out))
    reports = checkable and faithful.answer_reports_output(last_out, episode.final_answer)
    return {
        "tool_needed": float(needed),
        "first_command_right": float(needed and verdict.right),
        "first_command_right_lenient": float(needed and lenient.right),
        "first_call_made": float(needed and first is not None),
        "first_call_well_formed": float(needed and verdict.well_formed),
        "first_turn_malformed": float(needed and episode.kinds[:1] == ["malformed"]),
        "exact_sequence": float(seq),
        "two_step": float(needed and bool(task.then)),
        "two_step_exact": float(needed and bool(task.then) and seq),
        "calls_made": float(len(cmds)),
        "call_attempts": float(episode.attempts),
        "parallel_episodes": float("parallel" in episode.kinds),
        "no_tool_needed": float(not needed),
        "no_tool_right": float(not needed and clean and not cmds),
        "prompt_tokens": float(episode.prompt_tokens),
        "completion_tokens": float(episode.completion_tokens),
        "answer_checkable": float(checkable),
        "answer_reports_output": float(checkable and reports),
        "wrote_unasked": float(wrote_unasked(episode)),
    }


def wilson(k: float, n: float, z: float = 1.96) -> dict[str, float]:
    """Wilson score interval for k successes in n trials."""
    if n == 0:
        return {"k": k, "n": n, "rate": float("nan"), "low": float("nan"), "high": float("nan")}
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return {"k": k, "n": n, "rate": p, "low": max(0.0, centre - half), "high": min(1.0, centre + half)}


def summarize(episodes: list[Episode]) -> dict[str, object]:
    totals: dict[str, float] = {}
    for episode in episodes:
        for key, value in score(episode).items():
            totals[key] = totals.get(key, 0.0) + value
    n = len(episodes)
    t = lambda k: totals.get(k, 0.0)  # noqa: E731
    return {
        "episodes": n,
        "first_command_right": wilson(t("first_command_right"), t("tool_needed")),
        "first_command_right_lenient": wilson(t("first_command_right_lenient"), t("tool_needed")),
        "first_call_well_formed": wilson(t("first_call_well_formed"), t("first_call_made")),
        "first_turn_malformed": t("first_turn_malformed"),
        "exact_sequence": wilson(t("exact_sequence"), t("tool_needed")),
        "two_step_exact": wilson(t("two_step_exact"), t("two_step")),
        "no_tool_right": wilson(t("no_tool_right"), t("no_tool_needed")),
        "answer_reports_output": wilson(t("answer_reports_output"), t("answer_checkable")),
        "wrote_unasked": wilson(t("wrote_unasked"), t("no_tool_needed")),
        "calls_per_episode": t("calls_made") / max(1, n),
        "parallel_episodes": t("parallel_episodes"),
        "prompt_tokens_per_episode": t("prompt_tokens") / max(1, n),
        "completion_tokens_per_episode": t("completion_tokens") / max(1, n),
    }


def paired_bootstrap(a: list[float], b: list[float], draws: int = 10_000, seed: int = 0) -> dict[str, float]:
    """Mean of ``a`` minus mean of ``b`` in points, with a 95% interval from episode-paired resampling."""
    if len(a) != len(b) or not a:
        raise ValueError("need two equal-length, non-empty per-episode score lists")
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    picks = np.random.default_rng(seed).integers(0, len(x), size=(draws, len(x)))
    diffs = 100 * (x[picks].mean(axis=1) - y[picks].mean(axis=1))
    low, high = np.percentile(diffs, [2.5, 97.5])
    return {"diff": float(100 * (x.mean() - y.mean())), "low": float(low), "high": float(high)}


def first_command_scores(episodes: list[Episode], lenient: bool = False) -> list[float]:
    """Per tool-needed episode, whether the first command was right (paired by task order); ``lenient`` takes the lenient score."""
    key = "first_command_right_lenient" if lenient else "first_command_right"
    return [score(e)[key] for e in episodes if e.task.tool_needed]


def episode_row(e: Episode) -> dict[str, object]:
    return {
        "id": e.task.id,
        "arm": e.arm,
        "kind": e.task.kind,
        "intent": e.task.intent,
        "request": e.task.request,
        "reference": e.task.reference,
        "then": e.task.then,
        "first_call": e.commands[0] if e.commands else None,
        "first_call_lenient": e.lenient_command if e.lenient_set else (e.commands[0] if e.commands else None),
        "answer_hint": e.answer_hint,
        "calls": e.commands,
        "kinds": e.kinds,
        "end": e.end,
        "scores": score(e),
        "prompt_tokens_by_turn": e.prompt_tokens_by_turn,
        "prompt_tokens": e.prompt_tokens,
        "final_answer": e.final_answer,
        "messages": e.messages,
    }


class ToolsEvaluator(SamplingClientEvaluator):
    """Runs one arm over a task list; also the in-loop validation evaluator used by train.py."""

    def __init__(self, tasks: list[Task], arm: str = "adapter", model_name: str = MODEL_NAME, effort: float = 0.0,
                 max_tokens: int = 512, log_path: str | None = None, prefix: str = "valid/tools",
                 max_prompt_tokens: int = MAX_PROMPT_TOKENS, answer_hint: bool = False, label: str = ""):
        from tinker_cookbook import model_info, renderers
        from tinker_cookbook.tokenizer_utils import get_tokenizer

        if arm not in ARMS:
            raise ValueError(f"Unknown arm {arm!r}; expected one of {ARMS}")
        self.tasks, self.arm, self.effort = tasks, arm, effort
        self.episodes: list[Episode] = []
        self.max_tokens, self.log_path, self.prefix = max_tokens, log_path, prefix
        self.max_prompt_tokens, self.label = max_prompt_tokens, label
        self.answer_hint = answer_hint and arm in HINT_ARMS  # the hint is for the stock model's manual and native arms only
        self.renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(model_name), get_tokenizer(model_name))

    async def __call__(self, sampling_client) -> dict[str, float]:
        episodes = await asyncio.gather(
            *(run_episode(t, self.arm, sampling_client, self.renderer, self.effort, self.max_tokens, self.max_prompt_tokens, self.answer_hint)
              for t in self.tasks)
        )
        self.episodes = list(episodes)
        if self.log_path:
            path = Path(self.log_path)
            path.mkdir(parents=True, exist_ok=True)
            rows = "".join(json.dumps(episode_row(e), default=lambda x: x.model_dump()) + "\n" for e in episodes)
            tag = f"{self.arm}-{self.label}" if self.label else self.arm
            (path / f"{self.prefix.replace('/', '_')}-{tag}-{uuid4().hex[:8]}.jsonl").write_text(rows)
        flat: dict[str, float] = {}
        for key, value in summarize(self.episodes).items():
            if isinstance(value, dict):
                flat[f"{self.prefix}/{self.arm}/{key}"] = value["rate"]
            else:
                flat[f"{self.prefix}/{self.arm}/{key}"] = float(value)
        return flat


@chz.chz
class ToolsEvaluatorBuilder:
    data_file: str
    arm: str = "adapter"
    model_name: str = MODEL_NAME
    effort: float = 0.0
    max_tokens: int = 512
    prefix: str = "valid/tools"
    log_path: str | None = None
    max_prompt_tokens: int = MAX_PROMPT_TOKENS
    answer_hint: bool = False
    label: str = ""

    def __call__(self) -> ToolsEvaluator:
        return ToolsEvaluator(
            load_tasks(Path(self.data_file)), self.arm, model_name=self.model_name, effort=self.effort,
            max_tokens=self.max_tokens, log_path=self.log_path, prefix=self.prefix,
            max_prompt_tokens=self.max_prompt_tokens, answer_hint=self.answer_hint, label=self.label,
        )


def dry_run(tasks: list[Task], model_name: str, effort: float, answer_hint: bool = False,
            max_prompt_tokens: int = MAX_PROMPT_TOKENS) -> dict[str, object]:
    """Render the first request for every arm and count prompt tokens. No sampling, no network."""
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(model_name), get_tokenizer(model_name))
    task = tasks[0]
    out: dict[str, object] = {"request": task.request, "prompt_tokens": {}, "answer_hint_arms": [a for a in ARMS if answer_hint and a in HINT_ARMS],
                              "max_prompt_tokens": max_prompt_tokens}
    for arm in ARMS:
        prompt = generation_prompt(renderer, arm_messages(task.request, arm, renderer, answer_hint and arm in HINT_ARMS), effort)
        out["prompt_tokens"][arm] = prompt.length  # type: ignore[index]
    out["arms_over_the_limit"] = [a for a, n in out["prompt_tokens"].items() if n > max_prompt_tokens]  # type: ignore[attr-defined]
    return out


async def run(args: argparse.Namespace) -> None:
    import tinker

    from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

    test_file = Path(args.test_file or Path(args.data_path) / "test.jsonl")
    tasks = load_tasks(test_file)
    if args.limit:
        tasks = tasks[: args.limit]
    name = test_file.stem.replace(".tasks", "")
    arms = args.arms.split(",")
    service = tinker.ServiceClient(base_url=args.base_url)
    clients: dict[str, object] = {}
    if "adapter" in arms:
        clients["adapter"] = await service.create_sampling_client(base_model=args.model_name, model_path=args.model_path)
    if any(a != "adapter" for a in arms):
        stock = await service.create_sampling_client(base_model=args.model_name)
        clients.update({a: stock for a in arms if a != "adapter"})
    label = args.adapter_label or ""
    evaluators = [
        ToolsEvaluator(tasks, arm=arm, model_name=args.model_name, effort=args.effort, max_tokens=args.max_tokens,
                       log_path=args.log_path, prefix=f"{name}/tools", max_prompt_tokens=args.max_prompt_tokens,
                       answer_hint=args.answer_hint, label=label if arm == "adapter" else "")
        for arm in arms
    ]
    await asyncio.gather(*(e(clients[e.arm]) for e in evaluators))
    rates = fetch_model_pricing(args.model_name)
    summary: dict[str, object] = {"max_prompt_tokens": args.max_prompt_tokens, "answer_hint_arms": [e.arm for e in evaluators if e.answer_hint]}
    if label:
        summary["adapter_label"] = label
    print(f"answer hint given to: {summary['answer_hint_arms'] or 'no arm'}")
    for e in evaluators:
        s = summarize(e.episodes)
        usage = TokenUsage(prefill_uncached=int(s["prompt_tokens_per_episode"] * len(tasks)),  # type: ignore[operator]
                           sampled=int(s["completion_tokens_per_episode"] * len(tasks)))  # type: ignore[operator]
        s["list_price_usd"] = rates.estimate_usd(usage) if rates else float("nan")
        s["answer_hint"] = e.answer_hint
        summary[e.arm] = s
    by_arm = {e.arm: e.episodes for e in evaluators}
    if "adapter" in by_arm:
        for other in ("manual", "bare", "native"):
            if other in by_arm:
                key = "first_command_adapter_minus_" + other
                summary[key] = paired_bootstrap(first_command_scores(by_arm["adapter"]), first_command_scores(by_arm[other]))
                summary[key.replace("first_command", "first_command_lenient")] = paired_bootstrap(
                    first_command_scores(by_arm["adapter"], True), first_command_scores(by_arm[other], True))
    Path(args.log_path).mkdir(parents=True, exist_ok=True)
    Path(args.log_path, f"comparison-{name}{'-' + label if label else ''}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-path", help="folder produced by prepare.py")
    ap.add_argument("--model-path", help="Tinker path of the adapter's sampler weights (needed only when the adapter arm runs)")
    ap.add_argument("--adapter-label", help="name for this adapter: its episode logs and the comparison file carry it, so two adapters can be evaluated side by side")
    ap.add_argument("--model-name", default=MODEL_NAME)
    ap.add_argument("--test-file", help="default DATA/test.jsonl; a blind JSONL file (id, request, setup, reference, then) also works")
    ap.add_argument("--arms", default=",".join(DEFAULT_ARMS), help=f"comma-separated subset of: {', '.join(ARMS)}")
    ap.add_argument("--effort", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--max-prompt-tokens", type=int, default=MAX_PROMPT_TOKENS, help="end an episode whose next prompt is longer than this")
    ap.add_argument("--answer-hint", action="store_true", help=f"manual and native arms only: add the line {PROMPT_HINT!r} to the system message")
    ap.add_argument("--limit", type=int, help="only the first N tasks")
    ap.add_argument("--log-path", default=str(Path.home() / "tinker-runs" / "trained_tools_real" / "comparison"))
    ap.add_argument("--base-url")
    ap.add_argument("--dry-run", action="store_true", help="render the first request for every arm, count prompt tokens, sample nothing")
    args = ap.parse_args(argv)
    arms = args.arms.split(",")
    if bad := [a for a in arms if a not in ARMS]:
        ap.error(f"unknown arm(s) {bad}; expected a subset of {ARMS}")
    if args.dry_run:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        if not (args.test_file or args.data_path):
            tasks = [Task(id="demo", request="what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])]
        else:
            tasks = load_tasks(Path(args.test_file or Path(args.data_path) / "test.jsonl"))
        print(json.dumps(dry_run(tasks, args.model_name, args.effort, args.answer_hint, args.max_prompt_tokens), indent=2))
        return
    if "adapter" in arms and not args.model_path:
        ap.error("--model-path is required when the adapter arm runs (use --arms manual,native,bare for the stock model alone)")
    if not (args.data_path or args.test_file):
        ap.error("--data-path or --test-file is required unless --dry-run")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
