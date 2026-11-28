import json
import re
import subprocess

import pytest

import callsig
import score as S
import tools
import world as W
from data import Task

U = "https://harborridgecourier.example/news/how-glaciers-carve-valleys"


def right(ref, model, **kw):
    return S.first_command_right(Task(id="t", request="r", reference=[ref], **kw), model).right


# ---- 1. stderr is compared -------------------------------------------------------------------------------------------


def test_calls_that_fail_differently_no_longer_match():
    assert not right("readit https://missing.example/gone", "readit https://private.example/members")
    assert right("readit https://missing.example/gone", "readit https://missing.example/gone")
    assert not right("web_search -n 2 rust async", "web_search -n 2 --searxng https://searx.example rust async")
    assert not right("web_search zzyzx", "web_search --searxng https://searx.example zzyzx")
    assert S.outcome((), ("web_search rust async",))[0].stderr == ""


def test_stderr_is_normalised_like_stdout():
    a = S.outcome((), ("dateit now --tz Atlantis",))[0]
    b = S.outcome((), ("dateit now --tz ATLANTIS",))[0]
    assert a.code == 2 and a.stderr.strip() and a.stderr == a.stderr.casefold()
    assert a.stderr == b.stderr  # casefolded, so the spelling of the case does not matter
    assert a.stderr != S.outcome((), ("dateit now --tz Narnia",))[0].stderr


STDERR_COMMANDS = [
    "fetch_trending -n 2 space", "fetch_trending zzyzx", "fetch_trending --limit 2 space", "fetch_trending --json --urls-only space", "fetch_trending --hours 1 gardening",
    "web_search rust async", "web_search zzyzx", "web_search --limit 3 rust", "web_search --searxng https://searx.example rust", "web_search",
    f"readit {U}", "readit https://missing.example/gone", "readit https://private.example/members", "readit https://app.example/x", "readit https://files.example/a.pdf",
    f"readit {U} --grep nothingmatchesthis", "readit", "readit https://hop.example/start --max-chars 300",
    "dateit now", "dateit now --tz Atlantis", "dateit add 2026-13-45 1d", "dateit zones narnia", "dateit nonsense", "dateit diff today",
    "memit list", "memit show 9", "memit forget 9", "memit find nothing", "memit add", "memit update", "memit stats",
]


@pytest.mark.parametrize("line", STDERR_COMMANDS)
def test_stderr_is_the_same_on_every_run(line):
    runs = []
    for _ in range(2):
        with W.episode(["memit add 'one note' --tag a"]) as w:
            r = W.run(line, w)
            runs.append((r.code, r.stdout, r.stderr))
    assert runs[0] == runs[1], line


# ---- 2. no-result rows ask the same question -----------------------------------------------------------------------


def test_no_match_grep_needs_the_same_url_and_pattern():
    ref = f"readit {U} --grep nothingmatchesthis"
    assert S.outcome((), (ref,))[0].code == 3
    assert right(ref, ref)
    assert right(ref, f"readit --grep NothingMatchesThis {U}")  # case of the pattern and flag order do not matter
    assert not right(ref, f"readit {U.replace('valleys', 'rivers')} --grep nothingmatchesthis")  # wrong URL
    assert not right(ref, f"readit {U} --grep nothingmatchesthat")  # other pattern
    assert right(ref, f"readit {U} --grep nothingmatchesthis -C 3")  # context size is not part of the question


def test_memit_find_of_two_absent_words_differ():
    setup = ["memit add 'green tea'"]
    assert not right("memit find umbrella", "memit find ferry", setup=setup)
    assert right("memit find umbrella", "memit find Umbrella", setup=setup)
    assert right("memit find 'tax return'", "memit find return tax", setup=setup)
    assert not right("memit find umbrella", "memit find umbrella --tag work", setup=setup)  # a tag filter is part of the question


def test_empty_search_and_topic_need_the_same_words():
    assert right("web_search zzyzx rust", "web_search rust zzyzx")
    assert not right("web_search zzyzx rust", "web_search zzyzx async")
    assert right("fetch_trending zzyzx", "fetch_trending ZZYZX")
    assert not right("fetch_trending zzyzx", "fetch_trending zzyzx2 zzyzx")
    assert right("fetch_trending zzyzx", "fetch_trending zzyzx --hours 5")  # both find nothing for the same topic
    assert right("fetch_trending zzyzx", "fetch_trending zzyzxs")  # the echoed name in the error line is in normal form


def test_signature_normal_forms():
    sig = callsig.signature
    assert sig("memit find 'Tax  Return'") == sig("memit recall return tax")  # alias subcommand, normal form words
    assert sig("memit find x --tag B,a") == sig("memit find x -t a,b") == sig("memit find x --tags A,B")
    assert sig("memit find x --about Lena") == sig("memit find x --subject lena") != sig("memit find x --about Mara")
    assert sig("fetch_trending space trucks") != sig("fetch_trending trucks space")  # topic order is strict
    assert sig("readit https://a.example/X") != sig("readit https://a.example/x")  # URL exact
    assert sig("dateit add today -3w") != sig("dateit add today -4w")
    assert sig("web_search -n 3 a b") == sig("web_search --n 5 'B a'")


# ---- 3. fetch_trending --json ---------------------------------------------------------------------------------------


def test_json_topic_is_compared_in_the_query_normal_form():
    ref = "fetch_trending -n 2 --json gardens"
    got = "fetch_trending -n 2 --json garden"
    with W.episode() as w:
        a, b = json.loads(W.run(ref, w).stdout), json.loads(W.run(got, w).stdout)
    assert a[0]["topic"] == "gardens" and b[0]["topic"] == "garden"  # the tool echoes the topic as typed
    assert right(ref, got)
    assert right("fetch_trending -n 2 --json AI", "fetch_trending -n 2 --json ai")
    assert not right(ref, "fetch_trending -n 2 --json chess")  # another topic
    assert not right("fetch_trending -n 2 --json gardens chess", "fetch_trending -n 2 --json chess gardens")  # order is strict


# ---- the flag table matches the manuals ----------------------------------------------------------------------------

FLAG_LINE = re.compile(r"^\s*(?P<f>-{1,2}[A-Za-z][\w-]*)(?:,\s*(?P<f2>-{1,2}[A-Za-z][\w-]*))?(?: (?P<mv>\S+))?(?:\s{2,}|$)")
DASHED = re.compile(r"(?<![\w-])-{1,2}[A-Za-z][\w-]*")


def manual_flags(text: str) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for line in text.splitlines():
        m = FLAG_LINE.match(line)
        if not m:
            continue
        takes = bool(m["mv"]) and not m["mv"].startswith("-")
        names = [m["f"], m["f2"]] if m["f2"] else [m["f"]]
        for paren in re.findall(r"\(([^)]*)\)", line[m.end():]):
            if re.search(r"\balso\b|\bwork too\b", paren):
                names += DASHED.findall(paren)
        for n in names:
            found[n.lstrip("-")] = takes
    return found


def subcommand_manuals(tool: str) -> list[str]:
    out = []
    for sub in tools.SUBCOMMANDS[tool]:
        r = subprocess.run([str(tools.binary(tool)), sub, "--help"], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "ITKIT_NOW": W.ITKIT_NOW, "TZ": "UTC"})
        assert r.returncode == 0, (tool, sub)
        out.append(r.stdout)
    return out


@pytest.mark.parametrize("tool", tools.TOOLS)
def test_flag_table_covers_every_flag_in_the_manuals(tool):
    texts = [tools.manual(tool)] + (subcommand_manuals(tool) if tool in tools.SUBCOMMANDS else [])
    seen: dict[str, bool] = {}
    for text in texts:
        for name, takes in manual_flags(text).items():
            assert seen.setdefault(name, takes) == takes, (tool, name)  # the manuals agree with each other
    table = tools.FLAGS[tool]
    assert seen, tool
    for name, takes in seen.items():
        assert name in table, (tool, name, "is in the manual but not in tools.FLAGS")
        assert table[name] == takes, (tool, name, "takes a value" if takes else "is a switch")
    for name in table:
        assert name in seen or name in ("help", "h"), (tool, name, "is in tools.FLAGS but in no manual")


def test_subcommand_table_matches_the_manuals():
    for tool, subs in tools.SUBCOMMANDS.items():
        listed = re.findall(r"^  ([a-z]+)\s", tools.manual(tool).split("commands:")[1], re.M)
        assert [s for s in listed if s in subs] == subs or set(subs) <= set(listed), (tool, listed)
        for alias, target in tools.SUBCOMMAND_ALIASES.get(tool, {}).items():
            assert target in subs
