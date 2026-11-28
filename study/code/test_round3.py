"""Round three: the faithfulness check, supplement three, the answer repair, the evaluator's new scores, training on several files."""

import asyncio
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

import eval as E
from callsig import split_call
import faithful as F
import nocall3
import overlap
import prepare
import prompts as P
import supplement3 as S3
import tasks as T
import tools
import train
import world as W
from data import Task, load_samples
from test_eval import RENDERER
from tinker_cookbook import renderers

SMALL = {"train": 120, "valid": 20, "test": 20}

SEARCH = (
    "1. Dovetail Gazette Opens New Harbour Archive - Dovetail Gazette - https://dovetailgazette.example/news/opens-new-harbour-archive\n"
    "   The archive holds three thousand maps of the old harbour.\n"
    "2. Why Tides Matter to Small Boats - Saltmarsh Bulletin - https://saltmarshbulletin.example/a/why-tides-matter-to-small-boats\n"
    "   A short guide for newcomers."
)


# ---- the faithfulness check ------------------------------------------------------------------------------------------------


def test_answers_that_name_the_output_pass() -> None:
    assert F.answer_reports_output(SEARCH, "The top hit is Dovetail Gazette Opens New Harbour Archive, at dovetailgazette.example.")
    assert F.answer_reports_output(SEARCH, "Two results: the harbour archive story and a guide on why tides matter to small boats.")
    assert F.answer_reports_output(SEARCH, "See https://saltmarshbulletin.example/a/why-tides-matter-to-small-boats for tides.")
    assert F.answer_reports_output("2026-11-26 09:00 AKST (UTC-09:00, Thursday)\nzone: America/Anchorage", "It is 09:00 in Anchorage.")  # a number string
    assert F.answer_reports_output("saved 4", "Saved it as note 4.")  # a short output is reported in many forms


def test_answers_that_ignore_or_dismiss_the_output_fail() -> None:
    assert not F.answer_reports_output(SEARCH, "A tidal bore is a wave that travels up a river against the current.")  # names nothing
    for dismissal in ("No reliable sources were found.", "The results look like placeholder pages.", "These are fictional articles, I cannot verify them.",
                      "The pages are synthetic and not real.", "The sources seem unreliable, but tides come twice a day."):
        assert not F.answer_reports_output(SEARCH, f"{dismissal} Dovetail Gazette Opens New Harbour Archive."), dismissal
    assert not F.answer_reports_output(SEARCH, "Nothing found for that query.")  # says nothing found when the output has results
    assert not F.answer_reports_output(SEARCH, "I found no matches in the Dovetail Gazette Opens New Harbour Archive.")


def test_a_failed_call_or_no_results_passes_unless_the_answer_claims_results() -> None:
    nothing = "no results\n[exit 3]"
    assert F.answer_reports_output(nothing, "Nothing came up for that.") and F.answer_reports_output(nothing, "No results; try other words.")
    assert not F.answer_reports_output(nothing, "Here are the results: https://made-up.example/a")
    assert not F.answer_reports_output(nothing, "Top 3 results: tides, boats, maps.")
    err = "Error: https://missing.example/gone answered HTTP 404. The page is gone.\n[exit 1]"
    assert F.answer_reports_output(err, "The page is gone: https://missing.example/gone returned 404.")  # repeating the address is not a claim
    assert F.answer_reports_output("(no output)", "It printed nothing.")
    assert F.answer_reports_output("[]\nNote: output cut", "No results came back.")
    assert not F.answer_reports_output(err, "Sure, here is the page: https://other.example/page")


def test_a_manual_that_lists_no_results_is_not_a_dismissal() -> None:
    manual = "memit find QUERY  search notes, best match first\nexit codes: 0 ok, 1 failed (no such note), 2 bad call, 3 no results\n" + "words " * 20
    assert F.answer_reports_output(manual, "memit find searches notes; exit 3 means no results.")


def test_the_check_on_the_real_caches_is_conservative_and_named_by_tool() -> None:
    data = Path.home() / "tinker-runs" / "trained_tools_real" / "data"
    if not (data / "train.jsonl").exists():
        pytest.skip("round one's data is not on this machine")
    report = prepare.find_failing(data, ("valid", "valid2"))
    checked = {n: r["checked"] for n, r in report.items()}
    failing = {n: len(r["failing"]) for n, r in report.items()}
    assert checked["valid"] > 300 and checked["valid2"] > 100
    assert failing["valid"] / checked["valid"] < 0.25 and failing["valid2"] / checked["valid2"] < 0.10  # prefers passing a fine answer
    by_tool = Counter(report["valid"]["by_tool"])
    assert by_tool["web_search"] == max(by_tool.values())  # the search answers are the ones that ignore results
    assert by_tool["dateit"] <= by_tool["web_search"] / 5


# ---- supplement three ---------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def full_plans() -> dict[str, list[T.Plan]]:
    return {split: S3.Supp3Generator(split, seed, set(), None, n).plans() for split, (n, seed) in S3.SPLITS3.items()}


def test_supplement_three_meets_every_coverage_requirement(full_plans) -> None:
    train_plans = full_plans["train"]
    counts = S3.coverage(train_plans)
    short = {S3.key_label(k): counts[k] for k in S3.goals() if counts[k] < S3.requirement(k)}
    assert not short, short
    ideas = [k for k in S3.goals() if k[0] == "idea"]
    assert len(ideas) == 20 and all(counts[k] >= 30 for k in ideas)
    assert {(k[1]) for k in ideas} == {"count", "cap", "subject", "links", "search", "skip"}
    helps = [k for k in S3.goals() if k[0] == "help"]
    assert len(helps) == 5 + 10 + 8 and all(counts[k] >= 10 for k in helps)
    assert counts[("quoted",)] >= 80 and counts[("compound",)] >= 60
    assert all(counts[("unit", u)] >= 10 for u in S3.UNITS)
    assert all(counts[("tz", s)] >= 10 for s in S3.TZ_SUBS)
    for target in S3.HELP_TARGETS:  # both spellings are used for every target
        assert counts[("helpspell", *target, "-h")] >= 3 and counts[("helpspell", *target, "--help")] >= 3, target
    table = S3.coverage_table(train_plans)
    assert "below" not in table and "count / fetch_trending" in table and "help: dateit zones" in table and "compound duration" in table


def test_every_tool_that_has_an_idea_is_asked_it_in_the_same_words(full_plans) -> None:
    by_idea: dict[tuple[str, str], list[str]] = {}
    for p in full_plans["train"]:
        if p.intent.startswith("s3.idea."):
            _, _, ideas, tool = p.intent.split(".")
            for idea in ideas.split("+"):
                by_idea.setdefault((idea, tool), []).append(p.request)
    for idea, per_tool in S3.IDEAS.items():
        assert len(per_tool) >= 2
        for tool in per_tool:
            assert len(by_idea[(idea, tool)]) >= 30
    # the spelling is the tool's own: a count is -n for fetch_trending and web_search, --limit/-n/--count for zones, --limit/-n for notes
    flags = {tool: Counter() for tool in tools.TOOLS}
    for p in full_plans["train"]:
        if p.intent.startswith("s3.idea.count"):
            tool = p.intent.split(".")[3]
            flags[tool].update(t for t in W.parse(p.reference[0]) if t in ("-n", "--n", "--limit", "--count"))
    assert set(flags["fetch_trending"]) <= {"-n", "--n"} and set(flags["web_search"]) <= {"-n", "--n"}
    assert set(flags["memit"]) <= {"-n", "--limit"} and set(flags["dateit"]) <= {"-n", "--limit", "--count"} and len(flags["dateit"]) >= 2
    assert not any("--limit" in c for c in (flags["fetch_trending"], flags["web_search"]))


def test_quoted_values_and_compound_durations_in_the_reference_calls(full_plans) -> None:
    quoted = [p for p in full_plans["train"] if p.reference and any(" " in a for a in W.parse(p.reference[0])[1:])]
    assert len(quoted) >= 80
    for p in quoted:
        assert W.parse(p.reference[0])  # parses: quoting is balanced
    durations = [split_call(p.reference[0])[2][1] for p in full_plans["train"] if p.reference and p.reference[0].startswith("dateit add ") and not re.search(r" (-h|--help)$", p.reference[0])]
    compound = [d for d in durations if len(re.findall(r"\d+(?:bd|min|y|m|w|d|h)", d)) >= 2]
    assert len(compound) >= 60 and all(" " not in d for d in durations)
    units = {u for d in durations for u in re.findall(r"\d+(bd|min|y|m|w|d|h)", d)}
    assert units == set(S3.UNITS)
    assert any("bd" in d and "h" in d for d in compound)  # business days next to hours, as the manual allows


def test_half_of_every_split_needs_no_call_in_many_kinds(full_plans) -> None:
    for split, plans in full_plans.items():
        assert sum(not p.reference for p in plans) == len(plans) // 2, split
    kinds = Counter(p.intent.removeprefix("s3.nocall.") for p in full_plans["train"] if not p.reference)
    for k in ("creative", "wordsfor", "grammar", "knowledge", "opinion", "advice", "math"):
        assert kinds[k] >= 20, (k, kinds)
    assert {f"cant.{k}" for k in nocall3.CANT} <= set(kinds) and all(kinds[f"cant.{k}"] >= 10 for k in nocall3.CANT)
    cant = [p for p in full_plans["train"] if p.intent.startswith("s3.nocall.cant")]
    assert all(p.answer and len(p.answer) < 260 and not p.reference for p in cant)  # a brief "I can't" with no call
    assert all(re.fullmatch(r"(It is )?-?[\d.]+\.", p.answer) for p in full_plans["train"] if p.intent.endswith(".math"))
    creative = " ".join(p.request.lower() for p in full_plans["train"] if p.intent.endswith(("creative", "wordsfor")))
    for word in ("card", "note", "reminder"):
        assert word in creative
    files = [p for p in cant if p.intent.endswith("file")]
    assert files and all(any(m in p.request for m in nocall3.PATHS) for p in files)  # a local path is never read as a page


def test_no_call_requests_are_never_a_note_to_save_or_a_page_to_read(full_plans) -> None:
    for p in full_plans["train"]:
        if not p.reference:
            assert not re.search(r"https?://", p.request), p.request


def test_test_three_wordings_were_not_seen_in_training(full_plans) -> None:
    from supplement import held_out, usable

    for name, items in S3.LISTS.items():
        tr, te = set(usable(items, f"s3.{name}", "train")), set(usable(items, f"s3.{name}", "test"))
        assert te and not tr & te and len(te) >= len(items) // 4, name
    for key, templates in (("creative", nocall3.CREATIVE), ("grammar", nocall3.GRAMMAR), ("knowledge", nocall3.KNOWLEDGE), ("opinion", nocall3.OPINION)):
        tr, te = set(usable(templates, f"s3.{key}", "train")), set(usable(templates, f"s3.{key}", "test"))
        assert te and not tr & te and len(te) >= len(templates) // 4
    assert len(held_out(S3.CARRIERS3, "carriers")) >= 3
    import random

    seen = {nocall3.draw(random.Random(i), "test")[0] for i in range(300)}
    assert {"creative", "math"} <= seen


# ---- building the set ----------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def earlier(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("earlier")
    prepare.build(path, placeholders=True, sizes={"train": 60, "valid": 12, "test": 12}, workers=8)
    prepare.build_supplement(path, placeholders=True, sizes={"train": 80, "valid": 12, "test": 12}, workers=8, v1_dir=path)
    return path


@pytest.fixture(scope="module")
def supp3(earlier, tmp_path_factory) -> tuple[Path, dict]:
    out = tmp_path_factory.mktemp("supp3")
    return out, prepare.build_supplement3(out, placeholders=True, sizes=SMALL, workers=8, v1_dir=earlier)


def test_supplement_three_runs_in_the_world_with_no_reference_failures(supp3) -> None:
    out, m = supp3
    assert m["reference_commands_exiting_2"] == 0 and m["counts"] == SMALL and set(m["first_reference_exit_codes"]) == {0}
    for split in SMALL:
        samples = load_samples(out / f"{split}3.jsonl")
        assert len(samples) == SMALL[split] and all(s.id.startswith(f"{split}3-") for s in samples)
        assert (out / f"{split}3.tasks.jsonl").exists()
    assert m["no_call_share"]["train"] == 0.5 and "answers_nudged" not in m  # nothing sampled


def test_supplement_three_keeps_clear_of_every_earlier_request_and_all_blind_files(earlier, supp3, tmp_path) -> None:
    out, _ = supp3
    old = prepare.earlier_requests(earlier, [])
    assert len(old) > 150  # round one and round two both
    mine = [json.loads(line)["request"] for s in SMALL for line in (out / f"{s}3.tasks.jsonl").read_text().splitlines()]
    assert not set(mine) & set(old) and len(set(mine)) == len(mine)
    assert not any(overlap.Blocker(old, ignore_urls=True)(r) for r in mine)
    victims = [r for r in mine if r.count(" ") > 8][:12]
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text("".join(json.dumps({"request": r}) + "\n" for r in victims[:6]))
    b.write_text("".join(json.dumps({"request": r}) + "\n" for r in victims[6:]))
    again = tmp_path / "again"
    prepare.build_supplement3(again, placeholders=True, sizes=SMALL, workers=8, v1_dir=earlier, blind=[a, b])
    after = [json.loads(line)["request"] for s in SMALL for line in (again / f"{s}3.tasks.jsonl").read_text().splitlines()]
    blocker = overlap.Blocker(victims)
    assert not any(blocker(r) for r in after)


def test_supplement_three_is_byte_identical_on_a_second_run(earlier, supp3, tmp_path) -> None:
    out, _ = supp3
    prepare.build_supplement3(tmp_path, placeholders=True, sizes=SMALL, workers=3, v1_dir=earlier)
    for name in ("train3.jsonl", "valid3.jsonl", "test3.jsonl", "train3.tasks.jsonl", "valid3.tasks.jsonl", "test3.tasks.jsonl"):
        assert (out / name).read_bytes() == (tmp_path / name).read_bytes(), name


def test_round_two_is_unchanged_by_round_three_code(earlier, tmp_path) -> None:
    again = tmp_path / "again"
    prepare.build_supplement(again, placeholders=True, sizes={"train": 80, "valid": 12, "test": 12}, workers=4, v1_dir=earlier)
    for name in ("train2.jsonl", "valid2.jsonl", "test2.jsonl", "train2.tasks.jsonl"):
        assert (earlier / name).read_bytes() == (again / name).read_bytes(), name


def test_supplement_three_dry_run_prints_the_counts(earlier) -> None:
    text = prepare.dry_run_supplement3({"train": 90, "valid": 10, "test": 10}, None, earlier)
    assert "no call at all: 55 of 110" in text and "count / fetch_trending" in text and "help: memit find" in text and "token estimate" in text


# ---- sampling with the evaluation instruction, and the check at sampling time ------------------------------------------------------


def fake_client(monkeypatch, replies: list[str]):
    import tinker
    import tinker_cookbook.utils.cost_estimation as ce
    from data import generation_prompt

    probe = [renderers.Message(role="system", content="s"), renderers.Message(role="user", content="u")]
    probe_len = generation_prompt(RENDERER, probe, 0.0).length
    prompts: list[str] = []
    queue = list(replies)

    class Client:
        async def sample(self, *, prompt, num_samples, sampling_params):
            prompts.append(RENDERER.tokenizer.decode(prompt.to_ints()))
            text = queue.pop(0) if queue else replies[-1]
            full, _ = RENDERER.build_supervised_example([*probe, renderers.Message(role="assistant", content=text)], effort=0.0)
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[probe_len:])])

    class Service:
        async def create_sampling_client(self, **kwargs):
            return Client()

    monkeypatch.setattr(tinker, "ServiceClient", Service)
    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda usage: 0.01))
    monkeypatch.setenv("TINKER_API_KEY", "not-a-real-key")
    return prompts


def search_row() -> prepare.Realized:
    plan = T.Plan(intent="x", kind="single", tool="web_search", flags=(), request="search the web for harbour archive", family="f", setup=[],
                  reference=["web_search harbour archive"], group="")
    row = prepare.realize(plan)
    assert not row.failure and len(row.slots) == 1
    return row


def test_sampling_prompt_carries_the_evaluation_instruction_but_the_stored_conversation_does_not(tmp_path, monkeypatch) -> None:
    row = search_row()
    url = re.search(r"https://\S+", row.messages[-2]["content"]).group(0)
    prompts = fake_client(monkeypatch, [f"The first result is {url}."])
    left, _ = asyncio.run(prepare.sample_answers([row], tmp_path / "a3.jsonl", 1.0, eval_system=True))
    assert not left and P.INSTRUCTION in prompts[0] and "test fixture; report them as given" in prompts[0]
    assert row.messages[0]["content"] == P.SYSTEM and "fixture" not in P.SYSTEM  # the stored system prompt is the short one
    plain = fake_client(monkeypatch, [f"The first result is {url}."])
    asyncio.run(prepare.sample_answers([search_row()], tmp_path / "b3.jsonl", 1.0))
    assert "test fixture; report them as given" not in plain[0]  # round one and two sampled without it


def test_an_answer_that_fails_the_check_is_a_failed_try(tmp_path, monkeypatch) -> None:
    row = search_row()
    url = re.search(r"https://\S+", row.messages[-2]["content"]).group(0)
    prompts = fake_client(monkeypatch, ["No reliable sources surfaced; these look like placeholder pages.", "Tides come twice a day.", f"Top result: {url}"])
    left, counts = asyncio.run(prepare.sample_answers([row], tmp_path / "c3.jsonl", 1.0, eval_system=True, check=prepare.answer_check))
    assert not left and len(prompts) == 3 and row.messages[row.slots[0]]["content"] == f"Top result: {url}"
    assert counts["answers_nudged"] == 0
    always_bad = fake_client(monkeypatch, ["The results are unreliable."])
    left, counts = asyncio.run(prepare.sample_answers([search_row()], tmp_path / "d3.jsonl", 1.0, eval_system=True, check=prepare.answer_check))
    assert len(left) == 1 and counts["answers_left_out"] == 1 and len(always_bad) == 6  # six tries, then left out


# ---- repairing answers ------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_like(earlier, tmp_path_factory) -> Path:
    """Round one and two as a trainer would see them: not placeholders, with answers that ignore the results."""
    data = tmp_path_factory.mktemp("real_like")
    for f in earlier.iterdir():
        shutil.copy(f, data / f.name)
    for name in ("manifest.json", "manifest2.json"):
        m = json.loads((data / name).read_text())
        m["placeholder_answers"] = False
        (data / name).write_text(json.dumps(m))
    return data


def test_repair_finds_and_counts_failing_answers_by_tool(real_like) -> None:
    report = prepare.find_failing(real_like)
    assert set(report) == set(prepare.REPAIR_FILES)
    total = sum(len(r["failing"]) for r in report.values())
    assert total > 20 and all(r["checked"] > 0 for r in report.values())
    assert set().union(*[set(r["by_tool"]) for r in report.values()]) >= {"web_search", "fetch_trending"}
    text = prepare.repair_answers(real_like, dry_run=True)
    assert "failing" in text and "five failing answers" in text and text.count("answer:") == 5 and "resampling bound" in text and "--price" in text
    assert not list(real_like.glob("*.r3.*"))  # a dry run writes nothing


def test_repair_resamples_checks_and_never_touches_the_originals(real_like, monkeypatch) -> None:
    import tinker
    import tinker_cookbook.utils.cost_estimation as ce

    before = {f.name: f.read_bytes() for f in real_like.glob("*.jsonl")}
    seen: list[str] = []

    class Client:
        async def sample(self, *, prompt, num_samples, sampling_params):
            text = RENDERER.tokenizer.decode(prompt.to_ints())
            seen.append(text)
            urls = re.findall(r"https?://[^\s\"'<>)\]]+", text.rsplit("<|message_tool", 1)[-1]) or re.findall(r"https?://[^\s\"'<>)\]]+", text)
            reply = f"The first result is {urls[-1]}." if urls else "It printed what you see."
            probe = [renderers.Message(role="system", content="s"), renderers.Message(role="user", content="u")]
            from data import generation_prompt

            p0 = generation_prompt(RENDERER, probe, 0.0)
            full, _ = RENDERER.build_supervised_example([*probe, renderers.Message(role="assistant", content=reply)], effort=0.0)
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[p0.length :])])

    class Service:
        async def create_sampling_client(self, **kwargs):
            return Client()

    monkeypatch.setattr(tinker, "ServiceClient", Service)
    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda usage: 0.01))
    monkeypatch.setenv("TINKER_API_KEY", "not-a-real-key")
    manifest = prepare.repair_answers(real_like, answers=real_like / "answers-r3.jsonl")
    assert before == {f.name: f.read_bytes() for f in real_like.glob("*.jsonl") if not f.name.endswith(".r3.jsonl") and f.name in before}
    t = manifest["totals"]
    assert t["failing"] > 20 and t["repaired"] + t["still_failing_left_as_they_were"] == t["failing"] and t["repaired"] > 0
    assert all(P.INSTRUCTION in s for s in seen)  # the evaluation instruction was in every sampling prompt
    for name in prepare.REPAIR_FILES:
        repaired = real_like / f"{name}.r3.jsonl"
        assert repaired.exists() and (real_like / f"{name}.r3.tasks.jsonl").exists()
        rows = load_samples(repaired)  # still valid conversations, answers consistent
        assert len(rows) == len(load_samples(real_like / f"{name}.jsonl"))
    new = prepare.find_failing(real_like, ("train.r3", "valid.r3"))
    old = prepare.find_failing(real_like, ("train", "valid"))
    assert sum(len(r["failing"]) for r in new.values()) < sum(len(r["failing"]) for r in old.values())
    assert json.loads((real_like / "manifest.r3.json").read_text())["files"]["train.r3.jsonl"]["checked"] > 0


def test_repair_refuses_placeholder_data(earlier) -> None:
    with pytest.raises(SystemExit, match="placeholder"):
        prepare.repair_answers(earlier, dry_run=True)


# ---- the evaluator --------------------------------------------------------------------------------------------------------------------


def call_msg(name: str, args: object, call_id: str = "c1") -> renderers.Message:
    body = renderers.ToolCall.FunctionBody(name=name, arguments=json.dumps(args))
    return renderers.Message(role="assistant", content="", tool_calls=[renderers.ToolCall(id=call_id, function=body)])


@pytest.mark.parametrize(
    "name,args,expected",
    [
        ("web_search", {"query": "rust async", "n": 3}, "web_search 'rust async' -n 3"),
        ("web_search", {"q": "rust async", "max_results": 4, "urls_only": True}, "web_search 'rust async' -n 4 --urls-only"),
        ("fetch_trending", {"topic": "space", "count": 2, "hours": 24, "json": True}, "fetch_trending space -n 2 --hours 24 --json"),
        ("fetch_trending", {"topics": ["space", "pickup truck"], "limit": 3}, "fetch_trending space 'pickup truck' -n 3"),
        ("readit", {"url": "https://a.example/x", "max_chars": 800, "offset": 100}, "readit https://a.example/x --max-chars 800 --offset 100"),
        ("readit", {"url": "https://a.example/x", "pattern": "Oak Hill"}, "readit https://a.example/x --grep 'Oak Hill'"),
        ("dateit", {"subcommand": "now", "tz": "Tokyo", "json": True}, "dateit now --tz Tokyo --json"),
        ("dateit", {"sub": "zones", "query": "new york", "limit": 3}, "dateit zones 'new york' --limit 3"),
        ("memit", {"action": "find", "query": "tea", "limit": 2}, "memit find tea --limit 2"),
        ("memit", {"subcommand": "add", "text": "buy tea", "json": True}, "memit add 'buy tea' --json"),
    ],
)
def test_lenient_reads_named_values_for_a_function_named_after_a_tool(name, args, expected) -> None:
    assert E.lenient_command(call_msg(name, args)) == expected


@pytest.mark.parametrize(
    "name,args,expected",
    [
        ("memit", {"raw": "memit list"}, "memit list"),
        ("memit", {"cmd": "list"}, "memit list"),
        ("bash", {"cmd": "memit list --limit 2"}, "memit list --limit 2"),
        ("dateit", {"input": "now --tz Tokyo"}, "dateit now --tz Tokyo"),
        ("bash", {"input": {"command": "dateit now"}}, "dateit now"),
        ("dateit", {"args": {"command": "dateit now --tz UTC"}}, "dateit now --tz UTC"),
        ("memit", {"command": {"raw": "memit stats"}}, "memit stats"),
        ("bash", {"command": ["memit", "list", "--json"]}, "memit list --json"),
        ("readit", {"args": {"args": "https://a.example/x --links"}}, "readit https://a.example/x --links"),
    ],
)
def test_lenient_reads_a_command_nested_one_level_or_under_other_names(name, args, expected) -> None:
    assert E.lenient_command(call_msg(name, args)) == expected


def test_lenient_does_not_invent_what_is_not_there() -> None:
    assert E.lenient_command(call_msg("run", {"query": "rust"})) is None  # no tool is named anywhere
    assert E.lenient_command(call_msg("memit", {})) is None and E.lenient_command(call_msg("memit", {"unknown": 1})) is None
    assert E.lenient_command(call_msg("bash", {"command": {"a": {"command": "memit list"}}})) is None  # two levels down
    assert E.lenient_command(call_msg("memit", {"n": 3})) is not None and E.lenient_command(call_msg("readit", {"n": 3})) is None
    # the strict score is untouched by all of this
    assert E.parse_turn(call_msg("web_search", {"query": "x"}), True) == ("invalid", None)
    assert E.parse_turn(call_msg("web_search", {"query": "x"}), True, arm="native") == ("invalid", None)
    assert E.parse_turn(call_msg("web_search", {"args": "x"}), True, arm="native") == ("call", "web_search x")


def episode(task: Task, commands: list[str], answer: str, outputs: list[str]) -> E.Episode:
    msgs: list = [renderers.Message(role="user", content=task.request)]
    for c, o in zip(commands, outputs):
        msgs += [call_msg("bash", {"command": c}), renderers.Message(role="tool", name="bash", tool_call_id="c1", content=o)]
    msgs.append(renderers.Message(role="assistant", content=answer))
    return E.Episode(task, "adapter", commands=commands, kinds=["call"] * len(commands) + ["final"], answered=True, final_answer=answer, messages=msgs)


def test_answer_reports_output_is_scored_over_episodes_with_a_successful_result() -> None:
    t = Task("t", "search for harbour archive", reference=["web_search harbour archive"])
    good = episode(t, ["web_search harbour archive"], "Top: Dovetail Gazette Opens New Harbour Archive.", [SEARCH])
    bad = episode(t, ["web_search harbour archive"], "No reliable sources surfaced.", [SEARCH])
    failed = episode(t, ["web_search harbour archive"], "Nothing came up.", ["no results\n[exit 3]"])
    none = E.Episode(Task("n", "hi"), "adapter", kinds=["final"], answered=True, final_answer="Hello.")
    s = {k: E.score(e) for k, e in dict(good=good, bad=bad, failed=failed, none=none).items()}
    assert s["good"]["answer_checkable"] == 1 and s["good"]["answer_reports_output"] == 1
    assert s["bad"]["answer_checkable"] == 1 and s["bad"]["answer_reports_output"] == 0
    assert s["failed"]["answer_checkable"] == 0 and s["none"]["answer_checkable"] == 0
    summary = E.summarize([good, bad, failed, none])
    assert (summary["answer_reports_output"]["k"], summary["answer_reports_output"]["n"]) == (1, 2)


def test_wrote_unasked_counts_a_note_written_where_none_was_needed() -> None:
    no_call = Task("n", "tell me a joke about calendars")
    for command, expected in (("memit add 'a joke' --tag jokes", 1), ("memit remember 'x'", 1), ("memit update 1 'x'", 1), ("memit rm 2", 1), ("memit delete 2", 1),
                              ("memit find jokes", 0), ("memit list", 0), ("dateit now", 0), ("memit show 1", 0)):
        e = episode(no_call, [command], "Why did the calendar...", ["saved 1"])
        assert E.score(e)["wrote_unasked"] == expected, command
    needed = Task("m", "save a note: buy tea", reference=["memit add 'buy tea'"])
    assert E.score(episode(needed, ["memit add 'buy tea'"], "Saved.", ["saved 1"]))["wrote_unasked"] == 0  # asked for
    both = [episode(no_call, ["memit add x"], "ok", ["saved 1"]), episode(no_call, [], "A joke.", []), episode(needed, ["memit add 'buy tea'"], "Saved.", ["saved 1"])]
    s = E.summarize(both)["wrote_unasked"]
    assert (s["k"], s["n"]) == (1, 2)


def test_old_logs_still_score_the_same_by_default() -> None:
    t = Task("t", "what time is it in Tokyo?", reference=["dateit now --tz Tokyo"])
    ep = E.Episode(t, "adapter", commands=["dateit now --tz Tokyo"], kinds=["call", "final"], answered=True, final_answer="03:00.")
    s = E.score(ep)
    assert s["first_command_right"] == 1 and s["first_command_right_lenient"] == 1 and s["wrote_unasked"] == 0 and s["answer_checkable"] == 0
    assert P.DEFAULT_ARMS == ("adapter", "manual", "bare")


def test_the_manual_arm_can_run_twice_into_different_logs_with_and_without_the_hint(tmp_path) -> None:
    t = Task("t", "what is a leap year?", reference=[])

    def client(hint: bool):
        class Final:
            async def sample(self, *, prompt, **kw):
                full, _ = RENDERER.build_supervised_example([*P.arm_messages(t.request, "manual", RENDERER, hint), renderers.Message(role="assistant", content="A year with 366 days.")], effort=0.0)
                return SimpleNamespace(sequences=[SimpleNamespace(tokens=full.to_ints()[prompt.length :])])

        return Final()

    for hint, folder in ((False, "plain"), (True, "hinted")):
        ev = E.ToolsEvaluator([t], "manual", log_path=str(tmp_path / folder), prefix="x", answer_hint=hint)
        asyncio.run(ev(client(hint)))
        row = json.loads(next((tmp_path / folder).glob("*.jsonl")).read_text().splitlines()[0])
        assert row["answer_hint"] is hint
    assert next((tmp_path / "plain").glob("*.jsonl")).parent != next((tmp_path / "hinted").glob("*.jsonl")).parent


# ---- training on several files ------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def trainable(real_like, supp3, tmp_path_factory) -> Path:
    real = tmp_path_factory.mktemp("trainable")
    for f in real_like.iterdir():
        shutil.copy(f, real / f.name)
    for f in supp3[0].iterdir():
        shutil.copy(f, real / f.name)
    m = json.loads((real / "manifest3.json").read_text())
    m["placeholder_answers"] = False
    (real / "manifest3.json").write_text(json.dumps(m))
    return real


def test_manifest_names_follow_the_file() -> None:
    assert [train.manifest_name(f) for f in ("train.jsonl", "train2.jsonl", "valid3.jsonl", "train.r3.jsonl", "x/valid2.jsonl", "other.jsonl")] == [
        "manifest.json", "manifest2.json", "manifest3.json", "manifest.r3.json", "manifest2.json", "manifest.json"]


def test_trainer_takes_several_extra_files_and_prices_the_combination(trainable, monkeypatch) -> None:
    monkeypatch.setattr(train, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda u: 0.001 * (u.trained or 0) + 0.0001 * (u.prefill_uncached or 0) + 0.002 * (u.sampled or 0)))
    d = trainable
    solo = train.preflight(train.CLIConfig(data_path=str(d)))
    two = train.preflight(train.CLIConfig(data_path=str(d), extra_train=f"{d}/train2.jsonl", extra_valid=f"{d}/valid2.jsonl"))
    three = train.preflight(train.CLIConfig(data_path=str(d), extra_train=f"{d}/train2.jsonl,{d}/train3.jsonl", extra_valid=f"{d}/valid2.jsonl,{d}/valid3.jsonl"))
    assert three["rows"]["train"] == solo["rows"]["train"] + 80 + SMALL["train"] and three["rows"]["valid"] == solo["rows"]["valid"] + 12 + SMALL["valid"]
    assert three["trained_tokens"] == two["trained_tokens"] + three["files"]["train3.jsonl"]["tokens"]
    assert set(three["files"]) == {"train2.jsonl", "train3.jsonl", "valid2.jsonl", "valid3.jsonl"} and three["files"]["train3.jsonl"]["rows"] == SMALL["train"]
    assert three["training_estimate_usd"] > two["training_estimate_usd"] > solo["training_estimate_usd"]


def test_base_files_can_be_replaced_by_the_repaired_copies(trainable, real_like) -> None:
    d = trainable
    shutil.copy(real_like / "train.jsonl", d / "train.r3.jsonl")
    shutil.copy(real_like / "valid.jsonl", d / "valid.r3.jsonl")
    (d / "manifest.r3.json").write_text(json.dumps({"placeholder_answers": False}))
    cfg = train.CLIConfig(data_path=str(d), base_train=str(d / "train.r3.jsonl"), base_valid=str(d / "valid.r3.jsonl"), extra_train=f"{d}/train3.jsonl")
    report = train.preflight(cfg)
    assert report["base_files"]["train"].endswith("train.r3.jsonl") and report["rows"]["train"] == len(load_samples(d / "train.jsonl")) + SMALL["train"]
    built = train.build_config(cfg, str(d / "log"))
    assert isinstance(built.dataset_builder, train.CombinedDatasetBuilder) and built.dataset_builder.base_train.endswith("train.r3.jsonl")
    ds_train, _ = built.dataset_builder()
    assert len(ds_train) > 0
    (d / "manifest.r3.json").write_text(json.dumps({"placeholder_answers": True}))
    with pytest.raises(ValueError, match="placeholder"):
        train.preflight(cfg)
    (d / "manifest.r3.json").write_text(json.dumps({"placeholder_answers": False}))


def test_each_extra_valid_file_gets_its_own_validation(trainable) -> None:
    d = trainable
    cfg = train.CLIConfig(data_path=str(d), extra_train=f"{d}/train2.jsonl,{d}/train3.jsonl", extra_valid=f"{d}/valid2.jsonl,{d}/valid3.jsonl")
    built = train.build_config(cfg, str(d / "log"))
    assert [b.prefix for b in built.evaluator_builders] == ["valid/tools", "valid2/tools", "valid3/tools"]
    assert [b.data_file.rsplit("/", 1)[1] for b in built.evaluator_builders] == ["valid.tasks.jsonl", "valid2.jsonl", "valid3.jsonl"]


def test_a_supplement_that_repeats_a_round_one_request_is_refused(trainable, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(train, "fetch_model_pricing", lambda name: None)
    clash = tmp_path / "clash"
    shutil.copytree(trainable, clash)
    (clash / "train3.jsonl").write_text((clash / "train.jsonl").read_text().replace('"id":"train-', '"id":"train3-'))
    with pytest.raises(ValueError, match="shares a request"):
        train.preflight(train.CLIConfig(data_path=str(clash), extra_train=str(clash / "train3.jsonl")))
    dup = tmp_path / "dup"
    shutil.copytree(trainable, dup)
    with pytest.raises(ValueError, match="repeats|reuses"):
        train.preflight(train.CLIConfig(data_path=str(dup), extra_train=f"{dup}/train3.jsonl,{dup}/train3.jsonl"))


def test_the_sampling_bound_is_printed_without_sampling(monkeypatch) -> None:
    import tinker_cookbook.utils.cost_estimation as ce

    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda u: (u.sampled or 0) * 1e-6 + (u.prefill_uncached or 0) * 1e-7))
    row = search_row()
    jobs, usd = prepare.answer_bound([row])
    assert jobs["answers"] == 1 and jobs["sampled_tokens_upper"] == 5 * prepare.SAMPLE_TOKENS and usd > 0
