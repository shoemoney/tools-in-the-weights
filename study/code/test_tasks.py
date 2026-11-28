import json
import random
import re
import shlex
from collections import Counter

import pytest

import notools  # noqa: F401
import pools as PL
import score as S
import tasks as T
import world as W
from data import Task
from overlap import Blocker
from phrasings import PHRASINGS
from prepare import DRAW, MIX, SPLITS, quotas

REQUIRED = {
    "fetch_trending": {"ft.topic", "ft.multi", "ft.count", "ft.quoted", "ft.urls", "ft.markdown", "ft.json", "ft.hours", "ft.default"},
    "web_search": {"ws.query", "ws.count", "ws.urls", "ws.json"},
    "readit": {"rd.url", "rd.budget", "rd.links", "rd.json", "rd.grep", "rd.continue"},
    "dateit": {"dt.now_zone", "dt.convert", "dt.add_days", "dt.add_weeks", "dt.add_months", "dt.add_bd", "dt.diff_unit", "dt.info", "dt.nth", "dt.next", "dt.prev", "dt.unix_date"},
    "memit": {"mm.add_tag", "mm.add_about", "mm.find", "mm.list", "mm.list_tag", "mm.show", "mm.update", "mm.forget", "mm.tags"},
}
REQUIRED_FLAGS = {
    "fetch_trending": {"-n", "--urls-only", "--markdown", "--json", "--hours"},
    "web_search": {"-n", "--urls-only", "--json"},
    "readit": {"--max-chars", "--links", "--json", "--grep", "-C", "--offset"},
    "dateit": {"--tz", "--from", "--to", "--unit"},
    "memit": {"--tag", "--about", "--since", "--limit"},
}


def test_every_intent_has_twelve_phrasings_and_every_phrasing_fills():
    for name, intent in T.INTENTS.items():
        assert len(PHRASINGS[name]) >= 12, name
        assert len(set(PHRASINGS[name])) == len(PHRASINGS[name]), name
        for seed in range(5):
            fields = intent.build(random.Random(seed), "train").fields
            for phrasing in PHRASINGS[name]:
                phrasing.format(**fields)


def test_the_table_covers_each_tools_grammar():
    by_tool: dict[str, set[str]] = {}
    flags: dict[str, set[str]] = {}
    for name, it in T.INTENTS.items():
        by_tool.setdefault(it.tool, set()).add(name)
        flags.setdefault(it.tool, set()).update(f for f in it.flags if f.startswith("-"))
    for tool, wanted in REQUIRED.items():
        assert wanted <= by_tool[tool], (tool, wanted - by_tool[tool])
        assert REQUIRED_FLAGS[tool] <= flags[tool], (tool, REQUIRED_FLAGS[tool] - flags[tool])
    chains = {n for n in T.INTENTS if n.startswith("ch.")}
    assert {"ch.ft_read", "ch.ws_read", "ch.read_save", "ch.note_days"} <= chains
    assert len([n for n in T.INTENTS if n.startswith("rc.")]) >= 5
    assert len([n for n in T.INTENTS if n.startswith("nt.")]) >= 10


def test_test_phrasings_are_unseen_and_validation_reuses_at_most_a_third():
    for name in PHRASINGS:
        sets = T.phrase_sets(name)
        train, valid, test = (set(sets[k]) for k in ("train", "valid", "test"))
        assert not train & test and test, name  # nothing a test request says was seen in training
        assert len(valid & train) <= len(valid) / 3 + 1e-9, name
        assert len(train) >= 6 and train | test == set(range(len(PHRASINGS[name])))


def test_every_intent_builds_commands_the_tools_accept():
    for name, it in T.INTENTS.items():
        for seed in range(3):
            built = it.build(random.Random(seed * 7 + 1), "train" if seed % 2 else "test")
            if not it.tool:
                assert built.refs == []
                continue
            with W.episode(built.setup) as world:
                for ref in built.refs:
                    res = W.run(ref, world)
                    assert not res.refused and res.code != 2, (name, ref, res.stderr)
                    if it.kind not in ("recover",):
                        assert res.code == 0, (name, ref, res.stderr, res.stdout)


def test_pools_hold_a_quarter_out_of_training():
    for pool in (PL.TOPIC_SINGLE, PL.QUERIES, PL.URLS, PL.ZONES):
        assert pool.held and 0.1 < len(pool.held) / len(pool) < 0.45
        assert not set(map(str, pool.held)) & set(map(str, pool.train))
    rng = random.Random(0)
    assert all(PL.QUERIES.pick(rng, "train") in PL.QUERIES.train for _ in range(100))


def test_generator_requests_are_unique_and_blocked_requests_never_appear():
    used: set[str] = set()
    blocker = Blocker(["what's the latest on space and other things please"])
    rows = []
    for split in ("train", "valid"):
        gen = T.Generator(split, 1, used, blocker)
        rows += [gen.draw(**DRAW[k]) for k in DRAW for _ in range(12)]
    reqs = [p.request for p in rows]
    assert len(set(reqs)) == len(reqs)
    assert not any(blocker(r) for r in reqs)


def test_five_word_blocker():
    b = Blocker(["please read the page at the harbor now"])
    assert b("could you read the page at the harbor")  # shares five words
    assert not b("read the page at harbor")
    assert not b("a totally different sentence about tides")


def test_quotas_sum_to_the_split_size_and_match_the_brief():
    for n in (4000, 400, 40):
        q = quotas(n)
        assert sum(q.values()) == n
    q = quotas(4000)
    assert 0.2 <= q["nt"] / 4000 <= 0.3  # about a quarter answer with no call
    assert q["recover"] > 100 and q["chain"] > 300
    assert abs(sum(MIX.values()) - 1) < 1e-9
    assert SPLITS["train"][0] == 4000 and SPLITS["valid"][0] == 400 and SPLITS["test"][0] == 400


def test_continuation_marker_merges_flags():
    first = "readit https://a.example/x --max-chars 1500"
    out = "text\n... cut: 9000 more chars. NEXT: --max-chars 1500 --offset 1500"
    assert T.continue_commands(first, out) == ["readit https://a.example/x --max-chars 1500 --offset 1500"]
    assert T.continue_commands("readit https://a.example/x", "x\n... cut: 5 more chars. NEXT: --offset 8000") == ["readit https://a.example/x --offset 8000"]
    real = "text\n[...truncated: 18339 more chars. Continue with --offset 1127]"
    assert T.continue_commands("readit https://a.example/x --max-chars 700", real) == ["readit https://a.example/x --max-chars 700 --offset 1127"]
    assert T.continue_commands("readit https://a.example/x", "no marker here") == []


def test_cmd_quoting_round_trips():
    for text in ["plain", "two words", "it's here", 'say "hi"', "cost $5", "a|b", "-3d"]:
        assert shlex.split(T.cmd("memit", "add", text)) == ["memit", "add", text]
