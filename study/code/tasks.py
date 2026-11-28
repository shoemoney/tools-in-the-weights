"""The intent table: what people ask, which flags it exercises, and the reference command(s) for each ask.

An *intent* is one way of using a tool (``fetch_trending`` with a count, ``dateit add`` in business days, ``memit``
forgetting a note found by a search). Each has 12 or more phrasings (phrasings.py), slot fillers (pools.py) and a build
function that turns the filled slots into the reference command line(s). ``Generator`` draws unique requests from the
table for one split; execution happens later, in prepare.py.
"""

from __future__ import annotations

import random
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field

import fakeweb
import pools as PL
from phrasings import CONTINUE_TEXT, DECOR_PREFIX, DECOR_SUFFIX, PHRASINGS

ThenFn = Callable[[str, str], list[str]]  # (canonical first command, its tool text) -> acceptable second commands


# ---- command building ---------------------------------------------------------------------------------------------

SAFE = re.compile(r"[A-Za-z0-9_@%+=:,./~-]+")


def q(text: object) -> str:
    """Quote one command word only when it needs it; double quotes where possible, as a model writes them."""
    s = str(text)
    if SAFE.fullmatch(s):
        return s
    if not re.search(r'[$`"\\!]', s):
        return f'"{s}"'
    return shlex.quote(s)


def cmd(*parts: object) -> str:
    return " ".join(q(p) for p in parts)


def n_word(n: int) -> str:
    words = "zero one two three four five six seven eight nine ten eleven twelve".split()
    return words[n] if 0 <= n < len(words) else str(n)


def join_and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def nflag(rng: random.Random) -> str:
    return "-n" if rng.random() < 0.85 else "--n"


def place_flags(rng: random.Random, head: list[str], pos: list[object], flags: list[object], free: bool = True) -> str:
    """Words in one of the orders the tool accepts: flags before or after the positional words."""
    if free and rng.random() < 0.45:
        return cmd(*head, *flags, *pos)
    return cmd(*head, *pos, *flags)


def uniq(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


@dataclass
class Built:
    fields: dict[str, object]
    refs: list[str]
    setup: list[str] = field(default_factory=list)
    then_fn: ThenFn | None = None
    then_answer: bool = False
    followup: str | None = None
    answer: str | None = None


@dataclass
class Intent:
    name: str
    tool: str
    flags: tuple[str, ...]
    group: str
    weight: int
    build: Callable[[random.Random, str], Built]
    kind: str = "single"


INTENTS: dict[str, Intent] = {}


def intent(name: str, tool: str, flags: tuple[str, ...], group: str, weight: int = 1, kind: str = "single"):
    def deco(fn: Callable[[random.Random, str], Built]):
        INTENTS[name] = Intent(name, tool, flags, group, weight, fn, kind)
        return fn

    return deco


def span_text(rng: random.Random) -> tuple[int, str]:
    h = rng.choice([2, 3, 4, 6, 8, 12, 24, 36, 48, 72])
    if h == 24:
        return h, rng.choice(["24 hours", "day", "24 hours"])
    if h == 48:
        return h, rng.choice(["48 hours", "two days"])
    if h == 72:
        return h, rng.choice(["72 hours", "three days"])
    return h, f"{h} hours"


def count(rng: random.Random, lo: int = 1, hi: int = 10) -> tuple[int, str]:
    n = rng.randint(lo, hi)
    return n, n_word(n)


# ---- fetch_trending -----------------------------------------------------------------------------------------------


def topic_pick(rng: random.Random, split: str, multi: bool = False) -> str:
    return (PL.TOPIC_MULTI if multi else PL.TOPIC_SINGLE).pick(rng, split)


@intent("ft.topic", "fetch_trending", (), "ft", 3)
def _(rng, split):
    t = topic_pick(rng, split)
    return Built({"topic": t}, [cmd("fetch_trending", t)])


@intent("ft.multi", "fetch_trending", (), "ft", 2)
def _(rng, split):
    ts = []
    while len(ts) < rng.choice([2, 3]):
        t = topic_pick(rng, split)
        if t not in ts:
            ts.append(t)
    return Built({"topics": join_and(ts)}, [cmd("fetch_trending", *ts)])


@intent("ft.count", "fetch_trending", ("-n",), "ft", 3)
def _(rng, split):
    t, (n, nw) = topic_pick(rng, split), count(rng, 1, 10)
    canon = place_flags(rng, ["fetch_trending"], [t], [nflag(rng), n])
    return Built({"topic": t, "n": n, "n_word": nw}, uniq([canon, cmd("fetch_trending", "-n", n, t)]))


@intent("ft.quoted", "fetch_trending", (), "ft", 3)
def _(rng, split):
    t = topic_pick(rng, split, multi=True)
    return Built({"topic": t}, [cmd("fetch_trending", t)])


@intent("ft.urls", "fetch_trending", ("--urls-only",), "ft", 2)
def _(rng, split):
    t = topic_pick(rng, split, multi=rng.random() < 0.4)
    canon = place_flags(rng, ["fetch_trending"], [t], ["--urls-only"])
    return Built({"topic": t}, uniq([canon, cmd("fetch_trending", t, "--urls-only")]))


@intent("ft.markdown", "fetch_trending", ("--markdown",), "ft", 2)
def _(rng, split):
    t = topic_pick(rng, split, multi=rng.random() < 0.4)
    canon = place_flags(rng, ["fetch_trending"], [t], ["--markdown"])
    return Built({"topic": t}, uniq([canon, cmd("fetch_trending", t, "--markdown")]))


@intent("ft.json", "fetch_trending", ("--json",), "ft", 2)
def _(rng, split):
    t = topic_pick(rng, split, multi=rng.random() < 0.4)
    canon = place_flags(rng, ["fetch_trending"], [t], ["--json"])
    return Built({"topic": t}, uniq([canon, cmd("fetch_trending", t, "--json")]))


def topic_with_fresh(rng: random.Random, split: str, need: int) -> tuple[str, int, str]:
    """A topic and a time span such that at least ``need`` items are newer than the span."""
    for _ in range(200):
        t = topic_pick(rng, split, multi=rng.random() < 0.4)
        h, span = span_text(rng)
        if fakeweb.fresh_count(t, h) >= need:
            return t, h, span
    raise RuntimeError("no topic with enough fresh items")


@intent("ft.hours", "fetch_trending", ("--hours",), "ft", 3)
def _(rng, split):
    t, h, span = topic_with_fresh(rng, split, 3)
    canon = place_flags(rng, ["fetch_trending"], [t], ["--hours", h])
    return Built({"topic": t, "span": span}, uniq([canon, cmd("fetch_trending", "--hours", h, t)]))


@intent("ft.default", "fetch_trending", (), "ft", 2)
def _(rng, split):
    return Built({}, [cmd("fetch_trending")])


@intent("ft.default_n", "fetch_trending", ("-n",), "ft", 1)
def _(rng, split):
    n, nw = count(rng, 1, 8)
    return Built({"n": n, "n_word": nw}, uniq([cmd("fetch_trending", nflag(rng), n), cmd("fetch_trending", "-n", n)]))


@intent("ft.budget", "fetch_trending", ("--max-chars",), "ft", 1)
def _(rng, split):
    t, chars = topic_pick(rng, split), rng.choice([300, 400, 500, 600, 800, 1000, 1200])
    return Built({"topic": t, "chars": chars}, [place_flags(rng, ["fetch_trending"], [t], ["--max-chars", chars])])


@intent("ft.combo", "fetch_trending", ("-n", "--hours", "--urls-only"), "ft", 2)
def _(rng, split):
    n, nw = count(rng, 1, 5)
    t, h, span = topic_with_fresh(rng, split, n)
    canon = place_flags(rng, ["fetch_trending"], [t], [nflag(rng), n, "--hours", h, "--urls-only"])
    return Built({"topic": t, "n": n, "n_word": nw, "span": span}, uniq([canon, cmd("fetch_trending", "-n", n, "--hours", h, "--urls-only", t)]))


# ---- web_search ---------------------------------------------------------------------------------------------------


def query_pick(rng: random.Random, split: str) -> str:
    return PL.QUERIES.pick(rng, split)


def search_cmd(rng: random.Random, flags: list[object], query: str) -> list[str]:
    words = query.split()
    quoted = place_flags(rng, ["web_search"], [query], flags)
    bare = place_flags(rng, ["web_search"], words, flags)
    return uniq([quoted, bare, cmd("web_search", *flags, query)])


@intent("ws.query", "web_search", (), "ws", 3)
def _(rng, split):
    qy = query_pick(rng, split)
    return Built({"query": qy}, search_cmd(rng, [], qy))


@intent("ws.count", "web_search", ("-n",), "ws", 2)
def _(rng, split):
    qy, (n, nw) = query_pick(rng, split), count(rng, 1, 10)
    return Built({"query": qy, "n": n, "n_word": nw}, search_cmd(rng, [nflag(rng), n], qy))


@intent("ws.urls", "web_search", ("--urls-only",), "ws", 2)
def _(rng, split):
    qy = query_pick(rng, split)
    return Built({"query": qy}, search_cmd(rng, ["--urls-only"], qy))


@intent("ws.json", "web_search", ("--json",), "ws", 2)
def _(rng, split):
    qy = query_pick(rng, split)
    return Built({"query": qy}, search_cmd(rng, ["--json"], qy))


@intent("ws.combo_urls", "web_search", ("-n", "--urls-only"), "ws", 1)
def _(rng, split):
    qy, (n, nw) = query_pick(rng, split), count(rng, 1, 8)
    return Built({"query": qy, "n": n, "n_word": nw}, search_cmd(rng, [nflag(rng), n, "--urls-only"], qy))


@intent("ws.combo_json", "web_search", ("-n", "--json"), "ws", 1)
def _(rng, split):
    qy, (n, nw) = query_pick(rng, split), count(rng, 1, 8)
    return Built({"query": qy, "n": n, "n_word": nw}, search_cmd(rng, [nflag(rng), n, "--json"], qy))


@intent("ws.budget", "web_search", ("--max-chars",), "ws", 1)
def _(rng, split):
    qy, chars = query_pick(rng, split), rng.choice([300, 400, 500, 600, 800, 1000, 1500])
    return Built({"query": qy, "chars": chars}, search_cmd(rng, ["--max-chars", chars], qy))


# ---- readit -------------------------------------------------------------------------------------------------------


def url_pick(rng: random.Random, split: str) -> str:
    return PL.URLS.pick(rng, split)


def read_cmd(rng: random.Random, flags: list[object], url: str) -> list[str]:
    return uniq([place_flags(rng, ["readit"], [url], flags), cmd("readit", url, *flags)])


@intent("rd.url", "readit", (), "rd", 3)
def _(rng, split):
    u = url_pick(rng, split)
    return Built({"url": u}, [cmd("readit", u)])


@intent("rd.budget", "readit", ("--max-chars",), "rd", 2)
def _(rng, split):
    u, chars = url_pick(rng, split), rng.choice([500, 800, 1000, 1500, 2000, 3000, 4000])
    return Built({"url": u, "chars": chars}, read_cmd(rng, ["--max-chars", chars], u))


@intent("rd.links", "readit", ("--links",), "rd", 2)
def _(rng, split):
    u = url_pick(rng, split)
    return Built({"url": u}, read_cmd(rng, ["--links"], u))


@intent("rd.json", "readit", ("--json",), "rd", 2)
def _(rng, split):
    u = url_pick(rng, split)
    return Built({"url": u}, read_cmd(rng, ["--json"], u))


def grep_target(rng: random.Random, url: str) -> str:
    """A phrase the page really contains and that is safe inside a regular expression."""
    f = fakeweb.build_page(url).facts
    return rng.choice([f["person"], f["date"], f["count"], f["percent"], f["org"]])


@intent("rd.grep", "readit", ("--grep",), "rd", 3)
def _(rng, split):
    u = url_pick(rng, split)
    pat = grep_target(rng, u)
    return Built({"url": u, "pattern": pat}, read_cmd(rng, ["--grep", pat], u))


@intent("rd.grep_ctx", "readit", ("--grep", "-C"), "rd", 2)
def _(rng, split):
    u = url_pick(rng, split)
    pat, c = grep_target(rng, u), rng.choice([1, 2, 3])
    return Built({"url": u, "pattern": pat, "c": c}, read_cmd(rng, ["--grep", pat, "-C", c], u))


MARKER = re.compile(r"(?:NEXT:|Continue with)\s+([^\]\n]+)")


def continue_commands(first: str, output: str) -> list[str]:
    """The next call a cut marker asks for: the first command with the marker's flags applied.

    readit ends a cut page with ``[...truncated: N more chars. Continue with --offset M]``; itkit's tools use
    ``... cut: N more chars. NEXT: --offset M``. Either way the flags after the arrow are merged into the call.
    """
    found = MARKER.findall(output)
    if not found:
        return []
    try:
        flags = shlex.split(found[-1])
        argv = shlex.split(first)
    except ValueError:
        return []
    names = {f for f in flags if f.startswith("-")}
    out: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] in names:
            i += 2
            continue
        out.append(argv[i])
        i += 1
    return [cmd(*out, *flags)]


@intent("rd.continue", "readit", ("--offset",), "rd", 3, kind="continue")
def _(rng, split):
    u = PL.MID_URLS.pick(rng, split)
    return Built(
        {"url": u},
        [cmd("readit", u)],
        then_fn=lambda first, out: continue_commands(first, out),
        followup=rng.choice(CONTINUE_TEXT),
    )


@intent("rd.continue_budget", "readit", ("--max-chars", "--offset"), "rd", 2, kind="continue")
def _(rng, split):
    u, chars = PL.LONG_URLS.pick(rng, split), rng.choice([1000, 1500, 2000, 2500, 3000])
    return Built(
        {"url": u, "chars": chars},
        read_cmd(rng, ["--max-chars", chars], u),
        then_fn=lambda first, out: continue_commands(first, out),
        followup=rng.choice(CONTINUE_TEXT),
    )


# ---- dateit -------------------------------------------------------------------------------------------------------


def zone_pick(rng: random.Random, split: str) -> str:
    return PL.ZONES.pick(rng, split)


@intent("dt.now_zone", "dateit", ("--tz",), "dt", 3)
def _(rng, split):
    z = zone_pick(rng, split)
    return Built({"zone": z}, [cmd("dateit", "now", "--tz", z)])


@intent("dt.now_default", "dateit", (), "dt", 1)
def _(rng, split):
    return Built({}, [cmd("dateit", "now")])


def clock_text(rng: random.Random) -> tuple[str, str]:
    h, m = rng.randint(0, 23), rng.choice([0, 0, 15, 30, 45])
    if rng.random() < 0.5:
        return f"{h:02d}:{m:02d}", f"{h:02d}:{m:02d}"
    h12 = h % 12 or 12
    suffix = "am" if h < 12 else "pm"
    return (f"{h12} {suffix}" if m == 0 else f"{h12}:{m:02d} {suffix}"), f"{h:02d}:{m:02d}"


@intent("dt.convert", "dateit", ("--from", "--to"), "dt", 3)
def _(rng, split):
    a, b = zone_pick(rng, split), zone_pick(rng, split)
    while b == a:
        b = zone_pick(rng, split)
    day_text, day_cmd = PL.rand_date(rng, 3, 300).form(rng)
    clock, clock24 = clock_text(rng)
    stamp = f"{day_cmd} {clock24}"
    flags = ["--from", a, "--to", b] if rng.random() < 0.6 else ["--to", b, "--from", a]
    return Built(
        {"clock": clock, "day": day_text, "a": a, "b": b},
        uniq([cmd("dateit", "convert", stamp, *flags), cmd("dateit", "convert", stamp, "--from", a, "--to", b)]),
    )


def start_pick(rng: random.Random, lo: int = 3, hi: int = 700) -> tuple[str, str]:
    return PL.when(rng, lo, hi)


@intent("dt.add_days", "dateit", (), "dt", 3)
def _(rng, split):
    (st, sc), n = start_pick(rng), rng.choice([3, 7, 10, 14, 20, 30, 45, 60, 90, 100, 120, 180, 200, 365])
    return Built({"start": st, "n": n}, [cmd("dateit", "add", sc, f"{n}d")])


@intent("dt.add_weeks", "dateit", (), "dt", 2)
def _(rng, split):
    (st, sc), n = start_pick(rng), rng.randint(1, 52)
    return Built({"start": st, "n": n}, [cmd("dateit", "add", sc, f"{n}w")])


@intent("dt.add_months", "dateit", (), "dt", 2)
def _(rng, split):
    (st, sc), n = start_pick(rng), rng.randint(1, 24)
    return Built({"start": st, "n": n}, [cmd("dateit", "add", sc, f"{n}m")])


@intent("dt.add_bd", "dateit", (), "dt", 3)
def _(rng, split):
    (st, sc), n = start_pick(rng), rng.choice([2, 3, 5, 7, 8, 10, 12, 15, 20, 21, 30, 45, 60])
    return Built({"start": st, "n": n}, [cmd("dateit", "add", sc, f"{n}bd")])


@intent("dt.add_hours", "dateit", (), "dt", 1)
def _(rng, split):
    day_text, day_cmd = PL.rand_date(rng, 3, 300).form(rng)
    clock, clock24 = clock_text(rng)
    n = rng.choice([6, 12, 18, 24, 30, 36, 48, 50, 72, 90, 100])
    return Built({"stamp": f"{clock} on {day_text}", "n": n}, [cmd("dateit", "add", f"{day_cmd} {clock24}", f"{n}h")])


@intent("dt.sub", "dateit", (), "dt", 2)
def _(rng, split):
    (st, sc) = start_pick(rng, 40, 700)
    unit_word, u = rng.choice([("days", "d"), ("weeks", "w"), ("months", "m")])
    n = rng.randint(2, 20) if u != "d" else rng.choice([5, 10, 14, 30, 45, 60, 90])
    return Built({"start": st, "n": n, "unit": unit_word}, [cmd("dateit", "add", sc, f"-{n}{u}")])


@intent("dt.diff", "dateit", (), "dt", 2)
def _(rng, split):
    a, b = PL.rand_date(rng, 3, 300), PL.rand_date(rng, 301, 760)
    (at, ac), (bt, bc) = a.form(rng), b.form(rng)
    return Built({"a": at, "b": bt}, [cmd("dateit", "diff", ac, bc)])


@intent("dt.diff_until", "dateit", (), "dt", 2)
def _(rng, split):
    bt, bc = PL.rand_date(rng, 5, 700).form(rng)
    return Built({"b": bt}, [cmd("dateit", "diff", "today", bc)])


@intent("dt.diff_unit", "dateit", ("--unit",), "dt", 3)
def _(rng, split):
    a, b = PL.rand_date(rng, 3, 300), PL.rand_date(rng, 301, 760)
    (at, ac), (bt, bc) = a.form(rng), b.form(rng)
    word, unit = rng.choice([("weeks", "weeks"), ("hours", "hours"), ("business days", "bd"), ("working days", "bd"), ("minutes", "minutes"), ("years, months and days", "ymd")])
    return Built({"a": at, "b": bt, "unit_word": word}, [cmd("dateit", "diff", ac, bc, "--unit", unit)])


@intent("dt.info", "dateit", (), "dt", 2)
def _(rng, split):
    dt, dc = PL.rand_date(rng, 0, 900).form(rng)
    return Built({"date": dt}, [cmd("dateit", "info", dc)])


@intent("dt.leap", "dateit", (), "dt", 1)
def _(rng, split):
    y = rng.randint(1996, 2044)
    return Built({"year": y}, uniq([cmd("dateit", "info", f"{y}-02-01"), cmd("dateit", "info", f"{y}-01-01")]))


@intent("dt.nth", "dateit", (), "dt", 2)
def _(rng, split):
    n, ordinal = rng.choice(PL.ORDINALS)
    wd, month, year = rng.choice(PL.WEEKDAYS), rng.randint(1, 12), rng.choice([2026, 2027, 2028])
    if year == 2026 and month < 12:
        year = 2027
    return Built(
        {"ordinal": ordinal, "weekday": wd.title(), "month_name": PL.MONTHS[month - 1], "year": year},
        [cmd("dateit", "nth", n, wd, f"{year}-{month:02d}")],
    )


@intent("dt.next", "dateit", (), "dt", 1)
def _(rng, split):
    wd = rng.choice(PL.WEEKDAYS)
    return Built({"weekday": wd.title()}, [cmd("dateit", "next", wd)])


@intent("dt.next_from", "dateit", ("--from",), "dt", 2)
def _(rng, split):
    wd, (st, sc) = rng.choice(PL.WEEKDAYS), PL.rand_date(rng, 3, 500).form(rng)
    return Built({"weekday": wd.title(), "start": st}, [cmd("dateit", "next", wd, "--from", sc)])


@intent("dt.prev", "dateit", (), "dt", 1)
def _(rng, split):
    wd = rng.choice(PL.WEEKDAYS)
    return Built({"weekday": wd.title()}, [cmd("dateit", "prev", wd)])


@intent("dt.prev_from", "dateit", ("--from",), "dt", 2)
def _(rng, split):
    wd, (st, sc) = rng.choice(PL.WEEKDAYS), PL.rand_date(rng, 3, 500).form(rng)
    return Built({"weekday": wd.title(), "start": st}, [cmd("dateit", "prev", wd, "--from", sc)])


@intent("dt.unix_date", "dateit", ("--tz",), "dt", 2)
def _(rng, split):
    dt, dc = PL.rand_date(rng, 0, 900).form(rng)
    return Built({"date": dt}, uniq([cmd("dateit", "unix", dc, "--tz", "UTC"), cmd("dateit", "unix", dc)]))


@intent("dt.unix_ts", "dateit", ("--tz",), "dt", 2)
def _(rng, split):
    ts, z = rng.randint(1_780_000_000, 1_830_000_000), zone_pick(rng, split)
    return Built({"ts": ts, "zone": z}, [cmd("dateit", "unix", ts, "--tz", z)])


@intent("dt.zones", "dateit", (), "dt", 1)
def _(rng, split):
    c = PL.CITY_QUERIES.pick(rng, split)
    return Built({"city": c}, [cmd("dateit", "zones", c)])


# ---- memit --------------------------------------------------------------------------------------------------------

TAG_POOL = ["work", "urgent", "home", "ideas", "later", "travel", "money", "family", "health", "errands"]


def add_cmd(n: PL.NoteSpec) -> str:
    parts: list[object] = ["memit", "add", n.text]
    if n.tags:
        parts += ["--tag", ",".join(n.tags)]
    if n.about:
        parts += ["--about", n.about]
    return cmd(*parts)


def setup_notes(rng: random.Random, k: int | None = None, must: PL.NoteSpec | None = None) -> tuple[list[PL.NoteSpec], list[str]]:
    notes = PL.note_set(rng, k or rng.randint(3, 8), must=must)
    return notes, [add_cmd(n) for n in notes]


def unique_key(notes: list[PL.NoteSpec], target: PL.NoteSpec) -> bool:
    key = target.key.lower()
    return all(key not in n.text.lower() for n in notes if n is not target)


def target_notes(rng: random.Random, dated: bool | None = None) -> tuple[PL.NoteSpec, list[PL.NoteSpec], list[str]]:
    for _ in range(100):
        target = PL.with_key(rng, dated)
        notes, setup = setup_notes(rng, must=target)
        target = next(n for n in notes if n.key == target.key)
        if unique_key(notes, target):
            return target, notes, setup
    raise RuntimeError("could not build a note set with a unique key")


def note_text_pick(rng: random.Random) -> PL.NoteSpec:
    return PL.note_specs(rng)


def memit_add_cmd(rng: random.Random, note: PL.NoteSpec, tag: bool, about: bool) -> list[str]:
    flags: list[object] = []
    if tag:
        flags += ["--tag", ",".join(note.tags)]
    if about:
        flags += ["--about", note.about]
    canon = cmd("memit", "add", note.text, *flags)
    rev = cmd("memit", "add", note.text, *(["--about", note.about] if about else []), *(["--tag", ",".join(note.tags)] if tag else []))
    return uniq([canon, rev])


def savable(rng: random.Random, need_about: bool) -> PL.NoteSpec:
    for _ in range(100):
        n = note_text_pick(rng)
        if (not need_about or n.about) and n.tags:
            return n
    raise RuntimeError("no savable note")


@intent("mm.add", "memit", (), "mm", 2)
def _(rng, split):
    n = savable(rng, False)
    return Built({"text": n.text}, memit_add_cmd(rng, n, False, False))


@intent("mm.add_tag", "memit", ("--tag",), "mm", 2)
def _(rng, split):
    n = savable(rng, False)
    return Built({"text": n.text, "tag": n.tags[0]}, [cmd("memit", "add", n.text, "--tag", n.tags[0])])


@intent("mm.add_about", "memit", ("--about",), "mm", 2)
def _(rng, split):
    n = savable(rng, True)
    return Built({"text": n.text, "about": n.about}, [cmd("memit", "add", n.text, "--about", n.about)])


@intent("mm.add_both", "memit", ("--tag", "--about"), "mm", 2)
def _(rng, split):
    n = savable(rng, True)
    return Built({"text": n.text, "tag": n.tags[0], "about": n.about}, memit_add_cmd(rng, PL.NoteSpec(n.text, (n.tags[0],), n.about, n.key), True, True))


@intent("mm.find", "memit", (), "mm", 3)
def _(rng, split):
    t, notes, setup = target_notes(rng)
    return Built({"key": t.key}, [cmd("memit", "find", t.key)], setup=setup)


@intent("mm.find_since", "memit", ("--since",), "mm", 1)
def _(rng, split):
    t, notes, setup = target_notes(rng)
    span, since = rng.choice([("week", "7d"), ("2 weeks", "2w"), ("3 days", "3d"), ("month", "30d"), ("48 hours", "48h")])
    return Built({"key": t.key, "span": span}, [cmd("memit", "find", t.key, "--since", since)], setup=setup)


@intent("mm.list", "memit", (), "mm", 2)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(2, 9))
    return Built({}, [cmd("memit", "list")], setup=setup)


@intent("mm.list_tag", "memit", ("--tag",), "mm", 2)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(4, 9))
    tag = rng.choice([t for n in notes for t in n.tags])
    return Built({"tag": tag}, [cmd("memit", "list", "--tag", tag)], setup=setup)


@intent("mm.list_limit", "memit", ("--limit",), "mm", 1)
def _(rng, split):
    n, nw = count(rng, 1, 5)
    notes, setup = setup_notes(rng, rng.randint(n + 2, 9))
    flag = rng.choice(["--limit", "-n", "--limit"])
    return Built({"n": n, "n_word": nw}, uniq([cmd("memit", "list", flag, n), cmd("memit", "list", "--limit", n)]), setup=setup)


@intent("mm.list_about", "memit", ("--about",), "mm", 1)
def _(rng, split):
    for _ in range(50):
        notes, setup = setup_notes(rng, rng.randint(4, 9))
        about = [n.about for n in notes if n.about]
        if about:
            a = rng.choice(about)
            return Built({"about": a}, [cmd("memit", "list", "--about", a)], setup=setup)
    raise RuntimeError("no notes with a subject")


@intent("mm.show", "memit", (), "mm", 2)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(3, 9))
    i = rng.randint(1, len(notes))
    return Built({"id": i}, [cmd("memit", "show", i)], setup=setup)


@intent("mm.update", "memit", (), "mm", 2)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(3, 8))
    i = rng.randint(1, len(notes))
    new = note_text_pick(rng).text
    return Built({"id": i, "text": new}, [cmd("memit", "update", i, new)], setup=setup)


@intent("mm.update_tag", "memit", ("--tag",), "mm", 1)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(3, 8))
    i = rng.randint(1, len(notes))
    tags = sorted(rng.sample(TAG_POOL, rng.choice([1, 2])))
    return Built({"id": i, "tags_text": join_and(tags)}, [cmd("memit", "update", i, "--tag", ",".join(tags))], setup=setup)


@intent("mm.forget", "memit", (), "mm", 2)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(3, 8))
    i = rng.randint(1, len(notes))
    return Built({"id": i}, [cmd("memit", "forget", i)], setup=setup)


@intent("mm.tags", "memit", (), "mm", 1)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(3, 9))
    return Built({}, [cmd("memit", "tags")], setup=setup)


@intent("mm.stats", "memit", (), "mm", 1)
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(2, 9))
    return Built({}, [cmd("memit", "stats")], setup=setup)


# ---- two-step chains ----------------------------------------------------------------------------------------------


def lines_of(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip()]


def first_url(text: str) -> str | None:
    m = re.search(r"https?://[^\s<>\"')]+", text)
    return m.group(0) if m else None


@intent("ch.ft_read", "fetch_trending", ("--urls-only", "-n"), "ch", 3, kind="chain")
def _(rng, split):
    t = topic_pick(rng, split)
    canon = place_flags(rng, ["fetch_trending"], [t], [nflag(rng), 1, "--urls-only"])
    return Built(
        {"topic": t},
        uniq([canon, cmd("fetch_trending", "-n", 1, "--urls-only", t)]),
        then_fn=lambda first, out: [cmd("readit", u)] if (u := first_url(out)) else [],
    )


@intent("ch.ws_read", "web_search", ("--urls-only", "-n"), "ch", 3, kind="chain")
def _(rng, split):
    qy = query_pick(rng, split)
    return Built(
        {"query": qy},
        search_cmd(rng, [nflag(rng), 1, "--urls-only"], qy),
        then_fn=lambda first, out: [cmd("readit", u)] if (u := first_url(out)) else [],
    )


@intent("ch.ws_read_nth", "web_search", ("--urls-only", "-n"), "ch", 2, kind="chain")
def _(rng, split):
    qy, k = query_pick(rng, split), rng.randint(2, 4)

    def nth(first: str, out: str) -> list[str]:
        urls = re.findall(r"https?://[^\s<>\"')]+", out)
        return [cmd("readit", urls[k - 1])] if len(urls) >= k else []

    ordinal = {2: "second", 3: "third", 4: "fourth"}[k]
    return Built({"query": qy, "n": k, "ordinal": ordinal}, search_cmd(rng, [nflag(rng), k, "--urls-only"], qy), then_fn=nth)


@intent("ch.read_save", "readit", ("--tag",), "ch", 2, kind="chain")
def _(rng, split):
    u, tag = url_pick(rng, split), rng.choice(TAG_POOL)

    def save(first: str, out: str) -> list[str]:
        title = next((ln[2:].strip() for ln in out.splitlines() if ln.startswith("# ")), "")
        return [cmd("memit", "add", title, "--tag", tag)] if title else []

    return Built({"url": u, "tag": tag}, [cmd("readit", u)], then_fn=save)


DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def note_date(out: str) -> str | None:
    for ln in out.splitlines():
        if ln.startswith("  "):
            m = DATE_RE.search(ln)
            if m:
                return m.group(0)
    return None


def note_id(out: str) -> str | None:
    m = re.match(r"\s*(\d+)\s", out)
    return m.group(1) if m else None


@intent("ch.note_days", "memit", ("find", "diff"), "ch", 2, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng, dated=True)
    return Built(
        {"key": t.key},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("dateit", "diff", "today", d)] if (d := note_date(out)) else [],
    )


@intent("ch.note_weekday", "memit", ("find", "info"), "ch", 2, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng, dated=True)
    return Built(
        {"key": t.key},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("dateit", "info", d)] if (d := note_date(out)) else [],
    )


@intent("ch.note_before", "memit", ("find", "add"), "ch", 1, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng, dated=True)
    return Built(
        {"key": t.key},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("dateit", "add", d, "-1w"), cmd("dateit", "add", d, "-7d")] if (d := note_date(out)) else [],
    )


@intent("ch.find_forget", "memit", ("find", "forget"), "ch", 2, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng)
    return Built(
        {"key": t.key},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("memit", "forget", i)] if (i := note_id(out)) else [],
    )


@intent("ch.find_show", "memit", ("find", "show"), "ch", 1, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng)
    return Built(
        {"key": t.key},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("memit", "show", i)] if (i := note_id(out)) else [],
    )


@intent("ch.find_update", "memit", ("find", "update"), "ch", 1, kind="chain")
def _(rng, split):
    t, notes, setup = target_notes(rng)
    new = note_text_pick(rng).text
    return Built(
        {"key": t.key, "text": new},
        [cmd("memit", "find", t.key)],
        setup=setup,
        then_fn=lambda first, out: [cmd("memit", "update", i, new)] if (i := note_id(out)) else [],
    )


SECOND_TOOL = {
    "ch.ft_read": "readit", "ch.ws_read": "readit", "ch.ws_read_nth": "readit", "ch.read_save": "memit",
    "ch.note_days": "dateit", "ch.note_weekday": "dateit", "ch.note_before": "dateit",
    "ch.find_forget": "memit", "ch.find_show": "memit", "ch.find_update": "memit",
}


# ---- recovering ---------------------------------------------------------------------------------------------------


def search_hint(first: str, out: str) -> list[str]:
    m = re.search(r"(web_search [^\n]*?)\s*(?:\n|$)", out)
    return [m.group(1)] if m else []


@intent("rc.read_gone", "readit", (), "rc", 4, kind="recover")
def _(rng, split):
    which = rng.choice(["404", "403", "js", "pdf", "404", "403"])
    base = fakeweb.SPECIAL_URLS[which]
    if which in ("404", "403"):
        slug = rng.choice(PL.URL_SLUGS)
        base = base.rsplit("/", 1)[0] + "/" + slug
    u = base
    return Built({"url": u}, [cmd("readit", u)], then_fn=search_hint, then_answer=True)


@intent("rc.search_empty", "web_search", (), "rc", 2, kind="recover")
def _(rng, split):
    suffixes = ["tips", "guide", "2027", "explained", "for beginners", "history", "cost", "review", "checklist", "examples", "near me", "reddit"]
    for _ in range(600):
        cand = f"{query_pick(rng, split)} {rng.choice(suffixes)}"
        if fakeweb.is_empty_query(cand):
            return Built({"query": cand}, [cmd("web_search", cand)], then_answer=True)
    raise RuntimeError("no empty query found")


@intent("rc.topic_empty", "fetch_trending", (), "rc", 1, kind="recover")
def _(rng, split):
    suffixes = ["startups", "festival", "trends", "kits", "records", "weekend", "prices", "recalls", "awards", "rumors"]
    for _ in range(900):
        cand = f"{topic_pick(rng, split)} {rng.choice(suffixes)}"
        if fakeweb.is_empty_topic(cand):
            return Built({"topic": cand}, [cmd("fetch_trending", cand)], then_answer=True)
    raise RuntimeError("no empty topic found")


@intent("rc.note_missing", "memit", (), "rc", 1, kind="recover")
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(2, 6))
    i = len(notes) + rng.randint(1, 9)
    return Built({"id": i}, [cmd("memit", "show", i)], setup=setup, then_fn=lambda f, o: [cmd("memit", "list")], then_answer=True)


@intent("rc.forget_missing", "memit", (), "rc", 1, kind="recover")
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(2, 6))
    i = len(notes) + rng.randint(1, 9)
    return Built({"id": i}, [cmd("memit", "forget", i)], setup=setup, then_fn=lambda f, o: [cmd("memit", "list")], then_answer=True)


@intent("rc.find_none", "memit", (), "rc", 1, kind="recover")
def _(rng, split):
    notes, setup = setup_notes(rng, rng.randint(2, 7))
    for _ in range(50):
        key = rng.choice(["umbrella", "tax return", "birthday gift", "gym", "lease", "vet", "warranty", "insurance", "ferry", "anniversary"])
        if not any(w in n.text.lower() for n in notes for w in key.split()):
            return Built({"key": key}, [cmd("memit", "find", key)], setup=setup, then_answer=True)
    raise RuntimeError("no missing key found")


# ---- follow-up questions answered from the output already shown ------------------------------------------------

FOLLOW_Q: dict[str, list[str]] = {
    "ft": ["which of those is the newest?", "who published the first one?", "how many stories did that list?", "give me the link to the second one again", "which story is the oldest?"],
    "ws": ["which site is the first result from?", "how many results was that?", "what's the address of the second one again?", "what does the snippet of the first result say?"],
    "rd": ["who wrote it?", "what's the headline?", "when was it published?", "which outlet is it from?"],
    "dt_add": ["which weekday is that?", "what day of the week does that land on?", "is that on a weekend?"],
    "dt_now": ["what's the offset from UTC there?", "which day of the week is it there?", "what's the zone abbreviation?"],
    "dt_diff": ["how many weeks is that?", "and in months and days?"],
    "mm": ["which tags does it have?", "when did I save it?", "how many notes was that?"],
}
FOLLOW_INTENTS = {
    "ft.topic": "ft", "ft.count": "ft", "ws.query": "ws", "ws.count": "ws", "rd.url": "rd",
    "dt.add_days": "dt_add", "dt.add_weeks": "dt_add", "dt.add_months": "dt_add", "dt.add_bd": "dt_add",
    "dt.now_zone": "dt_now", "dt.diff": "dt_diff", "dt.diff_until": "dt_diff", "mm.find": "mm", "mm.list": "mm",
}


# ---- the generator ------------------------------------------------------------------------------------------------


@dataclass
class Plan:
    """A drawn conversation before execution."""

    intent: str
    kind: str  # single, chain, continue, recover, followup, notool, unsupported
    tool: str  # tool of the first call, or "" for no call
    flags: tuple[str, ...]
    request: str
    family: str
    setup: list[str]
    reference: list[str]
    then_fn: ThenFn | None = None
    then_answer: bool = False
    followup: str | None = None
    answer: str | None = None  # fixed final answer, when no sampling is wanted
    group: str = ""


def phrase_sets(name: str) -> dict[str, list[int]]:
    """Which phrasings each split may use.

    A third of an intent's phrasings (at least four) are held out of training. Test uses only those, so none of its
    phrasings was seen in training; validation uses them plus half as many training phrasings, which keeps its reuse
    of training phrasings at or below a third.
    """
    n = len(PHRASINGS[name])
    order = list(range(n))
    random.Random(f"phrase-split:{name}").shuffle(order)
    held = max(4, n // 3)
    held_idx, train_idx = order[:held], order[held:]
    return {"train": train_idx, "valid": held_idx + train_idx[: held // 2], "test": held_idx}


def lower_first(text: str) -> str:
    if len(text) > 1 and (text[1].isupper() or text[:2] in ("I'", "I ")):
        return text
    return text[0].lower() + text[1:]


def decorate(rng: random.Random, text: str) -> str:
    if rng.random() < 0.35:
        prefix = rng.choice(DECOR_PREFIX)
        text = (prefix + lower_first(text) if prefix else text) + rng.choice(DECOR_SUFFIX)
    return text


class Generator:
    """Draws plans for one split; every request it returns is new to ``used``."""

    def __init__(self, split: str, seed: int, used: set[str], blocker: Callable[[str], bool] | None = None):
        self.split, self.rng, self.used, self.blocker = split, random.Random(f"{split}-{seed}"), used, blocker
        self.by_group: dict[str, list[Intent]] = {}
        for it in INTENTS.values():
            self.by_group.setdefault(it.group, []).append(it)

    def pick_intent(self, group: str, kinds: tuple[str, ...] | None = None) -> Intent:
        pool = [i for i in self.by_group[group] if kinds is None or i.kind in kinds]
        return self.rng.choices(pool, weights=[i.weight for i in pool])[0]

    def plan(self, it: Intent, followup_kind: str | None = None) -> Plan | None:
        rng = self.rng
        built = it.build(rng, self.split)
        idx = rng.choice(phrase_sets(it.name)[self.split])
        request = decorate(rng, PHRASINGS[it.name][idx].format(**built.fields))
        if request in self.used or (self.blocker and self.blocker(request)):
            return None
        plan = Plan(
            intent=it.name,
            kind=it.kind,
            tool=it.tool,
            flags=it.flags,
            request=request,
            family=f"{self.split}-{it.name}-{idx}",
            setup=built.setup,
            reference=built.refs,
            then_fn=built.then_fn,
            then_answer=built.then_answer,
            followup=built.followup,
            answer=built.answer,
            group=it.group,
        )
        if followup_kind:
            question = rng.choice(FOLLOW_Q[followup_kind])
            if self.blocker and self.blocker(question):
                return None
            plan.kind, plan.followup, plan.then_answer = "followup", question, True
            plan.family += "-follow"
        self.used.add(request)
        return plan

    def draw(self, group: str, kinds: tuple[str, ...] | None = None, followup: bool = False) -> Plan:
        for _ in range(400):
            if followup:
                name = self.rng.choice(sorted(FOLLOW_INTENTS))
                plan = self.plan(INTENTS[name], FOLLOW_INTENTS[name])
            else:
                plan = self.plan(self.pick_intent(group, kinds))
            if plan:
                return plan
        raise RuntimeError(f"could not draw a new request for {group}")
