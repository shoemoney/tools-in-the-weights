import pytest

import score as S
from data import Task


def task(reference, **kw):
    return Task(id="t", request="r", reference=reference, **kw)


@pytest.mark.parametrize(
    "model",
    [
        "fetch_trending -n 3 space",
        "fetch_trending space -n 3",
        "fetch_trending --n 3 space",
        'fetch_trending -n 3 "space"',
        "fetch_trending   -n   3   space",
        "fetch_trending space --n 3",
    ],
)
def test_equivalent_spellings_are_right(model):
    v = S.first_command_right(task(["fetch_trending -n 3 space"]), model)
    assert v.right and v.well_formed and v.tool == "fetch_trending"


@pytest.mark.parametrize(
    "model",
    [
        "fetch_trending -n 4 space",  # wrong count
        "fetch_trending space",  # missing flag
        "fetch_trending -n 3 games",  # wrong topic
        "fetch_trending -n 3 space --urls-only",  # extra flag changes the output
        "fetch_trending --limit 3 space",  # not a flag: exit 2
        "web_search -n 3 space",  # wrong tool
        "fetch_trending -n 3 spacee",
    ],
)
def test_near_misses_are_wrong(model):
    assert not S.first_command_right(task(["fetch_trending -n 3 space"]), model).right


def test_exit2_is_not_well_formed_and_refusals_are_wrong():
    bad = S.first_command_right(task(["fetch_trending -n 3 space"]), "fetch_trending --limit 3 space")
    assert not bad.well_formed and bad.tool == "fetch_trending"
    for line in ["ls", "memit list | head", "bash -c 'dateit now'", "", "dateit now; ls"]:
        v = S.first_command_right(task(["dateit now"]), line)
        assert not v.right and not v.well_formed, line


def test_dateit_equivalents_and_misses():
    t = task(["dateit add today 30d"])
    assert S.first_command_right(t, "dateit add 2026-11-26 30d").right
    assert S.first_command_right(t, "dateit add today 30d --tz UTC").right
    assert not S.first_command_right(t, "dateit add today 4w").right  # 28 days
    assert not S.first_command_right(t, "dateit add today 31d").right
    assert S.first_command_right(task(["dateit now --tz Tokyo"]), "dateit now --tz Asia/Tokyo").right
    assert not S.first_command_right(task(["dateit now --tz Tokyo"]), "dateit now --tz Seoul").right  # same offset, other zone name
    assert S.first_command_right(task(["dateit unix 2027-01-01 --tz UTC"]), "dateit unix 2027-01-01").right


def test_reference_alternatives():
    t = task(["memit list --limit 2", "memit list -n 2"], setup=["memit add one", "memit add two", "memit add three"])
    assert S.first_command_right(t, "memit list --limit 2").right and S.first_command_right(t, "memit list -n 2").right
    assert not S.first_command_right(t, "memit list --limit 1").right
    assert not S.first_command_right(t, "memit list").right  # three notes shown, not two


def test_state_changing_commands_compare_the_notes_afterwards():
    t = task(["memit add 'buy tea' --tag errands"])
    assert S.first_command_right(t, 'memit add "buy tea" --tag errands').right
    assert S.first_command_right(t, "memit add 'buy tea' --tag errands").right
    assert not S.first_command_right(t, "memit add 'buy tea'").right  # same words, different tags
    assert not S.first_command_right(t, "memit add 'buy tea' --tag errands --about shop").right
    assert not S.first_command_right(t, "memit add 'buy coffee' --tag errands").right  # prints the same "saved 1"
    setup = ["memit add one", "memit add two", "memit add three"]
    f = task(["memit forget 2"], setup=setup)
    assert S.first_command_right(f, "memit forget 2").right
    assert not S.first_command_right(f, "memit forget 3").right  # same "forgot N" shape, other note gone
    assert not S.first_command_right(f, "memit forget 2 --json").right
    u = task(["memit update 1 'new words'"], setup=setup)
    assert S.first_command_right(u, 'memit update 1 "new words"').right
    assert not S.first_command_right(u, 'memit update 2 "new words"').right


def test_reads_do_not_depend_on_state_but_setup_matters():
    t = task(["memit find tea"], setup=["memit add 'green tea'", "memit add 'coffee'"])
    assert S.first_command_right(t, "memit find tea").right
    assert not S.first_command_right(t, "memit find coffee").right
    empty_world = task(["memit find tea"], setup=["memit add 'green tea'"])
    assert S.first_command_right(empty_world, "memit find tea").right


def test_no_tool_tasks():
    none = task([])
    assert S.first_command_right(none, None).right
    assert not S.first_command_right(none, "memit list").right
    assert not S.first_command_right(task(["memit list"]), None).right
    assert S.sequence_right(none, [])
    assert not S.sequence_right(none, ["dateit now"])


def test_two_step_sequences():
    t = task(["fetch_trending -n 1 --urls-only space"], then=["readit https://harborridgecourier.example/news/x-y-z"])
    first = S.first_command_right(t, "fetch_trending -n 1 --urls-only space")
    assert first.right
    assert S.sequence_right(t, ["fetch_trending -n 1 --urls-only space", "readit https://harborridgecourier.example/news/x-y-z"])
    assert not S.sequence_right(t, ["fetch_trending -n 1 --urls-only space"])
    assert not S.sequence_right(t, ["fetch_trending -n 1 --urls-only space", "readit https://harborridgecourier.example/news/other-page-here"])
    assert not S.sequence_right(t, ["fetch_trending -n 1 --urls-only space", "readit https://harborridgecourier.example/news/x-y-z", "memit list"])


def test_a_statement_after_the_first_call_is_right_when_allowed():
    t = task(["web_search zzyzx"], then_answer=True)
    assert S.sequence_right(t, ["web_search zzyzx"])
    assert S.first_command_right(t, "web_search zzyzx").right  # exit 3 and "no results", the same as the reference
    assert not S.sequence_right(t, ["web_search zzyzx", "web_search other things"])
    strict = task(["web_search zzyzx"])
    assert S.sequence_right(strict, ["web_search zzyzx"])


def test_reference_outputs_are_cached():
    t = task(["dateit now"])
    S.first_command_right(t, "dateit now")
    n = len(S._cache)
    for _ in range(5):
        S.first_command_right(t, "dateit now")
    assert len(S._cache) == n


def test_well_formed_and_tool_name():
    assert S.well_formed("dateit now")
    assert not S.well_formed("dateit nonsense")
    assert not S.well_formed("rm -rf x")
    assert S.first_word("memit list") == "memit" and S.first_word("") is None and S.first_word("rm x") == "rm"
