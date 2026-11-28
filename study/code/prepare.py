"""Generate the curriculum: every reference command is really run in the frozen world and its real output is the
tool result; the final answers are sampled once from the stock model (placeholders in a dry run).

    python prepare.py --output DIR --dry-run                 # coverage table and token estimates; no execution of the
                                                              # whole set, no network
    python prepare.py --output DIR --placeholders            # offline: really executes everything, placeholder answers
    python prepare.py --output DIR --budget-usd 0.8          # needs TINKER_API_KEY; samples the answers

The mix per split, the 4,000 / 400 / 400 sizes and the seeds follow the old recipe; no request is shared between splits.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import faithful
import notools  # noqa: F401  (registers the no-call intents)
import tasks as T
import world as W
from data import MODEL_NAME, Sample, Task, generation_prompt
from overlap import Blocker
from prompts import INSTRUCTION, SYSTEM

SPLITS = {"train": (4000, 20261125), "valid": (400, 20261126), "test": (400, 20261127)}
MIX = {  # fraction of a split; "dt" absorbs the rounding
    "ft": 0.095,
    "ws": 0.075,
    "rd": 0.06,
    "dt": 0.16,
    "mm": 0.10,
    "chain": 0.12,
    "continue": 0.03,
    "recover": 0.06,
    "followup": 0.05,
    "nt": 0.25,
}
DRAW = {
    "ft": dict(group="ft", kinds=("single",)),
    "ws": dict(group="ws", kinds=("single",)),
    "rd": dict(group="rd", kinds=("single",)),
    "dt": dict(group="dt", kinds=("single",)),
    "mm": dict(group="mm", kinds=("single",)),
    "chain": dict(group="ch"),
    "continue": dict(group="rd", kinds=("continue",)),
    "recover": dict(group="rc"),
    "followup": dict(group="", followup=True),
    "nt": dict(group="nt"),
}
PLACEHOLDER = "Placeholder answer."
MAX_TOKENS = 4096 - 40  # the trainer refuses to truncate; every answer still to be written may add ANSWER_TOKENS
ANSWER_TOKENS = 220
SAMPLE_TOKENS = 900  # the model writes a thinking note first, longer after a long tool result; 220 cut it off mid-note
NUDGE = "That is enough reading. Do not run anything else. Answer my request now from what you already have, in a few sentences."
CHARS_PER_TOKEN = 3.3


def quotas(n: int) -> dict[str, int]:
    q = {k: round(v * n) for k, v in MIX.items()}
    q["dt"] += n - sum(q.values())
    return q


def flags_of(plan: T.Plan) -> set[str]:
    found = {t for t in shlex.split(plan.reference[0]) if re.fullmatch(r"--?[A-Za-z][A-Za-z-]*", t)} if plan.reference else set()
    return found | {f for f in plan.flags if f.startswith("-")}


# ---- planning (no execution) ---------------------------------------------------------------------------------------


def plan_split(split: str, n: int, seed: int, used: set[str], blocker=None) -> dict[str, list[T.Plan]]:
    gen = T.Generator(split, seed, used, blocker)
    return {kind: [gen.draw(**DRAW[kind]) for _ in range(count)] for kind, count in quotas(n).items()}


def table(plans: list[T.Plan]) -> str:
    n = len(plans)
    tool_first = Counter(p.tool or "(no call)" for p in plans)
    tool_any: Counter[str] = Counter()
    for p in plans:
        used = {p.tool} if p.tool else set()
        if p.intent in T.SECOND_TOOL:
            used.add(T.SECOND_TOOL[p.intent])
        if p.kind == "continue":
            used.add("readit")
        tool_any.update(used)
    kinds = Counter(p.kind for p in plans)
    by_intent = Counter(p.intent for p in plans)
    by_flag: Counter[str] = Counter()
    for p in plans:
        by_flag.update(flags_of(p))
    two_step = sum(p.kind in ("chain", "continue") for p in plans)
    no_tool = sum(not p.reference for p in plans)
    out = [f"conversations planned: {n}"]
    out.append(f"no call at all in the first turn: {no_tool} ({100 * no_tool / n:.1f}%)")
    out.append(f"two-step (chains + continuations): {two_step} ({100 * two_step / n:.1f}%)")
    out.append(f"recovering: {kinds['recover']}, follow-up answered from the shown output: {kinds['followup']}")
    out.append("")
    out.append("first call, by tool")
    out += [f"  {k:<16}{v:>6}  {100 * v / n:5.1f}%" for k, v in sorted(tool_first.items(), key=lambda kv: -kv[1])]
    out.append("tool used anywhere in the conversation")
    out += [f"  {k:<16}{v:>6}" for k, v in sorted(tool_any.items(), key=lambda kv: -kv[1])]
    out.append("by intent")
    for name, v in sorted(by_intent.items()):
        out.append(f"  {name:<22}{v:>6}")
    out.append("by flag exercised (first call plus declared)")
    for name, v in sorted(by_flag.items(), key=lambda kv: (-kv[1], kv[0])):
        out.append(f"  {name:<14}{v:>6}")
    return "\n".join(out)


# ---- execution ------------------------------------------------------------------------------------------------------


@dataclass
class Realized:
    plan: T.Plan
    messages: list[dict[str, object]] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    results: list[str] = field(default_factory=list)
    codes: list[int] = field(default_factory=list)
    slots: list[int] = field(default_factory=list)  # message indexes whose text is still to be sampled
    then: list[str] = field(default_factory=list)
    failure: str | None = None


_renderer = None


def renderer():
    """The model's own renderer and tokenizer (read from the local cache; no network needed)."""
    global _renderer
    if _renderer is None:
        from tinker_cookbook import model_info, renderers
        from tinker_cookbook.tokenizer_utils import get_tokenizer

        _renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    return _renderer


def real_tokens(r: "Realized") -> int:
    from data import render_sample

    return render_sample(sample_of(r, "x", 0, 0), renderer(), 10**9, 0.0).model_input.length


def est_tokens(messages: list[dict[str, object]]) -> int:
    chars = 0
    for m in messages:
        chars += len(str(m.get("content", "")))
        for c in m.get("tool_calls", []):  # type: ignore[union-attr]
            chars += len(json.dumps(c["function"]["arguments"])) + 20
    return int(chars / CHARS_PER_TOKEN) + 12 * len(messages)


def realize(plan: T.Plan) -> Realized:
    r = Realized(plan)
    msgs = r.messages
    msgs += [{"role": "system", "content": SYSTEM}, {"role": "user", "content": plan.request}]

    def answer() -> None:
        r.slots.append(len(msgs))
        msgs.append({"role": "assistant", "content": PLACEHOLDER})

    if not plan.reference:
        if plan.answer is not None:
            msgs.append({"role": "assistant", "content": plan.answer})
        else:
            answer()
        return r

    try:
        with W.episode(plan.setup) as world:

            def call(command: str) -> W.Result:
                res = W.run(command, world)
                call_id = f"call_{len(r.commands)}"
                msgs.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{"id": call_id, "type": "function", "function": {"name": "bash", "arguments": {"command": command}}}],
                    }
                )
                text = W.tool_text(res)
                msgs.append({"role": "tool", "name": "bash", "tool_call_id": call_id, "content": text})
                r.commands.append(command)
                r.results.append(text)
                r.codes.append(res.code)
                return res

            first = plan.reference[0]
            res = call(first)
            if res.refused or res.code == 2:
                r.failure = f"first call exits {res.code}: {first}"
                return r
            if plan.kind == "recover":
                if res.code == 0:
                    r.failure = "recover plan: first call succeeded"
                    return r
            elif res.code != 0:
                r.failure = f"first call exits {res.code}: {first}"
                return r
            nxt = plan.then_fn(first, r.results[0]) if plan.then_fn else []
            r.then = nxt
            kind = plan.kind
            if kind == "recover":
                use_call = bool(nxt) and random.Random(plan.request).random() < 0.5
                if use_call:
                    res2 = call(nxt[0])
                    if res2.refused or res2.code == 2:
                        r.failure = f"second call exits {res2.code}: {nxt[0]}"
                        return r
                answer()
            elif kind == "chain":
                if not nxt:
                    r.failure = "chain: no second command could be derived from the first output"
                    return r
                res2 = call(nxt[0])
                if res2.refused or res2.code != 0:
                    r.failure = f"second call exits {res2.code}: {nxt[0]}"
                    return r
                answer()
            elif kind == "continue":
                answer()
                msgs.append({"role": "user", "content": plan.followup})
                if not nxt:
                    r.failure = "continue: the first output has no NEXT marker (readit has no --offset yet?)"
                    return r
                res2 = call(nxt[0])
                if res2.refused or res2.code != 0:
                    r.failure = f"second call exits {res2.code}: {nxt[0]}"
                    return r
                answer()
            elif kind == "followup":
                answer()
                msgs.append({"role": "user", "content": plan.followup})
                answer()
            else:
                answer()
    except W.SetupError as exc:
        r.failure = f"setup: {exc}"
        return r
    tokens = real_tokens(r)
    if tokens + ANSWER_TOKENS * len(r.slots) > MAX_TOKENS:
        r.failure = f"too long: {tokens} tokens before {len(r.slots)} answers"
    return r


def task_of(r: Realized, task_id: str) -> Task:
    p = r.plan
    return Task(
        id=task_id,
        request=p.request,
        setup=p.setup,
        reference=p.reference,
        then=r.then if p.kind in ("chain", "continue", "recover") else [],
        followup=p.followup if p.kind in ("continue", "followup") else None,
        then_answer=p.then_answer,
        kind=p.kind,
        intent=p.intent,
    )


def sample_of(r: Realized, split: str, index: int, group: int) -> Sample:
    return Sample.model_validate(
        {
            "id": f"{split}-{index:05d}",
            "group": group + index,
            "skill": r.plan.intent,
            "phrase_family": r.plan.family,
            "commands": r.commands,
            "results": r.results,
            "answer": next(m["content"] for m in reversed(r.messages) if m["role"] == "assistant"),
            "messages": r.messages,
        }
    )


def build_split(
    split: str, n: int, seed: int, used: set[str], blocker, workers: int, stats: Counter, failures: list[str]
) -> list[Realized]:
    gen = T.Generator(split, seed, used, blocker)
    need = quotas(n)
    done: dict[str, list[Realized]] = {k: [] for k in need}
    with ThreadPoolExecutor(workers) as pool:
        for attempt in range(40):
            todo = [(k, gen.draw(**DRAW[k])) for k, c in need.items() for _ in range(c - len(done[k]))]
            if not todo:
                break
            for (kind, plan), r in zip(todo, pool.map(realize, [p for _, p in todo])):
                if r.failure:
                    stats[f"failure:{r.failure.split(':')[0].split(' exits')[0]}"] += 1
                    if len(failures) < 40:
                        failures.append(f"{plan.intent}: {r.failure}")
                    stats["failures"] += 1
                else:
                    done[kind].append(r)
        else:
            raise RuntimeError(f"{split}: could not fill the quotas after 40 rounds: {stats}")
    rows = [r for k in need for r in done[k]]
    random.Random(f"{seed}-shuffle").shuffle(rows)
    return rows


# ---- answers --------------------------------------------------------------------------------------------------------


def prefix_key(prefix: list[dict[str, object]]) -> str:
    return hashlib.sha256(json.dumps(prefix, sort_keys=True).encode()).hexdigest()


def sample_prompt(prefix: list[dict[str, object]]):
    sample = Sample(id="p", group=0, skill="", phrase_family="", commands=[], results=[], answer="", messages=prefix)  # type: ignore[arg-type]
    return sample.conversation()


def trim_answer(text: str, limit: int = 700) -> str:
    """The text up to its last sentence end (or line end) within ``limit`` characters; "" when there is none."""
    head = text[:limit]
    ends = [head.rfind(mark) for mark in (". ", ".\n", "!\n", "?\n", "\n")]
    end = max(ends)
    return head[: end + 1].strip() if end > 40 else ""


def estimate_jobs(rows: list[Realized]) -> dict[str, int]:
    slots = [len(r.slots) for r in rows]
    prompt = sum(est_tokens(r.messages[:s]) for r in rows for s in r.slots)
    return {"answers": sum(slots), "prompt_tokens_est": prompt, "sampled_tokens_upper": 3 * 220 * sum(slots)}


async def sample_answers(
    rows: list[Realized], cache: Path, budget_usd: float | None, eval_system: bool = False, check=None
) -> tuple[list[Realized], dict[str, int]]:
    """Fill every slot with a sample from the stock model (effort 0.0, temperature 0.7, 220 tokens, up to 3 tries).

    Slots are sampled in order, so a second answer sees the first. Prints the upper-bound cost first and refuses
    above ``budget_usd``; each answer is appended to ``cache`` as it arrives, so an interrupted run keeps what it
    paid for. ``eval_system`` puts the full evaluation instruction (with the fixture sentence) in the sampling prompt's system
    message; the stored conversation keeps the short training prompt. ``check(prefix, text)`` must hold for an answer to
    be kept: a failing answer counts as a failed try. Returns the rows left without an answer and the counts of answers that needed the nudge ("nudged": true in
    the cache), were cut at a sentence end ("trimmed": true) and were left out.
    """
    import tinker

    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

    answers: dict[str, str] = {}
    marks: dict[str, tuple[bool, bool]] = {}  # key -> (nudged, trimmed)
    if cache.exists():
        for rec in map(json.loads, cache.read_text().splitlines()):
            answers[rec["key"]] = rec["answer"]
            marks[rec["key"]] = (bool(rec.get("nudged")), bool(rec.get("trimmed")))
    jobs = estimate_jobs(rows)
    left = max(0, jobs["answers"] - len(answers))  # second slots are keyed on the first answer, so this is a count, not a set
    share = left / max(1, jobs["answers"])
    jobs = {"answers": left, "prompt_tokens_est": int(jobs["prompt_tokens_est"] * share * 5 / 3), "sampled_tokens_upper": 5 * SAMPLE_TOKENS * left}
    rates = fetch_model_pricing(MODEL_NAME)
    bound = (
        rates.estimate_usd(TokenUsage(sampled=jobs["sampled_tokens_upper"], prefill_uncached=3 * jobs["prompt_tokens_est"])) if rates else None
    )
    print(f"Sampling up to {jobs['answers']} answers; list-price upper bound ${bound}")
    if budget_usd is not None and (not isinstance(bound, float) or bound > budget_usd):
        raise SystemExit(f"Upper bound {bound} is not within --budget-usd {budget_usd}.")
    if not os.environ.get("TINKER_API_KEY"):
        raise SystemExit("answers need the stock model: set TINKER_API_KEY, or run with --placeholders (offline, not for training)")
    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    client = await tinker.ServiceClient().create_sampling_client(base_model=MODEL_NAME)
    usage: list[tuple[int, int]] = []
    trimmed: list[str] = []
    used: set[str] = set()  # keys of the answers this set of conversations uses, cached or new
    failed: list[str] = []
    unanswered: list[Realized] = []
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("a") as out:

        async def one(row: Realized, which: int) -> None:
            idx = row.slots[which]
            prefix = [{**m} for m in row.messages[:idx]]
            key = prefix_key(prefix)
            if key in answers:
                row.messages[idx]["content"] = answers[key]
                used.add(key)
                return
            spare, spare_nudged = "", False
            seen: list[tuple[str, int, str]] = []
            for attempt in range(6):
                asked = [{**prefix[0], "content": INSTRUCTION}, *prefix[1:]] if eval_system else prefix
                if attempt >= 3:
                    # Three tries asked for another call (the request wants more than one read gives). Ask for the
                    # answer outright; the stored conversation is unchanged.
                    asked = [*asked, {"role": "user", "content": NUDGE}]
                prompt = generation_prompt(renderer, sample_prompt(asked), 0.0)
                response = await client.sample(
                    prompt=prompt,
                    num_samples=1,
                    sampling_params=tinker.SamplingParams(max_tokens=SAMPLE_TOKENS * (3 if attempt == 5 else 1), temperature=0.7, stop=renderer.get_stop_sequences()),
                )
                tokens = response.sequences[0].tokens
                message, termination = renderer.parse_response(tokens)
                text = renderers.get_text_content(message).strip()
                usage.append((prompt.length, len(tokens)))
                if termination.is_clean and not message.get("tool_calls") and 0 < len(text) <= 700 and "<|" not in text and (check is None or check(prefix, text)):
                    answers[key] = text
                    used.add(key)
                    marks[key] = (attempt >= 3, False)
                    out.write(json.dumps({"key": key, "answer": text, **({"nudged": True} if attempt >= 3 else {})}) + "\n")
                    out.flush()
                    row.messages[idx]["content"] = text
                    return
                if termination.is_clean and text and "<|" not in text and not message.get("tool_calls") and len(text) > len(spare) and (check is None or check(prefix, text)):
                    spare, spare_nudged = text, attempt >= 3
                seen.append((str(termination), len(tokens), repr(message)[:600]))
            # Three tries ran long (a request for the page itself, say). Keep the longest one, cut at its last full
            # sentence inside the limit, and count it; give up only when no try produced any answer text.
            cut = trim_answer(spare)
            if cut and check is not None and not check(prefix, cut):
                cut = ""
            if not cut:
                failed.append(f"{row.plan.request!r}; tries: {[(a, b, c[-300:]) for a, b, c in seen]}")
                unanswered.append(row)
                return
            trimmed.append(key)
            used.add(key)
            marks[key] = (spare_nudged, True)
            answers[key] = cut
            out.write(json.dumps({"key": key, "answer": cut, "trimmed": True, **({"nudged": True} if spare_nudged else {})}) + "\n")
            out.flush()
            row.messages[idx]["content"] = cut

        for which in (0, 1):
            await asyncio.gather(*(one(r, which) for r in rows if len(r.slots) > which))
    if failed:
        print(f"No clean answer after six tries for {len(failed)} conversations; they are left out of the data:\n" + "\n".join(failed))
    billed = TokenUsage(prefill_uncached=sum(p for p, _ in usage), sampled=sum(c for _, c in usage))
    counts = {
        "answers_nudged": sum(marks[k][0] for k in used),
        "answers_shortened": sum(marks[k][1] for k in used),
        "answers_left_out": len(unanswered),
    }
    print(f"Answers that needed the nudge after three tries asked for another call or ran long: {counts['answers_nudged']}")
    print(f"Answers cut at a sentence end after five tries: {counts['answers_shortened']}")
    print(f"Sampled {len(usage)} calls; list price ${rates.estimate_usd(billed) if rates else 'unknown'}")
    return unanswered, counts


# ---- driver ---------------------------------------------------------------------------------------------------------


def build(
    output: Path,
    placeholders: bool = False,
    blind: Path | list[Path] | None = None,
    answers: Path | None = None,
    budget_usd: float | None = None,
    sizes: dict[str, int] | None = None,
    workers: int = 24,
) -> dict[str, object]:
    started = time.time()
    output.mkdir(parents=True, exist_ok=True)
    texts = blind_requests(blind)
    blocker = Blocker(texts) if texts else None
    used: set[str] = set()
    stats: Counter = Counter()
    failures: list[str] = []
    split_rows: dict[str, list[Realized]] = {}
    for split, (n, seed) in SPLITS.items():
        n = (sizes or {}).get(split, n)
        split_rows[split] = build_split(split, n, seed, used, blocker, workers, stats, failures)
    all_rows = [r for rows in split_rows.values() for r in rows]
    left_out: list[str] = []
    answer_counts: dict[str, int] = {}
    if not placeholders:
        unanswered, answer_counts = asyncio.run(sample_answers(all_rows, answers or output / "answers.jsonl", budget_usd))
        gone = {id(r) for r in unanswered}
        left_out = sorted(r.plan.request for r in unanswered)
        split_rows = {split: [r for r in rows if id(r) not in gone] for split, rows in split_rows.items()}
        all_rows = [r for r in all_rows if id(r) not in gone]
    counts: dict[str, int] = {}
    files: dict[str, str] = {}
    kinds: dict[str, dict[str, int]] = {}
    for (split, rows), group in zip(split_rows.items(), (100000, 500000, 600000), strict=True):
        samples = [sample_of(r, split, i, group) for i, r in enumerate(rows)]
        tasks = [task_of(r, s.id) for r, s in zip(rows, samples, strict=True)]
        path = output / f"{split}.jsonl"
        path.write_text("".join(s.model_dump_json() + "\n" for s in samples))
        (output / f"{split}.tasks.jsonl").write_text("".join(t.to_json() + "\n" for t in tasks))
        counts[split] = len(samples)
        kinds[split] = dict(Counter(r.plan.kind for r in rows))
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    exit2 = sum(c == 2 for r in all_rows for c in r.codes)
    flag_counts: Counter[str] = Counter()
    for r in all_rows:
        for c in r.commands:
            flag_counts.update(t for t in shlex.split(c) if re.fullmatch(r"--?[A-Za-z][A-Za-z-]*", t))
    manifest: dict[str, object] = {
        "placeholder_answers": placeholders,
        "counts": counts,
        "kinds": kinds,
        "commands_run": sum(len(r.commands) for r in all_rows),
        "reference_commands_exiting_2": exit2,
        "first_reference_exit_codes": dict(sorted(Counter(r.codes[0] for r in all_rows if r.codes).items())),
        "all_command_exit_codes": dict(sorted(Counter(c for r in all_rows for c in r.codes).items())),
        "rejected_and_redrawn": dict(stats),
        "first_failures": failures,
        "left_out_no_clean_answer": left_out,
        **answer_counts,
        "flags_in_conversations": dict(flag_counts.most_common()),
        "seconds": round(time.time() - started, 1),
        "files": files,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def blind_requests(blind: Path | list[Path] | None) -> list[str]:
    """The requests of one or several held-out JSONL files."""
    paths = [] if blind is None else [blind] if isinstance(blind, Path) else list(blind)
    return [json.loads(line)["request"] for p in paths for line in p.read_text().splitlines() if line.strip()]


def dry_run(sizes: dict[str, int] | None, blind: Path | list[Path] | None, samples_per_intent: int = 3) -> str:
    """Counts per tool, intent and flag from the plan, token estimates from a small executed sample. No network."""
    texts = blind_requests(blind)
    blocker = Blocker(texts) if texts else None
    used: set[str] = set()
    plans: list[T.Plan] = []
    per_split: dict[str, int] = {}
    for split, (n, seed) in SPLITS.items():
        n = (sizes or {}).get(split, n)
        got = [p for ps in plan_split(split, n, seed, used, blocker).values() for p in ps]
        per_split[split] = len(got)
        plans += got
    out = [f"splits: {per_split}", table(plans), ""]
    # token estimates: really run a few plans of every intent and tokenize them with the model's renderer
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    from data import render_sample

    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    by_intent: dict[str, list[T.Plan]] = {}
    for p in plans:
        by_intent.setdefault(p.intent, []).append(p)
    tokens_by_intent: dict[str, float] = {}
    answers_est = 0
    for name, ps in sorted(by_intent.items()):
        lengths = []
        for p in ps:
            if len(lengths) >= samples_per_intent:
                break
            r = realize(p)
            if r.failure:
                continue
            s = sample_of(r, "x", 0, 0)
            lengths.append(render_sample(s, renderer, 10**9, 0.0).model_input.length)
        tokens_by_intent[name] = sum(lengths) / len(lengths) if lengths else 0.0
    total = sum(tokens_by_intent[p.intent] for p in plans)
    train = sum(tokens_by_intent[p.intent] for p in plans if p.family.startswith("train-"))
    slots = sum((2 if p.kind in ("continue", "followup") else 1) for p in plans if p.answer is None)
    out.append("token estimates (renderer's own tokenizer on a handful of executed conversations per intent)")
    out.append(f"  all splits: ~{int(total):,} tokens, train: ~{int(train):,} trained tokens per epoch, mean {total / len(plans):.0f} per conversation")
    out.append(f"  answers to sample from the stock model: ~{slots} (3 tries x 220 tokens at most each)")
    out.append("  mean tokens by intent: " + ", ".join(f"{k}={v:.0f}" for k, v in sorted(tokens_by_intent.items())))
    return "\n".join(out)


# ---- the coverage supplement -----------------------------------------------------------------------------------------


def v1_requests(v1_dir: Path | None, blind_texts: list[str]) -> list[str]:
    """Every request (and follow-up question) of the round-one set: read from its task files when they are there,
    otherwise drawn again the way build() draws them."""
    out: list[str] = []
    if v1_dir and all((v1_dir / f"{s}.tasks.jsonl").exists() for s in SPLITS):
        for s in SPLITS:
            for line in (v1_dir / f"{s}.tasks.jsonl").read_text().splitlines():
                t = json.loads(line)
                out += [t["request"]] + ([t["followup"]] if t.get("followup") else [])
        return out
    used: set[str] = set()
    blocker = Blocker(blind_texts) if blind_texts else None
    for split, (n, seed) in SPLITS.items():
        out += [p.request for ps in plan_split(split, n, seed, used, blocker).values() for p in ps]
    return out


def supplement_blocker(blind_texts: list[str], earlier: list[str]):
    """Five-word rule against every blind file (strict) and against every round-one request (web addresses ignored)."""
    strict = Blocker(blind_texts) if blind_texts else None
    before = Blocker(earlier, ignore_urls=True)
    return lambda request: bool(strict and strict(request)) or before(request)


def build_supp_split(S, split: str, n: int, seed: int, used: set[str], blocker, workers: int, stats: Counter, failures: list[str]) -> list[Realized]:
    gen = S.SuppGenerator(split, seed, used, blocker, n)
    pending = gen.plans()
    done: list[Realized] = []
    with ThreadPoolExecutor(workers) as pool:
        for attempt in range(40):
            if not pending:
                break
            retry: list[T.Plan] = []
            for plan, r in zip(pending, pool.map(realize, pending)):
                if r.failure:
                    stats[f"failure:{r.failure.split(':')[0].split(' exits')[0]}"] += 1
                    stats["failures"] += 1
                    if len(failures) < 40:
                        failures.append(f"{plan.intent}: {r.failure}")
                    if plan.reference:
                        gen.uncount(plan)
                    retry.append(gen.replacement(plan.kind))
                else:
                    done.append(r)
            pending = retry
        else:
            raise RuntimeError(f"{split}: could not fill the supplement after 40 rounds: {stats}")
    random.Random(f"{seed}-shuffle-s2").shuffle(done)
    return done


def supplement_summary(S, split_rows: dict[str, list[Realized]]) -> dict[str, object]:
    train = [r.plan for r in split_rows["train"]]
    counts = S.coverage(train)
    keys = S.required_keys()
    return {
        "required_minimum": S.TARGET,
        "first_call_counts": {S.key_label(k): counts[k] for k in keys},
        "below_minimum": [S.key_label(k) for k in keys if counts[k] < S.TARGET],
        "no_call_share": {s: round(sum(not r.plan.reference for r in rows) / max(1, len(rows)), 3) for s, rows in split_rows.items()},
        "intents": {s: dict(sorted(Counter(r.plan.intent for r in rows).items())) for s, rows in split_rows.items()},
        "wordings_per_option": {k: len(v) for k, v in S.WORDINGS.items()},
        "wordings_held_out_for_test": {k: len(S.held_out(v, k)) for k, v in S.WORDINGS.items()},
        "carriers": len(S.CARRIERS),
        "carriers_held_out_for_test": len(S.held_out(S.CARRIERS, "carriers")),
        "help_flags_note": "-h and --help are counted over all five tools together, not per tool",
    }


def build_supplement(
    output: Path,
    placeholders: bool = False,
    blind: Path | list[Path] | None = None,
    answers: Path | None = None,
    budget_usd: float | None = None,
    sizes: dict[str, int] | None = None,
    workers: int = 24,
    v1_dir: Path | None = None,
) -> dict[str, object]:
    """train2 / valid2 / test2 (+ task sidecars and manifest2.json) next to the round-one files."""
    import supplement as S

    started = time.time()
    output.mkdir(parents=True, exist_ok=True)
    texts = blind_requests(blind)
    earlier = v1_requests(v1_dir or output, texts)
    blocker = supplement_blocker(texts, earlier)
    used: set[str] = set(earlier)
    stats: Counter = Counter()
    failures: list[str] = []
    split_rows: dict[str, list[Realized]] = {}
    for split, (n, seed) in S.SPLITS2.items():
        split_rows[split] = build_supp_split(S, split, (sizes or {}).get(split, n), seed, used, blocker, workers, stats, failures)
    all_rows = [r for rows in split_rows.values() for r in rows]
    left_out: list[str] = []
    answer_counts: dict[str, int] = {}
    if not placeholders:
        unanswered, answer_counts = asyncio.run(sample_answers(all_rows, answers or output / "answers2.jsonl", budget_usd))
        gone = {id(r) for r in unanswered}
        left_out = sorted(r.plan.request for r in unanswered)
        split_rows = {split: [r for r in rows if id(r) not in gone] for split, rows in split_rows.items()}
        all_rows = [r for r in all_rows if id(r) not in gone]
    files: dict[str, str] = {}
    counts: dict[str, int] = {}
    kinds: dict[str, dict[str, int]] = {}
    for (split, rows), group in zip(split_rows.items(), (700000, 800000, 900000), strict=True):
        samples = [sample_of(r, f"{split}2", i, group) for i, r in enumerate(rows)]
        tasks = [task_of(r, s.id) for r, s in zip(rows, samples, strict=True)]
        path = output / f"{split}2.jsonl"
        path.write_text("".join(s.model_dump_json() + "\n" for s in samples))
        (output / f"{split}2.tasks.jsonl").write_text("".join(t.to_json() + "\n" for t in tasks))
        counts[split] = len(samples)
        kinds[split] = dict(Counter(r.plan.kind for r in rows))
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    summary = supplement_summary(S, split_rows)
    manifest: dict[str, object] = {
        "placeholder_answers": placeholders,
        "counts": counts,
        "kinds": kinds,
        "commands_run": sum(len(r.commands) for r in all_rows),
        "reference_commands_exiting_2": sum(c == 2 for r in all_rows for c in r.codes),
        "first_reference_exit_codes": dict(sorted(Counter(r.codes[0] for r in all_rows if r.codes).items())),
        "rejected_and_redrawn": dict(stats),
        "first_failures": failures,
        "left_out_no_clean_answer": left_out,
        **answer_counts,
        **summary,
        "seconds": round(time.time() - started, 1),
        "files": files,
    }
    (output / "manifest2.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if counts["train"] >= S.SPLITS2["train"][0] and summary["below_minimum"]:
        raise SystemExit(f"coverage below {S.TARGET}: {summary['below_minimum']}")
    return manifest


def dry_run_supplement(sizes: dict[str, int] | None, blind: Path | list[Path] | None, v1_dir: Path | None, samples_per_intent: int = 2) -> str:
    """The supplement's coverage table, no-call share, wording counts and token estimates. No network, no full execution."""
    import supplement as S

    texts = blind_requests(blind)
    earlier = v1_requests(v1_dir, texts)
    blocker = supplement_blocker(texts, earlier)
    used: set[str] = set(earlier)
    plans: dict[str, list[T.Plan]] = {}
    for split, (n, seed) in S.SPLITS2.items():
        plans[split] = S.SuppGenerator(split, seed, used, blocker, (sizes or {}).get(split, n)).plans()
    flat = [p for ps in plans.values() for p in ps]
    out = [f"supplement splits: { {k: len(v) for k, v in plans.items()} }", f"no call at all: {sum(not p.reference for p in flat)} of {len(flat)} ({100 * sum(not p.reference for p in flat) / len(flat):.1f}%)", ""]
    out.append(S.coverage_table(plans["train"]))
    out.append("")
    out.append("option wordings (none uses the flag's own name); a quarter held out of training for test2")
    for k, v in S.WORDINGS.items():
        out.append(f"  {k:<14}{len(v):>3} wordings, {len(S.held_out(v, k))} held out")
    out.append(f"  carrier sentences {len(S.CARRIERS)}, {len(S.held_out(S.CARRIERS, 'carriers'))} held out")
    by_intent = Counter(p.intent for p in plans["train"])
    out.append(f"supplement intents (train): {len(by_intent)}")
    out += [f"  {k:<22}{v:>5}" for k, v in sorted(by_intent.items())]
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    from data import render_sample

    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    per: dict[str, list[T.Plan]] = {}
    for p in flat:
        per.setdefault(p.intent, []).append(p)
    mean: dict[str, float] = {}
    for name, ps in sorted(per.items()):
        lengths = []
        for p in ps:
            if len(lengths) >= samples_per_intent:
                break
            r = realize(p)
            if not r.failure:
                lengths.append(render_sample(sample_of(r, "x", 0, 0), renderer, 10**9, 0.0).model_input.length)
        mean[name] = sum(lengths) / len(lengths) if lengths else 0.0
    train = sum(mean[p.intent] for p in plans["train"])
    out.append(f"token estimate: train ~{int(train):,} trained tokens per epoch; all splits ~{int(sum(mean[p.intent] for p in flat)):,}")
    return "\n".join(out)


# ---- supplement three ---------------------------------------------------------------------------------------------------


def answer_check(prefix: list[dict[str, object]], text: str) -> bool:
    """The sampler's check: an answer after a tool result must report that result (faithful.answer_reports_output)."""
    outs = [m["content"] for m in prefix if m.get("role") == "tool"]
    return True if not outs else faithful.answer_reports_output(str(outs[-1]), text)


def earlier_requests(folder: Path | None, blind_texts: list[str]) -> list[str]:
    """Round one's requests and, when their task files are there, round two's."""
    out = v1_requests(folder, blind_texts)
    for s in ("train2", "valid2", "test2"):
        if folder and (folder / f"{s}.tasks.jsonl").exists():
            for line in (folder / f"{s}.tasks.jsonl").read_text().splitlines():
                t = json.loads(line)
                out += [t["request"]] + ([t["followup"]] if t.get("followup") else [])
    return out


def supplement3_summary(S3, split_rows: dict[str, list[Realized]]) -> dict[str, object]:
    train = [r.plan for r in split_rows["train"]]
    counts, goals = S3.coverage(train), S3.goals()
    low = [S3.key_label(k) for k, g in goals.items() if counts[k] < S3.requirement(k)]
    return {
        "requirements": {S3.key_label(k): counts[k] for k in goals},
        "required_minimums": {S3.key_label(k): S3.requirement(k) for k in goals},
        "below_minimum": low,
        "no_call_share": {s: round(sum(not r.plan.reference for r in rows) / max(1, len(rows)), 3) for s, rows in split_rows.items()},
        "no_call_kinds": {s: dict(sorted(Counter(r.plan.intent for r in rows if not r.plan.reference).items())) for s, rows in split_rows.items()},
        "help_spellings_below_4": [S3.key_label(k) for k, n in counts.items() if k[0] == "helpspell" and n < 4],
        "answer_sampling": "evaluation instruction (with the fixture sentence) in the sampling prompt; answers checked with faithful.answer_reports_output",
    }


def build_supplement3(
    output: Path,
    placeholders: bool = False,
    blind: Path | list[Path] | None = None,
    answers: Path | None = None,
    budget_usd: float | None = None,
    sizes: dict[str, int] | None = None,
    workers: int = 24,
    v1_dir: Path | None = None,
) -> dict[str, object]:
    """train3 / valid3 / test3 (+ task sidecars and manifest3.json) next to the earlier files."""
    import supplement3 as S3

    started = time.time()
    output.mkdir(parents=True, exist_ok=True)
    texts = blind_requests(blind)
    earlier = earlier_requests(v1_dir or output, texts)
    blocker = supplement_blocker(texts, earlier)
    used: set[str] = set(earlier)
    stats: Counter = Counter()
    failures: list[str] = []
    split_rows: dict[str, list[Realized]] = {}
    for split, (n, seed) in S3.SPLITS3.items():
        split_rows[split] = build_supp_split(S3, split, (sizes or {}).get(split, n), seed, used, blocker, workers, stats, failures)
    all_rows = [r for rows in split_rows.values() for r in rows]
    left_out: list[str] = []
    answer_counts: dict[str, int] = {}
    if not placeholders:
        unanswered, answer_counts = asyncio.run(
            sample_answers(all_rows, answers or output / "answers3.jsonl", budget_usd, eval_system=True, check=answer_check)
        )
        gone = {id(r) for r in unanswered}
        left_out = sorted(r.plan.request for r in unanswered)
        split_rows = {split: [r for r in rows if id(r) not in gone] for split, rows in split_rows.items()}
        all_rows = [r for r in all_rows if id(r) not in gone]
    files: dict[str, str] = {}
    counts: dict[str, int] = {}
    kinds: dict[str, dict[str, int]] = {}
    for (split, rows), group in zip(split_rows.items(), (1000000, 1100000, 1200000), strict=True):
        samples = [sample_of(r, f"{split}3", i, group) for i, r in enumerate(rows)]
        tasks = [task_of(r, s.id) for r, s in zip(rows, samples, strict=True)]
        path = output / f"{split}3.jsonl"
        path.write_text("".join(s.model_dump_json() + "\n" for s in samples))
        (output / f"{split}3.tasks.jsonl").write_text("".join(t.to_json() + "\n" for t in tasks))
        counts[split] = len(samples)
        kinds[split] = dict(Counter(r.plan.kind for r in rows))
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    summary = supplement3_summary(S3, split_rows)
    manifest: dict[str, object] = {
        "placeholder_answers": placeholders,
        "counts": counts,
        "kinds": kinds,
        "commands_run": sum(len(r.commands) for r in all_rows),
        "reference_commands_exiting_2": sum(c == 2 for r in all_rows for c in r.codes),
        "first_reference_exit_codes": dict(sorted(Counter(r.codes[0] for r in all_rows if r.codes).items())),
        "rejected_and_redrawn": dict(stats),
        "first_failures": failures,
        "left_out_no_clean_answer": left_out,
        **answer_counts,
        **summary,
        "seconds": round(time.time() - started, 1),
        "files": files,
    }
    (output / "manifest3.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if counts["train"] >= S3.SPLITS3["train"][0] and summary["below_minimum"]:
        raise SystemExit(f"coverage below the requirement: {summary['below_minimum']}")
    return manifest


def answer_bound(rows: list[Realized]) -> tuple[dict[str, int], float | None]:
    """The upper bound sample_answers prints before sampling these rows (six tries a slot, 900 tokens a try), without sampling.
    Reads the public pricing file for the rates; None when it cannot."""
    from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

    jobs = estimate_jobs(rows)
    jobs = {"answers": jobs["answers"], "prompt_tokens_est": int(jobs["prompt_tokens_est"] * 5 / 3), "sampled_tokens_upper": 5 * SAMPLE_TOKENS * jobs["answers"]}
    rates = fetch_model_pricing(MODEL_NAME)
    usd = rates.estimate_usd(TokenUsage(sampled=jobs["sampled_tokens_upper"], prefill_uncached=3 * jobs["prompt_tokens_est"])) if rates else None
    return jobs, usd


def dry_run_supplement3(sizes: dict[str, int] | None, blind: Path | list[Path] | None, v1_dir: Path | None, samples_per_intent: int = 1, price: bool = False) -> str:
    """Coverage table, no-call kinds and token estimates for supplement three. No network, no full execution."""
    import supplement3 as S3

    texts = blind_requests(blind)
    earlier = earlier_requests(v1_dir, texts)
    blocker = supplement_blocker(texts, earlier)
    used: set[str] = set(earlier)
    plans: dict[str, list[T.Plan]] = {}
    for split, (n, seed) in S3.SPLITS3.items():
        plans[split] = S3.Supp3Generator(split, seed, used, blocker, (sizes or {}).get(split, n)).plans()
    flat = [p for ps in plans.values() for p in ps]
    no = sum(not p.reference for p in flat)
    out = [f"supplement three splits: { {k: len(v) for k, v in plans.items()} }", f"no call at all: {no} of {len(flat)} ({100 * no / len(flat):.1f}%)", ""]
    out.append(S3.coverage_table(plans["train"]))
    out.append("")
    out.append("no-call kinds (train): " + ", ".join(f"{k.removeprefix('s3.nocall.')}={v}" for k, v in sorted(Counter(p.intent for p in plans["train"] if not p.reference).items())))
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    from data import render_sample

    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    per: dict[str, list[T.Plan]] = {}
    for p in flat:
        per.setdefault(p.intent.rsplit(".", 1)[0] if p.intent.startswith("s3.idea.") else p.intent, []).append(p)
    mean: dict[str, float] = {}
    for name, ps in sorted(per.items()):
        lengths = []
        for p in ps:
            if len(lengths) >= samples_per_intent:
                break
            r = realize(p)
            if not r.failure:
                lengths.append(render_sample(sample_of(r, "x", 0, 0), renderer, 10**9, 0.0).model_input.length)
        mean[name] = sum(lengths) / len(lengths) if lengths else 0.0
    key = lambda p: p.intent.rsplit(".", 1)[0] if p.intent.startswith("s3.idea.") else p.intent  # noqa: E731
    train = sum(mean[key(p)] for p in plans["train"])
    slots = sum(1 for p in flat if p.answer is None)
    out.append(f"token estimate: train ~{int(train):,} trained tokens per epoch; answers to sample ~{slots} (the tool half has answers after results, the no-call half mostly fixed or short)")
    if price:
        used2: set[str] = set(earlier)
        rows: list[Realized] = []
        for split, (n, seed) in S3.SPLITS3.items():
            rows += build_supp_split(S3, split, (sizes or {}).get(split, n), seed, used2, blocker, 4, Counter(), [])
        jobs, usd = answer_bound(rows)
        out.append(f"sampling bound for supplement three's answers: {jobs['answers']} answers, at most {jobs['prompt_tokens_est'] * 3:,} prompt tokens and {jobs['sampled_tokens_upper']:,} sampled tokens; list-price upper bound ${usd}")
    else:
        out.append("(add --price for the dollar bound of sampling these answers; it builds the set offline and reads the public pricing file)")
    return "\n".join(out)


# ---- repairing answers that do not report the result ------------------------------------------------------------------------

REPAIR_FILES = ("train", "valid", "train2", "valid2")
REPAIR_TRIES = 3


def answer_slots(row: dict) -> list[tuple[int, str, str]]:
    """(message index, tool name, the tool output the answer follows) for every text answer that follows a tool result."""
    out: list[tuple[int, str, str]] = []
    tool, last = "", None
    for i, m in enumerate(row["messages"]):
        if m["role"] == "assistant" and m.get("tool_calls"):
            tool = str(m["tool_calls"][0]["function"]["arguments"]["command"]).split()[0]
        elif m["role"] == "tool":
            last = m["content"]
        elif m["role"] == "assistant" and last is not None and i > 1:
            out.append((i, tool, last))
    return out


def find_failing(data: Path, names: tuple[str, ...] = REPAIR_FILES) -> dict[str, dict[str, object]]:
    """Per file: how many answers were checked, which fail, by tool."""
    report: dict[str, dict[str, object]] = {}
    for name in names:
        path = data / f"{name}.jsonl"
        if not path.exists():
            continue
        rows = [json.loads(line) for line in path.read_text().splitlines() if line]
        failing: list[tuple[int, int, str]] = []
        checked, by_tool, checked_by_tool = 0, Counter(), Counter()
        for ri, row in enumerate(rows):
            for mi, tool, out in answer_slots(row):
                checked += 1
                checked_by_tool[tool] += 1
                if not faithful.answer_reports_output(out, str(row["messages"][mi]["content"])):
                    failing.append((ri, mi, tool))
                    by_tool[tool] += 1
        report[name] = {"rows": rows, "checked": checked, "failing": failing, "by_tool": dict(by_tool), "checked_by_tool": dict(checked_by_tool)}
    return report


def failing_examples(report: dict[str, dict[str, object]], k: int = 5, seed: int = 1) -> list[dict[str, str]]:
    pool = [(n, rows[ri], mi, tool) for n, r in report.items() for rows in [r["rows"]] for ri, mi, tool in r["failing"]]  # type: ignore[index]
    random.Random(seed).shuffle(pool)
    out = []
    for n, row, mi, tool in pool[:k]:
        slot = next(s for s in answer_slots(row) if s[0] == mi)
        out.append({"file": n, "id": row["id"], "tool": tool, "request": row["messages"][1]["content"], "tool_output": slot[2][:260], "answer": row["messages"][mi]["content"][:260]})
    return out


def repair_bound(report: dict[str, dict[str, object]]) -> dict[str, int]:
    n = sum(len(r["failing"]) for r in report.values())  # type: ignore[arg-type]
    prompt = sum(est_tokens(r["rows"][ri]["messages"][:mi]) for r in report.values() for ri, mi, _ in r["failing"])  # type: ignore[index, union-attr]
    return {"failing": n, "tries": REPAIR_TRIES, "prompt_tokens_upper": prompt * REPAIR_TRIES, "sampled_tokens_upper": n * REPAIR_TRIES * SAMPLE_TOKENS}


async def resample_failing(report: dict[str, dict[str, object]], cache: Path, budget_usd: float | None, price: bool = True) -> dict[str, dict[str, int]]:
    """Resample each failing answer (up to three tries, the evaluation instruction in the system message, 900 tokens, the
    700-character cap) and keep it only if it passes the check. Mutates the rows in ``report``; returns counts per file."""
    import tinker

    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

    bound = repair_bound(report)
    rates = fetch_model_pricing(MODEL_NAME) if price else None
    usd = rates.estimate_usd(TokenUsage(sampled=bound["sampled_tokens_upper"], prefill_uncached=bound["prompt_tokens_upper"])) if rates else None
    print(f"Resampling up to {bound['failing']} answers, {REPAIR_TRIES} tries each; list-price upper bound ${usd}")
    if budget_usd is not None and (not isinstance(usd, float) or usd > budget_usd):
        raise SystemExit(f"Upper bound {usd} is not within --budget-usd {budget_usd}.")
    if not os.environ.get("TINKER_API_KEY"):
        raise SystemExit("repairing answers needs the stock model: set TINKER_API_KEY")
    cached: dict[str, str] = {}
    if cache.exists():
        cached = {r["key"]: r["answer"] for r in map(json.loads, cache.read_text().splitlines())}
    renderer = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))
    client = await tinker.ServiceClient().create_sampling_client(base_model=MODEL_NAME)
    cache.parent.mkdir(parents=True, exist_ok=True)
    counts = {n: {"repaired": 0, "still_failing": 0} for n in report}
    usage: list[tuple[int, int]] = []
    with cache.open("a") as out:

        async def one_row(name: str, row: dict, slots: list[tuple[int, str]]) -> None:
            for mi, _tool in slots:  # in order: a later answer sees the repaired earlier one
                prefix = [{**m} for m in row["messages"][:mi]]
                key = prefix_key(prefix)
                tool_out = next(m["content"] for m in reversed(prefix) if m["role"] == "tool")
                if key in cached:
                    row["messages"][mi]["content"] = cached[key]
                    counts[name]["repaired"] += 1
                    continue
                for _ in range(REPAIR_TRIES):
                    asked = [{**prefix[0], "content": INSTRUCTION}, *prefix[1:]]
                    prompt = generation_prompt(renderer, sample_prompt(asked), 0.0)
                    resp = await client.sample(prompt=prompt, num_samples=1, sampling_params=tinker.SamplingParams(max_tokens=SAMPLE_TOKENS, temperature=0.7, stop=renderer.get_stop_sequences()))
                    toks = resp.sequences[0].tokens
                    message, term = renderer.parse_response(toks)
                    text = renderers.get_text_content(message).strip()
                    usage.append((prompt.length, len(toks)))
                    if term.is_clean and not message.get("tool_calls") and 0 < len(text) <= 700 and "<|" not in text and faithful.answer_reports_output(str(tool_out), text):
                        cached[key] = text
                        out.write(json.dumps({"key": key, "answer": text}) + "\n")
                        out.flush()
                        row["messages"][mi]["content"] = text
                        counts[name]["repaired"] += 1
                        break
                else:
                    counts[name]["still_failing"] += 1

        jobs = []
        for name, r in report.items():
            by_row: dict[int, list[tuple[int, str]]] = {}
            for ri, mi, tool in r["failing"]:  # type: ignore[union-attr]
                by_row.setdefault(ri, []).append((mi, tool))
            jobs += [one_row(name, r["rows"][ri], sorted(sl)) for ri, sl in by_row.items()]  # type: ignore[index]
        await asyncio.gather(*jobs)
    billed = TokenUsage(prefill_uncached=sum(p for p, _ in usage), sampled=sum(c for _, c in usage))
    print(f"Sampled {len(usage)} calls; list price ${rates.estimate_usd(billed) if rates else 'unknown'}")
    return counts


def write_repaired(data: Path, report: dict[str, dict[str, object]], counts: dict[str, dict[str, int]] | None, bound: dict[str, int]) -> dict[str, object]:
    """Repaired copies ``NAME.r3.jsonl`` (and their task sidecars) and ``manifest.r3.json``; the originals stay as they are."""
    files: dict[str, object] = {}
    for name, r in report.items():
        rows = r["rows"]
        for row in rows:  # type: ignore[union-attr]
            assistants = [m for m in row["messages"] if m["role"] == "assistant"]
            row["answer"] = assistants[-1]["content"]
        path = data / f"{name}.r3.jsonl"
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))  # type: ignore[union-attr]
        side = data / f"{name}.tasks.jsonl"
        if side.exists():
            shutil.copyfile(side, data / f"{name}.r3.tasks.jsonl")
        failing = len(r["failing"])  # type: ignore[arg-type]
        c = (counts or {}).get(name, {"repaired": 0, "still_failing": failing})
        files[path.name] = {
            "checked": r["checked"], "failing": failing, "repaired": c["repaired"], "still_failing_left_as_they_were": c["still_failing"],
            "failing_by_tool": r["by_tool"], "checked_by_tool": r["checked_by_tool"], "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    manifest = {
        "placeholder_answers": False,
        "files": files,
        "totals": {k: sum(f[k] for f in files.values()) for k in ("checked", "failing", "repaired", "still_failing_left_as_they_were")},  # type: ignore[index]
        "tries": REPAIR_TRIES, "bound": bound,
    }
    (data / "manifest.r3.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def repair_answers(data: Path, dry_run: bool = False, answers: Path | None = None, budget_usd: float | None = None, price: bool = False) -> str | dict[str, object]:
    for f in ("manifest.json", "manifest2.json"):
        if (data / f).exists() and json.loads((data / f).read_text()).get("placeholder_answers"):
            raise SystemExit(f"{data / f} has placeholder answers: nothing to repair")
    report = find_failing(data)
    bound = repair_bound(report)
    if dry_run:
        lines = ["answers that do not report the tool's output (faithful.answer_reports_output), by file and tool"]
        for name, r in report.items():
            lines.append(f"  {name}.jsonl: checked {r['checked']}, failing {len(r['failing'])}  by tool: {r['by_tool']}  of: {r['checked_by_tool']}")  # type: ignore[arg-type]
        lines.append(f"resampling bound: {bound['failing']} answers x {bound['tries']} tries; at most {bound['prompt_tokens_upper']:,} prompt tokens and {bound['sampled_tokens_upper']:,} sampled tokens")
        if price:
            from tinker_cookbook.utils.cost_estimation import TokenUsage, fetch_model_pricing

            rates = fetch_model_pricing(MODEL_NAME)
            lines.append(f"list-price upper bound: ${rates.estimate_usd(TokenUsage(sampled=bound['sampled_tokens_upper'], prefill_uncached=bound['prompt_tokens_upper'])) if rates else 'unknown'}")
        else:
            lines.append("(add --price to turn the token bound into dollars; that reads the public pricing file)")
        lines.append("five failing answers:")
        for e in failing_examples(report):
            lines.append(f"  [{e['file']} {e['id']} {e['tool']}] request: {e['request']!r}\n     output: {e['tool_output']!r}\n     answer: {e['answer']!r}")
        return "\n".join(lines)
    counts = asyncio.run(resample_failing(report, answers or data / "answers-r3.jsonl", budget_usd, price=True))
    return write_repaired(data, report, counts, bound)


def parse_sizes(text: str | None) -> dict[str, int] | None:
    if not text:
        return None
    return {k: int(v) for k, v in (part.split("=") for part in text.split(","))}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--answers", type=Path, help="cache of sampled answers (default: output/answers.jsonl)")
    ap.add_argument("--blind", type=Path, action="append", help="held-out JSONL (repeatable); drop any generated request sharing a 5-word run with any of them")
    ap.add_argument("--supplement", action="store_true", help="round two: the coverage supplement (train2/valid2/test2, answers2.jsonl, manifest2.json)")
    ap.add_argument("--supplement3", action="store_true", help="round three: supplement three (train3/valid3/test3, answers3.jsonl, manifest3.json)")
    ap.add_argument("--repair-answers", action="store_true", help="round three: resample round one's and two's answers that do not report the tool output; writes *.r3.jsonl copies")
    ap.add_argument("--price", action="store_true", help="with --dry-run (--repair-answers or --supplement3): also print the dollar bound (reads the public pricing file; no key)")
    ap.add_argument("--v1-dir", type=Path, help="where the round-one *.tasks.jsonl are (default: --output); with --supplement their requests are kept out")
    ap.add_argument("--dry-run", action="store_true", help="print the coverage table and token estimates, write nothing")
    ap.add_argument("--placeholders", action="store_true", help="offline: run every command, write placeholder answers (not for training)")
    ap.add_argument("--budget-usd", type=float, help="refuse to sample if the upper-bound list price is higher")
    ap.add_argument("--sizes", help="override split sizes, for example train=400,valid=40,test=40")
    ap.add_argument("--workers", type=int, default=24)
    args = ap.parse_args()
    sizes = parse_sizes(args.sizes)
    blind = args.blind
    if args.dry_run or args.placeholders:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the tokenizer comes from the local cache
    if args.repair_answers:
        result = repair_answers(args.output, args.dry_run, args.answers, args.budget_usd, args.price)
        print(result if isinstance(result, str) else json.dumps(result, indent=2))
        sys.exit(0)
    if args.dry_run:
        print(
            dry_run_supplement3(sizes, blind, args.v1_dir or args.output, price=args.price) if args.supplement3
            else dry_run_supplement(sizes, blind, args.v1_dir or args.output) if args.supplement else dry_run(sizes, blind)
        )
        sys.exit(0)
    if args.supplement3:
        print(json.dumps(build_supplement3(args.output, args.placeholders, blind, args.answers, args.budget_usd, sizes, args.workers, args.v1_dir), indent=2))
    elif args.supplement:
        print(json.dumps(build_supplement(args.output, args.placeholders, blind, args.answers, args.budget_usd, sizes, args.workers, args.v1_dir), indent=2))
    else:
        print(json.dumps(build(args.output, args.placeholders, blind, args.answers, args.budget_usd, sizes, args.workers), indent=2))
