import json
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

import prepare
import train
from data import Task, load_splits, load_tasks, render_sample
from tinker_cookbook import model_info, renderers
from tinker_cookbook.tokenizer_utils import get_tokenizer
from data import MODEL_NAME

SIZES = {"train": 400, "valid": 60, "test": 60}
RENDERER = renderers.get_renderer(model_info.get_recommended_renderer_name(MODEL_NAME), get_tokenizer(MODEL_NAME))


@pytest.fixture(scope="module")
def curriculum(tmp_path_factory) -> tuple[Path, dict]:
    path = tmp_path_factory.mktemp("curriculum")
    manifest = prepare.build(path, placeholders=True, sizes=SIZES, workers=8)
    return path, manifest


def test_every_reference_command_ran_and_none_exited_2(curriculum) -> None:
    _, manifest = curriculum
    assert manifest["reference_commands_exiting_2"] == 0
    assert manifest["commands_run"] > 400
    assert manifest["counts"] == SIZES
    assert manifest["placeholder_answers"] is True


def test_old_loaders_accept_the_files_and_splits_share_no_request(curriculum) -> None:
    path, _ = curriculum
    splits = load_splits(str(path))  # old recipe's loader: checks system prompt, call transport and recorded results
    assert {k: len(v) for k, v in splits.items()} == SIZES
    reqs = [r.request() for rows in splits.values() for r in rows]
    assert len(set(reqs)) == len(reqs)
    for rows in splits.values():
        for s in rows:
            assert all(m.tool_calls[0].function.name == "bash" for m in s.messages if m.tool_calls)
            assert s.commands == [m.tool_calls[0].function.arguments["command"] for m in s.messages if m.tool_calls]


def test_rows_fit_the_trainer_without_truncation(curriculum) -> None:
    path, _ = curriculum
    lengths = [render_sample(r, RENDERER, 4096, 0.0).model_input.length for r in load_splits(str(path))["train"]]
    assert max(lengths) <= 4096 and len(lengths) == SIZES["train"]


def test_task_sidecars_match_the_conversations(curriculum) -> None:
    path, _ = curriculum
    for split in ("train", "valid", "test"):
        samples = load_splits(str(path))[split]
        tasks = load_tasks(path / f"{split}.jsonl")  # a conversation file finds its sidecar
        assert [t.id for t in tasks] == [s.id for s in samples]
        for s, t in zip(samples, tasks):
            assert t.request == s.request()
            assert (t.reference[:1] == s.commands[:1]) or (not t.reference and not s.commands)
            if t.kind == "chain":
                assert len(s.commands) == 2 and s.commands[1] in t.then
            if t.kind == "continue":
                assert t.followup and len(s.commands) == 2 and s.commands[1] == t.then[0]
            if t.kind == "followup":
                assert t.followup and t.then_answer and len(s.commands) == 1
            if t.kind == "recover":
                assert t.then_answer and s.results[0].rstrip().endswith(("[exit 1]", "[exit 3]"))
            if t.kind == "notool":
                assert not s.commands and not t.reference
        assert load_tasks(path / f"{split}.tasks.jsonl")[0].id == tasks[0].id


def test_mix_shares(curriculum) -> None:
    _, manifest = curriculum
    kinds = Counter()
    for split in manifest["kinds"].values():
        kinds.update(split)
    n = sum(kinds.values())
    assert 0.2 <= kinds["notool"] / n <= 0.3
    assert kinds["chain"] / n > 0.08 and kinds["recover"] / n > 0.03 and kinds["continue"] / n > 0.015


def test_no_test_request_uses_a_phrasing_that_training_used(curriculum) -> None:
    import re

    import tasks as T

    path, _ = curriculum
    splits = load_splits(str(path))
    train_used = set()
    for s in splits["train"]:
        m = re.fullmatch(r"train-(.+)-(\d+)(-follow)?", s.phrase_family)
        assert m, s.phrase_family
        train_used.add((m.group(1), int(m.group(2))))
    for s in splits["test"]:
        m = re.fullmatch(r"test-(.+)-(\d+)(-follow)?", s.phrase_family)
        assert m, s.phrase_family
        assert (m.group(1), int(m.group(2))) not in train_used
        assert int(m.group(2)) in T.phrase_sets(m.group(1))["test"]


def test_dry_run_prints_the_coverage_table(capsys) -> None:
    text = prepare.dry_run({"train": 120, "valid": 20, "test": 20}, None, samples_per_intent=1)
    for needle in ["first call, by tool", "by intent", "by flag exercised", "no call at all", "two-step", "token estimates", "fetch_trending", "--hours", "--grep", "--offset"]:
        assert needle in text, needle


def test_blind_requests_are_dropped(curriculum, tmp_path) -> None:
    path, _ = curriculum
    victims = [s.request() for s in load_splits(str(path))["train"][:25]]
    blind = tmp_path / "blind.jsonl"
    blind.write_text("".join(json.dumps({"id": f"b{i}", "request": r}) + "\n" for i, r in enumerate(victims)))
    out = tmp_path / "again"
    prepare.build(out, placeholders=True, sizes={"train": 400, "valid": 20, "test": 20}, blind=blind, workers=8)
    reqs = {s.request() for rows in load_splits(str(out)).values() for s in rows}
    assert not reqs & set(victims)


def test_sampling_needs_a_key_and_respects_the_budget(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("TINKER_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="TINKER_API_KEY|placeholders"):
        prepare.build(tmp_path / "x", placeholders=False, sizes={"train": 40, "valid": 10, "test": 10}, workers=4)
    rates = SimpleNamespace(estimate_usd=lambda usage: 99.0)
    import tinker_cookbook.utils.cost_estimation as ce

    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: rates)
    with pytest.raises(SystemExit, match="budget"):
        prepare.build(tmp_path / "y", placeholders=False, budget_usd=0.5, sizes={"train": 40, "valid": 10, "test": 10}, workers=4)


def test_trainer_refuses_placeholder_data_and_estimates_real_data(curriculum, tmp_path, monkeypatch) -> None:
    path, _ = curriculum
    with pytest.raises(ValueError, match="placeholder"):
        train.preflight(train.CLIConfig(data_path=str(path), dry_run=True))
    real = tmp_path / "real"
    shutil.copytree(path, real)
    manifest = json.loads((real / "manifest.json").read_text())
    manifest["placeholder_answers"] = False
    (real / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(train, "fetch_model_pricing", lambda name: None)
    report = train.preflight(train.CLIConfig(data_path=str(real), dry_run=True))
    assert report["rows"] == SIZES and report["steps"] == 13 and report["trained_tokens"] > 10_000
    cfg = train.CLIConfig(data_path=str(real))
    built = train.build_config(cfg, str(tmp_path / "log"))
    assert (built.lora_rank, built.num_epochs, built.save_every) == (32, 1, 0)
    assert built.evaluator_builders[0].data_file.endswith("valid.tasks.jsonl")


def test_answer_sampling_fills_every_slot_caches_and_reads_the_cache(tmp_path, monkeypatch) -> None:
    import asyncio

    import tinker

    import notools  # noqa: F401
    import tasks as T
    from tinker_cookbook import renderers as R
    import tinker_cookbook.utils.cost_estimation as ce
    from data import generation_prompt

    gen = T.Generator("train", 5, set())
    plans = [gen.draw(**prepare.DRAW[k]) for k in ("ft", "continue", "followup", "nt", "chain", "recover")]
    rows = [prepare.realize(p) for p in plans]
    assert all(not r.failure for r in rows)
    assert sum(len(r.slots) for r in rows) >= 8

    probe = [R.Message(role="system", content="s"), R.Message(role="user", content="u")]
    prompt = generation_prompt(RENDERER, probe, 0.0)
    full, _ = RENDERER.build_supervised_example([*probe, R.Message(role="assistant", content="A grounded answer.")], effort=0.0)
    tokens = full.to_ints()[prompt.length :]
    calls: list[int] = []

    class Client:
        async def sample(self, *, prompt, num_samples, sampling_params):
            calls.append(prompt.length)
            return SimpleNamespace(sequences=[SimpleNamespace(tokens=tokens)])

    class Service:
        async def create_sampling_client(self, **kwargs):
            return Client()

    monkeypatch.setattr(tinker, "ServiceClient", Service)
    monkeypatch.setattr(ce, "fetch_model_pricing", lambda name: SimpleNamespace(estimate_usd=lambda usage: 0.01))
    monkeypatch.setenv("TINKER_API_KEY", "not-a-real-key")
    cache = tmp_path / "answers.jsonl"
    asyncio.run(prepare.sample_answers(rows, cache, budget_usd=1.0))
    for r in rows:
        for idx in r.slots:
            assert r.messages[idx]["content"] == "A grounded answer."
    n_first = len(calls)
    assert n_first >= 8 and len(cache.read_text().splitlines()) <= n_first
    again = [prepare.realize(p) for p in plans]
    asyncio.run(prepare.sample_answers(again, cache, budget_usd=1.0))
    assert len(calls) == n_first  # answers already in the cache are not sampled again
    assert all(r.messages[i]["content"] == "A grounded answer." for r in again for i in r.slots)
