"""Round two: the coverage supplement, the sampler's marks, the native arm, the lenient score and the combined training data."""

import asyncio
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

import callsig
import eval as E
import overlap
import prepare
import prompts as P
import supplement as S
import tasks as T
import tools
import train
import world as W
from data import Task, load_samples
from test_eval import RENDERER, Replay
from test_strict import manual_flags, subcommand_manuals
from tinker_cookbook import renderers

SMALL = {"train": 150, "valid": 24, "test": 24}


# ---- the supplement's coverage -----------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def full_plans() -> dict[str, list[T.Plan]]:
    """The full-size supplement, planned only (no execution)."""
    return {split: S.SuppGenerator(split, seed, set(), None, n).plans() for split, (n, seed) in S.SPLITS2.items()}


def manual_keys() -> set[tuple[str, ...]]:
    """Every (tool, flag) and (sub, tool, subcommand) the manuals name, read from the manuals themselves."""
    keys: set[tuple[str, ...]] = set()
    for tool in tools.TOOLS:
        texts = [tools.manual(tool)] + (subcommand_manuals(tool) if tool in tools.SUBCOMMANDS else [])
        for text in texts:
            keys |= {(tool, name) for name in manual_flags(text) if name not in S.HELP_FLAGS}
        keys |= {("sub", tool, sub) for sub in tools.SUBCOMMANDS.get(tool, [])}
    return keys


def test_required_keys_are_the_manuals_flags_and_subcommands() -> None:
    required = set(S.required_keys())
    assert manual_keys() <= required  # nothing the manuals name is left out
    assert {("help", "h"), ("help", "help")} <= required


def test_every_flag_and_subcommand_is_the_first_call_of_at_least_60_training_conversations(full_plans) -> None:
    counts = S.coverage(full_plans["train"])
    short = {S.key_label(k): counts[k] for k in sorted(manual_keys()) if counts[k] < S.TARGET}
    assert not short, short
    assert counts[("help", "h")] >= S.TARGET and counts[("help", "help")] >= S.TARGET
    table = S.coverage_table(full_plans["train"])
    assert "below" not in table and "memit -t" in table and "dateit zones (subcommand)" in table


def test_first_call_counts_are_of_the_first_call_only() -> None:
    plan = T.Plan(intent="x", kind="chain", tool="memit", flags=(), request="r", family="f", setup=[], reference=["memit find tea --limit 2"], group="")
    chained = T.Plan(intent="y", kind="chain", tool="memit", flags=(), request="r2", family="f", setup=[], reference=["memit list"], then_fn=lambda *a: ["memit show 1 --json"], group="")
    counts = S.coverage([plan, chained])
    assert counts[("memit", "limit")] == 1 and counts[("memit", "json")] == 0 and counts[("sub", "memit", "find")] == 1


def test_about_a_fifth_need_no_call_in_every_split(full_plans) -> None:
    for split, plans in full_plans.items():
        share = sum(not p.reference for p in plans) / len(plans)
        assert 0.19 <= share <= 0.21, (split, share)
        kinds = Counter(p.intent for p in plans if not p.reference)
        assert kinds["s2.lookalike"] > 40 / 10 and kinds["s2.nocan"] > 40 / 10
    lookalike = [p for p in full_plans["train"] if p.intent == "s2.lookalike"]
    assert any("note" in p.request.lower() or "time" in p.request.lower() for p in lookalike)
    nocan = " ".join(p.request.lower() for p in full_plans["train"] if p.intent == "s2.nocan")
    for need in ("send", "call", "open", "alarm"):
        assert need in nocan


# ---- wordings ------------------------------------------------------------------------------------------------------------

FORBIDDEN = {  # words that would be the flag's own name
    "count": ["limit", "--count", " -n"], "cap": ["max-chars", "max chars", "max_chars"], "offset_chars": ["offset"], "offset_items": ["offset"],
    "hours": ["--hours"], "since": ["--since"], "urls": ["urls-only", "urls only", "--urls"], "markdown": ["markdown"], "json": ["json"],
    "ctx": ["-c "], "ctx0": ["-c "], "case": ["--case"], "links": ["--links"], "grep": ["grep"], "grep_alt": ["grep"], "from_date": ["--from"],
    "tz": ["--tz"], "convert": ["--from", "--to"], "unit": ["--unit"], "tag": ["--tag", "tags"], "about": ["--about", "--subject"],
    "searxng": ["searxng"], "help": ["--help", " -h"],
}


def test_every_option_has_at_least_20_everyday_wordings_none_using_the_flag_name() -> None:
    assert set(FORBIDDEN) == set(S.WORDINGS)
    for key, items in S.WORDINGS.items():
        assert len(items) >= 20 and len(set(items)) == len(items), key
        for item in items:
            assert not any(bad in f" {item.lower()} " for bad in FORBIDDEN[key]), (key, item)
    assert len(S.CARRIERS) >= 12


def test_every_entry_can_be_drawn_in_every_split() -> None:
    import random

    for e in S.ENTRIES:
        for split in ("train", "valid", "test"):
            plans = [S.build_plan(e, random.Random(f"{e.id}{i}"), split, Counter(), 70) for i in range(8)]
            assert any(p and p.request and p.reference for p in plans), (e.id, split)


def test_a_quarter_of_wordings_carriers_and_cores_are_held_out_of_training() -> None:
    lists = {**{f"w:{k}": (v, k) for k, v in S.WORDINGS.items()}, "carriers": (S.CARRIERS, "carriers"), **{f"core:{k}": (v, k) for k, v in S.CORES.items()}}
    for name, (items, key) in lists.items():
        train_, valid, test = (set(S.usable(items, key, s)) for s in ("train", "valid", "test"))
        assert test and not (train_ & test), name
        assert test <= valid and valid - test <= train_, name
        assert len(test) >= len(items) // 4, name
    assert len(set(S.held_out(S.CARRIERS, "carriers"))) == len(S.CARRIERS) // 4


def test_test_requests_use_only_held_out_carriers_and_wordings(monkeypatch) -> None:
    import random

    marked = [f"K{i} {{core}} / {{opt}}" for i in range(20)]
    monkeypatch.setattr(S, "CARRIERS", marked)
    held = {m.split()[0] for m in S.held_out(marked, "carriers")}
    for split in ("train", "test"):
        used = {S.compose_request(random.Random(i), split, "read a page", ["x"]).split()[0] for i in range(300)}
        assert used and (used <= held if split == "test" else not used & held), split
    for key in ("json", "count"):
        for split in ("train", "test"):
            got = {S.word(random.Random(i), split, key) for i in range(400)}
            assert got <= set(S.usable(S.WORDINGS[key], key, split))
        assert not set(S.usable(S.WORDINGS[key], key, "train")) & set(S.usable(S.WORDINGS[key], key, "test"))


# ---- building the supplement ----------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def v1(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("v1")
    prepare.build(path, placeholders=True, sizes={"train": 80, "valid": 20, "test": 20}, workers=8)
    return path


@pytest.fixture(scope="module")
def supp(v1, tmp_path_factory) -> tuple[Path, dict]:
    out = tmp_path_factory.mktemp("supp")
    return out, prepare.build_supplement(out, placeholders=True, sizes=SMALL, workers=8, v1_dir=v1)


def test_supplement_is_run_in_the_world_and_scores_zero_reference_failures(supp) -> None:
    out, m = supp
    assert m["reference_commands_exiting_2"] == 0 and m["counts"] == SMALL and not m["first_failures"]
    assert set(m["first_reference_exit_codes"]) == {0}
    for split in SMALL:
        samples = load_samples(out / f"{split}2.jsonl")
        tasks = [json.loads(line) for line in (out / f"{split}2.tasks.jsonl").read_text().splitlines()]
        assert len(samples) == len(tasks) == SMALL[split] and all(s.id.startswith(f"{split}2-") for s in samples)
    assert m["no_call_share"]["train"] == pytest.approx(0.2, abs=0.02)
    assert {"wordings_per_option", "first_call_counts", "answers_nudged"} - set(m) == {"answers_nudged"}  # no sampling, no answer marks


def test_supplement_never_repeats_a_round_one_request_or_a_blind_run_of_five_words(v1, supp, tmp_path) -> None:
    out, _ = supp
    earlier = prepare.v1_requests(v1, [])
    mine = [json.loads(line)["request"] for s in SMALL for line in (out / f"{s}2.tasks.jsonl").read_text().splitlines()]
    assert not set(mine) & set(earlier) and len(set(mine)) == len(mine)
    assert not any(overlap.Blocker(earlier, ignore_urls=True)(r) for r in mine)
    victims = [r for r in mine if r.count(" ") > 8][:14]
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text("".join(json.dumps({"request": r}) + "\n" for r in victims[:7]))
    b.write_text("".join(json.dumps({"request": r}) + "\n" for r in victims[7:]))
    again = tmp_path / "again"
    prepare.build_supplement(again, placeholders=True, sizes=SMALL, workers=8, v1_dir=v1, blind=[a, b])
    after = [json.loads(line)["request"] for s in SMALL for line in (again / f"{s}2.tasks.jsonl").read_text().splitlines()]
    blocker = overlap.Blocker(victims)
    assert not any(blocker(r) for r in after)
    assert prepare.blind_requests([a, b]) == victims and prepare.blind_requests(a) == victims[:7] and prepare.blind_requests(None) == []


def test_supplement_output_is_byte_identical_on_a_second_run(v1, supp, tmp_path) -> None:
    out, _ = supp
    prepare.build_supplement(tmp_path, placeholders=True, sizes=SMALL, workers=3, v1_dir=v1)
    for name in ("train2.jsonl", "valid2.jsonl", "test2.jsonl", "train2.tasks.jsonl", "valid2.tasks.jsonl", "test2.tasks.jsonl"):
        assert (out / name).read_bytes() == (tmp_path / name).read_bytes(), name


def test_round_one_is_untouched_by_the_new_options(v1, tmp_path) -> None:
    again = tmp_path / "again"
    prepare.build(again, placeholders=True, sizes={"train": 80, "valid": 20, "test": 20}, workers=4, blind=[])
    for name in ("train.jsonl", "valid.jsonl", "test.jsonl", "train.tasks.jsonl"):
        assert (v1 / name).read_bytes() == (again / name).read_bytes(), name
    assert not (again / "manifest2.json").exists()


def test_supplement_dry_run_prints_the_coverage_table(v1) -> None:
    text = prepare.dry_run_supplement({"train": 120, "valid": 20, "test": 20}, None, v1, samples_per_intent=1)
    assert "first-call conversations per flag" in text and "memit --about" in text and "wordings" in text and "token estimate" in text


def test_callsig_flag_names() -> None:
    assert callsig.flag_names("memit find tea -n 3 --tags a --json") == ["n", "tags", "json"]
    assert callsig.flag_names("dateit add today -3w --tz Tokyo") == ["tz"]
    assert callsig.flag_names("readit --max-chars=300 https://a.example/x") == ["max-chars"]


def test_blocker_can_ignore_web_addresses() -> None:
    held = ["read https://harborridgecourier.example/news/how-glaciers-carve-valleys please"]
    new = "show https://harborridgecourier.example/news/how-glaciers-carve-valleys now"
    assert overlap.Blocker(held)(new) and not overlap.Blocker(held, ignore_urls=True)(new)


# ---- the sampler's marks ----------------------------------------------------------------------------------------------------


def sampler_fixture(monkeypatch, replies: list[str]) -> tuple[list[int], type]:
    """A fake stock model: reply ``i`` is a tool call when it is "call", else an answer with that text."""
    import tinker
    import tinker_cookbook.utils.cost_estimation as ce
    from data import generation_prompt

    probe = [renderers.Message(role="system", content="s"), renderers.Message(role="user", content="u")]
    prompt = generation_prompt(RENDERER, probe, 0.0)

    def tokens_of(message: renderers.Message) -> list[int]:
        full, _ = RENDERER.build_supervised_example([*probe, message], effort=0.0)
        return full.to_ints()[prompt.length :]

    call_body = renderers.ToolCall.FunctionBody(name="bash", arguments=json.dumps({"command": "memit list"}))
    call = renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id="c1", function=call_body)])
    calls: list[int] = []
    queue = list(replies)

    class Client:
        async def sample(self, *, prompt, num_samples, sampling_params):
            calls.append(prompt.length)
            reply = queue.pop(0) if queue else replies[-1]
            toks = tokens_of(call) if reply == "call" else tokens_of(renderers.Message(role="assistant", content=reply))
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=toks)])

    class Service:
        async def create_sampling_client(self, **kwargs):
            return Client()

    monkeypatch.setattr(tinker, "ServiceClient", Service)
    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda usage: 0.01))
    monkeypatch.setenv("TINKER_API_KEY", "not-a-real-key")
    return calls, Client


def one_row() -> prepare.Realized:
    plan = T.Plan(intent="s2.lookalike", kind="notool", tool="", flags=(), request="what is a leap year?", family="f", setup=[], reference=[], group="s2")
    row = prepare.realize(plan)
    assert len(row.slots) == 1
    return row


def test_answers_that_needed_the_nudge_are_marked_and_counted(tmp_path, monkeypatch) -> None:
    sampler_fixture(monkeypatch, ["call", "call", "call", "A leap year has an extra day."])
    row, cache = one_row(), tmp_path / "answers2.jsonl"
    left, counts = asyncio.run(prepare.sample_answers([row], cache, 1.0))
    assert not left and counts == {"answers_nudged": 1, "answers_shortened": 0, "answers_left_out": 0}
    assert [json.loads(line) for line in cache.read_text().splitlines()][0]["nudged"] is True
    again, counts2 = asyncio.run(prepare.sample_answers([one_row()], cache, 1.0))  # read back from the cache: still counted
    assert counts2["answers_nudged"] == 1 and not again


def test_a_plain_first_answer_is_not_marked_nudged(tmp_path, monkeypatch) -> None:
    sampler_fixture(monkeypatch, ["Because of the orbit."])
    cache = tmp_path / "answers2.jsonl"
    _, counts = asyncio.run(prepare.sample_answers([one_row()], cache, 1.0))
    assert counts == {"answers_nudged": 0, "answers_shortened": 0, "answers_left_out": 0}
    assert "nudged" not in json.loads(cache.read_text().splitlines()[0])


def test_shortened_and_left_out_answers_are_counted(tmp_path, monkeypatch) -> None:
    long = " ".join(f"Sentence number {i} says something useful about leap years." for i in range(30))
    sampler_fixture(monkeypatch, [long])
    cache = tmp_path / "a.jsonl"
    left, counts = asyncio.run(prepare.sample_answers([one_row()], cache, 1.0))
    rec = json.loads(cache.read_text().splitlines()[0])
    assert not left and counts["answers_shortened"] == 1 and rec["trimmed"] is True and len(rec["answer"]) <= 700
    sampler_fixture(monkeypatch, ["call"])
    left, counts = asyncio.run(prepare.sample_answers([one_row()], tmp_path / "b.jsonl", 1.0))
    assert len(left) == 1 and counts["answers_left_out"] == 1


def test_the_manifest_carries_the_answer_counts(tmp_path, monkeypatch) -> None:
    async def fake(rows, cache, budget):
        return [], {"answers_nudged": 3, "answers_shortened": 2, "answers_left_out": 0}

    monkeypatch.setattr(prepare, "sample_answers", fake)
    v1_dir = tmp_path / "v1"
    prepare.build(v1_dir, placeholders=True, sizes={"train": 40, "valid": 10, "test": 10}, workers=4)
    m = prepare.build_supplement(tmp_path / "s", placeholders=False, sizes={"train": 40, "valid": 10, "test": 10}, workers=4, v1_dir=v1_dir)
    assert (m["answers_nudged"], m["answers_shortened"], m["answers_left_out"]) == (3, 2, 0)
    assert json.loads((tmp_path / "s" / "manifest2.json").read_text())["answers_nudged"] == 3


# ---- the native arm ---------------------------------------------------------------------------------------------------------


def native_call(name: str, args: object, call_id: str = "n1") -> renderers.Message:
    body = renderers.ToolCall.FunctionBody(name=name, arguments=json.dumps(args))
    return renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id=call_id, function=body)])


def test_native_arm_declares_each_tool_as_its_own_function() -> None:
    request = "what time is it in Tokyo?"
    msgs = P.arm_messages(request, "native", RENDERER)
    declared = json.loads(msgs[1]["content"])
    assert [t["function"]["name"] for t in declared] == tools.TOOLS
    for spec, tool in zip(declared, tools.TOOLS):
        fn = spec["function"]
        assert fn["description"] == tools.manual_text(tool) and fn["description"].startswith(tools.manual(tool))
        assert fn["parameters"]["properties"].keys() == {"args"} and fn["parameters"]["properties"]["args"]["type"] == "string"
    system = str(msgs[0]["content"])
    assert P.INSTRUCTION in system and P.ONE_TOOL in system and "bash" not in system and P.ANSWER_HINT not in system
    tokens = {arm: len(RENDERER.build_generation_prompt(P.arm_messages(request, arm, RENDERER), effort=0.0).to_ints()) for arm in P.ARMS}
    assert tokens["native"] > 1500 and tokens["native"] > 10 * tokens["adapter"]  # the declarations are counted


def test_answer_hint_goes_to_manual_and_native_only() -> None:
    for arm in P.ARMS:
        plain, hinted = P.arm_messages("hi", arm, RENDERER), P.arm_messages("hi", arm, RENDERER, answer_hint=True)
        assert (plain != hinted) == (arm in ("manual", "native")), arm
        assert (P.ANSWER_HINT in str(hinted)) == (arm in ("manual", "native")), arm
    assert P.ANSWER_HINT == "Keep the final answer short: a few sentences, not a copy of the tool output."
    assert P.manual_system() == f"{P.INSTRUCTION}\n{P.ONE_CALL}\n\n{tools.manuals()}"  # round one's prompt is unchanged


def test_native_calls_run_as_the_tool_name_plus_args() -> None:
    ok = native_call("memit", {"args": "find tea --limit 2"})
    assert E.parse_turn(ok, True, arm="native") == ("call", "memit find tea --limit 2")
    assert E.parse_turn(native_call("dateit", {"args": ""}), True, arm="native") == ("call", "dateit")
    for bad in (native_call("bash", {"command": "memit list"}), native_call("mkdir", {"args": "x"}), native_call("memit", {"command": "list"}),
                native_call("memit", {"args": [1, 2]}), native_call("memit", {"args": "list", "extra": 1})):
        assert E.parse_turn(bad, True, arm="native")[0] == "invalid"
    # the model often sends the argument list itself; that is a call too
    assert E.parse_turn(native_call("memit", {"args": ["list"]}), True, arm="native") == ("call", "memit list")
    assert E.parse_turn(native_call("web_search", {"args": ["-n 4 cold brew coffee"]}), True, arm="native") == ("call", "web_search -n 4 cold brew coffee")
    assert E.parse_turn(native_call("dateit", {"args": ["add", "2027-08-23 15:00", "41w"]}), True, arm="native") == ("call", "dateit add '2027-08-23 15:00' 41w")
    assert E.parse_turn(ok, True, arm="manual")[0] == "invalid" and E.parse_turn(ok, True)[0] == "invalid"
    assert E.parse_turn(native_call("bash", {"command": "memit list"}), True) == ("call", "memit list")


def test_native_closed_loop_runs_the_predicted_command() -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    with W.episode() as w:
        result = W.tool_text(W.run("dateit now --tz Tokyo", w))
    conv = P.arm_messages(t.request, "native", RENDERER)
    start = len(conv)
    conv += [native_call("dateit", {"args": "now --tz Tokyo"}), renderers.Message(role="tool", name="dateit", tool_call_id="n1", content=result),
             renderers.Message(role="assistant", content="It is 03:00 in Tokyo.")]
    ep = asyncio.run(E.run_episode(t, "native", Replay(conv, [start, start + 2]), RENDERER, 0.0, 512))
    assert ep.end == "answered" and ep.kinds == ["call", "final"] and ep.commands == ["dateit now --tz Tokyo"]
    s = E.score(ep)
    assert s["first_command_right"] == 1 and s["first_command_right_lenient"] == 1 and s["exact_sequence"] == 1
    assert ep.prompt_tokens_by_turn[0] > 1500 and not ep.answer_hint


def test_a_bash_call_in_the_native_arm_is_invalid_and_ends_the_episode() -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    conv = P.arm_messages(t.request, "native", RENDERER)
    start = len(conv)
    conv += [native_call("bash", {"command": "dateit now --tz Tokyo"})]
    ep = asyncio.run(E.run_episode(t, "native", Replay(conv, [start]), RENDERER, 0.0, 512))
    assert ep.kinds == ["invalid"] and ep.commands == [] and E.score(ep)["first_command_right"] == 0
    assert E.score(ep)["first_command_right_lenient"] == 1  # a command in a wrongly shaped call still counts leniently


def test_answer_hint_reaches_the_prompt_and_is_logged(tmp_path) -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    seen: list[list[int]] = []

    class Final:
        async def sample(self, *, prompt, **kw):
            seen.append(prompt.to_ints())
            full, _ = RENDERER.build_supervised_example([*P.arm_messages(t.request, "native", RENDERER, True), renderers.Message(role="assistant", content="ok")], effort=0.0)
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[prompt.length :])])

    hinted = E.ToolsEvaluator([t], "native", log_path=str(tmp_path), prefix="x", answer_hint=True)
    asyncio.run(hinted(Final()))
    assert hinted.answer_hint and hinted.episodes[0].answer_hint
    assert seen[0] == RENDERER.build_generation_prompt(P.arm_messages(t.request, "native", RENDERER, True), effort=0.0).to_ints()
    adapter = E.ToolsEvaluator([t], "adapter", log_path=str(tmp_path), prefix="x", answer_hint=True)
    assert not adapter.answer_hint  # the adapter arm never gets the hint
    row = json.loads(next(tmp_path.glob("*native*.jsonl")).read_text().splitlines()[0])
    assert row["answer_hint"] is True and "first_call_lenient" in row


# ---- the lenient score -----------------------------------------------------------------------------------------------------------


def lenient_episode(task: Task, message, arm: str = "adapter") -> E.Episode:
    return E.Episode(task, arm, commands=[], kinds=["parallel"], lenient_command=E.lenient_command(message, arm), lenient_set=True)


def test_lenient_command_reads_the_first_command_however_it_was_delivered() -> None:
    one = native_call("bash", {"command": "memit list"})
    two = renderers.Message(role="assistant", content="", tool_calls=[*one["tool_calls"], *native_call("bash", {"command": "memit stats"}, "n2")["tool_calls"]])
    assert E.lenient_command(two) == "memit list"  # first of several parallel calls
    assert E.lenient_command(native_call("run", {"command": "memit list"})) == "memit list"  # wrongly named function
    assert E.lenient_command(native_call("memit", {"args": "find tea"})) == "memit find tea"
    assert E.lenient_command(native_call("bash", {"args": "memit find tea"})) == "memit find tea"
    assert E.lenient_command(native_call("memit", {"command": "find tea"})) == "memit find tea"
    assert E.lenient_command(native_call("run", {"args": "find tea"})) is None  # no tool named anywhere
    assert E.lenient_command(renderers.Message(role="assistant", content="dateit now --tz Tokyo")) == "dateit now --tz Tokyo"
    assert E.lenient_command(renderers.Message(role="assistant", content="  memit list\n")) == "memit list"
    for text in ("I would run memit list", "memit list\nthen memit stats", "", "It is noon."):
        assert E.lenient_command(renderers.Message(role="assistant", content=text)) is None
    assert E.lenient_command(renderers.Message(role="assistant", content="x", unparsed_tool_calls=[{"raw": "memit list"}])) is None


def test_lenient_score_is_reported_beside_the_strict_one() -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    parallel = lenient_episode(t, renderers.Message(role="assistant", content="", tool_calls=[
        *native_call("bash", {"command": "dateit now --tz Tokyo"})["tool_calls"], *native_call("bash", {"command": "dateit now"}, "n2")["tool_calls"]]))
    text_only = lenient_episode(t, renderers.Message(role="assistant", content="dateit now --tz Tokyo"))
    wrong = lenient_episode(t, native_call("run", {"command": "dateit now --tz Paris"}))
    nothing = lenient_episode(t, renderers.Message(role="assistant", content="It is noon."))
    for ep in (parallel, text_only):
        s = E.score(ep)
        assert s["first_command_right"] == 0 and s["first_command_right_lenient"] == 1
    for ep in (wrong, nothing):
        assert E.score(ep)["first_command_right_lenient"] == 0
    summary = E.summarize([parallel, text_only, wrong, nothing])
    assert summary["first_command_right"]["k"] == 0 and summary["first_command_right_lenient"]["k"] == 2
    assert summary["first_command_right_lenient"]["n"] == 4
    plain = E.Episode(t, "adapter", commands=["dateit now --tz Tokyo"], kinds=["call", "final"], answered=True)  # no lenient data: same as strict
    assert E.score(plain)["first_command_right_lenient"] == 1 == E.score(plain)["first_command_right"]
    assert E.first_command_scores([parallel, wrong], lenient=True) == [1.0, 0.0] and E.first_command_scores([parallel, wrong]) == [0.0, 0.0]


def test_parallel_first_turn_is_logged_and_scored_leniently(tmp_path) -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    conv = P.arm_messages(t.request, "manual", RENDERER)
    start = len(conv)
    both = renderers.Message(role="assistant", content="", tool_calls=[
        *native_call("bash", {"command": "dateit now --tz Tokyo"})["tool_calls"], *native_call("bash", {"command": "dateit now"}, "n2")["tool_calls"]])
    conv += [both]
    ep = asyncio.run(E.run_episode(t, "manual", Replay(conv, [start]), RENDERER, 0.0, 512))
    assert ep.kinds == ["parallel"] and ep.commands == [] and ep.lenient_command == "dateit now --tz Tokyo"
    assert E.score(ep)["first_command_right"] == 0 and E.score(ep)["first_command_right_lenient"] == 1
    assert E.episode_row(ep)["first_call_lenient"] == "dateit now --tz Tokyo"


# ---- evaluator options --------------------------------------------------------------------------------------------------------------


def test_max_prompt_tokens_is_an_option_and_ends_the_episode() -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    ep = asyncio.run(E.run_episode(t, "manual", Replay([], []), RENDERER, 0.0, 512, max_prompt_tokens=100))
    assert ep.end == "prompt_over_limit" and ep.kinds == []
    assert E.MAX_PROMPT_TOKENS == 8192 and "2,000" not in Path(E.__file__).read_text().split("MAX_PROMPT_TOKENS =")[1].split("\n")[0]
    with pytest.raises(SystemExit):
        E.main(["--dry-run", "--max-prompt-tokens", "many"])


def test_dry_run_lists_all_four_arms_and_the_hint(capsys) -> None:
    E.main(["--dry-run", "--answer-hint", "--max-prompt-tokens", "2000"])
    out = json.loads(capsys.readouterr().out)
    assert set(out["prompt_tokens"]) == {"adapter", "manual", "bare", "native"}
    assert out["answer_hint_arms"] == ["manual", "native"] and out["max_prompt_tokens"] == 2000
    assert set(out["arms_over_the_limit"]) <= {"manual", "native"}
    E.main(["--dry-run"])
    plain = json.loads(capsys.readouterr().out)
    assert plain["answer_hint_arms"] == [] and plain["max_prompt_tokens"] == 8192
    assert plain["prompt_tokens"]["adapter"] == plain["prompt_tokens"]["bare"] < out["prompt_tokens"]["manual"]
    assert out["prompt_tokens"]["manual"] > plain["prompt_tokens"]["manual"]  # the hint adds a line


def test_the_default_arms_stay_the_round_one_three_and_the_adapter_path_is_optional(capsys) -> None:
    assert P.DEFAULT_ARMS == ("adapter", "manual", "bare")
    with pytest.raises(SystemExit):
        E.main(["--data-path", "x", "--arms", "adapter,manual"])  # the adapter arm needs --model-path
    with pytest.raises(SystemExit):
        E.main(["--data-path", "x", "--arms", "manual,stock"])
    ns = {}

    async def fake_run(args):
        ns["args"] = args

    import eval

    orig = eval.run
    eval.run = fake_run
    try:
        E.main(["--data-path", "x", "--arms", "manual,native,bare", "--adapter-label", "r2", "--answer-hint"])
    finally:
        eval.run = orig
    assert ns["args"].model_path is None and ns["args"].adapter_label == "r2" and ns["args"].answer_hint and ns["args"].max_prompt_tokens == 8192


def test_adapter_logs_are_named_by_label(tmp_path) -> None:
    t = Task("t", "what is a leap year?", reference=[])

    class Final:
        async def sample(self, *, prompt, **kw):
            full, _ = RENDERER.build_supervised_example([*P.arm_messages(t.request, "adapter", RENDERER), renderers.Message(role="assistant", content="A year with 366 days.")], effort=0.0)
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[prompt.length :])])

    for label in ("r1", "r2", ""):
        asyncio.run(E.ToolsEvaluator([t], "adapter", log_path=str(tmp_path), prefix="x", label=label)(Final()))
    names = sorted(p.name for p in tmp_path.glob("*.jsonl"))
    assert len(names) == 3 and sum("-adapter-r1-" in n for n in names) == 1 and sum("-adapter-r2-" in n for n in names) == 1
    assert sum(re.fullmatch(r"x-adapter-[0-9a-f]{8}\.jsonl", n) is not None for n in names) == 1  # no label: round one's name


# ---- training on round one plus the supplement ----------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_data(v1, supp, tmp_path_factory) -> Path:
    real = tmp_path_factory.mktemp("real")
    for src in (v1, supp[0]):
        for f in src.iterdir():
            shutil.copy(f, real / f.name)
    for name in ("manifest.json", "manifest2.json"):
        m = json.loads((real / name).read_text())
        m["placeholder_answers"] = False
        (real / name).write_text(json.dumps(m))
    return real


def test_trainer_estimates_round_one_plus_supplement(real_data, monkeypatch) -> None:
    monkeypatch.setattr(train, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda u: 0.001 * (u.trained or 0) + 0.0001 * (u.prefill_uncached or 0) + 0.002 * (u.sampled or 0)))
    base = train.preflight(train.CLIConfig(data_path=str(real_data)))
    both = train.preflight(train.CLIConfig(data_path=str(real_data), extra_train=str(real_data / "train2.jsonl"), extra_valid=str(real_data / "valid2.jsonl")))
    assert both["rows"]["train"] == base["rows"]["train"] + SMALL["train"] and both["rows"]["valid"] == base["rows"]["valid"] + SMALL["valid"]
    assert both["supplement_tokens"]["train"] > 0 and both["trained_tokens"] == base["trained_tokens"] + both["supplement_tokens"]["train"]
    assert both["training_estimate_usd"] > base["training_estimate_usd"] and both["steps"] > base["steps"]
    assert base["supplement_tokens"] == {}


def test_trainer_refuses_placeholder_or_overlapping_supplements(real_data, supp, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(train, "fetch_model_pricing", lambda name: None)
    bad = tmp_path / "bad"
    shutil.copytree(real_data, bad)
    m = json.loads((bad / "manifest2.json").read_text())
    m["placeholder_answers"] = True
    (bad / "manifest2.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="placeholder"):
        train.preflight(train.CLIConfig(data_path=str(bad), extra_train=str(bad / "train2.jsonl")))
    with pytest.raises(ValueError, match="extra_train"):
        train.preflight(train.CLIConfig(data_path=str(real_data), extra_valid=str(real_data / "valid2.jsonl")))
    clash = tmp_path / "clash"
    shutil.copytree(real_data, clash)
    (clash / "train2.jsonl").write_text((clash / "train.jsonl").read_text().replace('"id":"train-', '"id":"train2-'))
    with pytest.raises(ValueError, match="shares a request"):
        train.preflight(train.CLIConfig(data_path=str(clash), extra_train=str(clash / "train2.jsonl")))


def test_trainer_config_uses_both_files_and_both_validations(real_data) -> None:
    cfg = train.CLIConfig(data_path=str(real_data), extra_train=str(real_data / "train2.jsonl"), extra_valid=str(real_data / "valid2.jsonl"))
    built = train.build_config(cfg, str(real_data / "log"))
    assert isinstance(built.dataset_builder, train.CombinedDatasetBuilder)
    assert [b.data_file.rsplit("/", 1)[1] for b in built.evaluator_builders] == ["valid.tasks.jsonl", "valid2.jsonl"]
    train_ds, valid_ds = built.dataset_builder()
    solo, _ = train.build_config(train.CLIConfig(data_path=str(real_data)), str(real_data / "log")).dataset_builder()
    assert len(train_ds) >= len(solo) and len(valid_ds) > 0
    assert type(train.build_config(train.CLIConfig(data_path=str(real_data)), "x").dataset_builder).__name__ == "ToolsDatasetBuilder"
