"""The coverage supplement: first calls that exercise EVERY flag and subcommand of the five tools, asked for in many ways.

Round one's adapter invented flags when a request was worded unlike training or used an option training barely covered.
The supplement draws conversations so that each (tool, flag) and each subcommand is the first call of at least 60 training
conversations, alone and in sensible pairs. A request is composed from a task core ("read {url}"), one or two option
wordings (wordings.py, 20 or more per option, none of them the flag's own name) and a carrier sentence. A quarter of the
wordings, carriers and cores are held out of training; test uses only those. About a fifth of the conversations need no
call: lookalikes (a question that mentions notes, dates or links but needs no tool) and things no tool can do (send,
call, open a local file, set an alarm).
"""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

import fakeweb
import pools as PL
import tasks as T
import tools
from callsig import flag_names, split_call
from phrasings import w as lines
from tasks import Plan, cmd, join_and
from wordings import CARRIERS, WORDINGS

ACTIVE: dict[str, object] = {}  # a later round swaps in its own cores, wordings and carriers (see using())


def active_cores() -> dict[str, list[str]]:
    return ACTIVE.get("cores") or CORES  # type: ignore[return-value]


def active_carriers() -> list[str]:
    return ACTIVE.get("carriers") or CARRIERS  # type: ignore[return-value]


def active_wordings() -> dict[str, list[str]]:
    return ACTIVE.get("wordings") or WORDINGS  # type: ignore[return-value]


class using:
    """``with using(cores=..., wordings=..., carriers=...)``: the builders in this module draw from these instead."""

    def __init__(self, **kw: object):
        self.kw, self.saved = kw, {}

    def __enter__(self):
        self.saved = dict(ACTIVE)
        ACTIVE.update(self.kw)

    def __exit__(self, *exc):
        ACTIVE.clear()
        ACTIVE.update(self.saved)

SPLITS2 = {"train": (2400, 20271125), "valid": (200, 20271126), "test": (200, 20271127)}
TARGET = 60  # first-call conversations per (tool, flag) and per subcommand in the supplement's training split
GOAL = 72  # what the generator aims for, for margin
NO_CALL_SHARE = 0.20
HELP_FLAGS = ("h", "help")  # required at TARGET each over all five tools together, not per tool (see README)


# ---- splits of the wordings, carriers and cores ---------------------------------------------------------------------


def held_out(items: list[str], key: str) -> list[str]:
    """A quarter of the list (at least four where it has 16 or more), chosen by a stable shuffle."""
    order = list(range(len(items)))
    random.Random(f"held:{key}").shuffle(order)
    return [items[i] for i in order[: max(2, len(items) // 4)]]


def usable(items: list[str], key: str, split: str) -> list[str]:
    """train: the rest; test: the held-out quarter only; valid: the held-out quarter plus half as many training ones."""
    held = held_out(items, key)
    rest = [i for i in items if i not in held]
    return rest if split == "train" else held if split == "test" else held + rest[: len(held) // 2]


def pick(rng: random.Random, items: list[str], key: str, split: str) -> str:
    return rng.choice(usable(items, key, split))


def cap1(text: str) -> str:
    return text[:1].upper() + text[1:]


# ---- cores: what is being asked, before any option --------------------------------------------------------------------

CORES: dict[str, list[str]] = {
    "ft": lines("""
get me the news on {x}
show headlines about {x}
what's trending in {x}
find current stories on {x}
pull up {x} news
headlines for {x}
the latest on {x}
catch me up on {x}
anything new on {x}
dig up stories about {x}
"""),
    "ws": lines("""
search the web for {x}
look up {x}
find pages about {x}
web results for {x}
search for {x}
dig up information on {x}
find me sources on {x}
run a web search on {x}
what can I find online about {x}
look around the web for {x}
"""),
    "rd": lines("""
read {x}
open {x}
show me {x}
pull up {x}
get the text of {x}
go through {x}
fetch {x}
load {x}
grab the page {x}
bring up the article at {x}
"""),
    "help": lines("""
Regarding {x}:
For the {x} tool:
Quick {x} question:
About {x}:
On the {x} command:
Question about {x}:
{x} - one thing:
Back to {x}:
Concerning my {x} program:
Okay, {x}:
For {x}, then:
Thinking about {x}:
"""),
    "dt.now": lines("""
tell me the current date and time
what's the time now
give me the clock reading
what's the date and time right now
check the time
"""),
    "dt.convert": lines("""
convert {x}
work out what {x} becomes
translate the time {x}
adjust {x}
re-express {x}
change {x}
"""),
    "dt.add": lines("""
what's the date {x}
work out the date {x}
find the date {x}
tell me the date {x}
calculate the date {x}
which date is {x}
"""),
    "dt.diff": lines("""
work out the gap between {x}
how far apart are {x}
measure the distance between {x}
tell me the difference between {x}
compare {x}
how long lies between {x}
"""),
    "dt.info": lines("""
give me the calendar details for {x}
tell me about the date {x}
what can you tell me about {x}
describe the date {x}
look up facts about {x}
calendar facts for {x}
"""),
    "dt.nth": lines("""
find {x}
what date is {x}
work out {x}
tell me the date of {x}
which day is {x}
locate {x}
"""),
    "dt.next": lines("""
find the next {x}
what's the date of the next {x}
when does the next {x} come
tell me the next {x}
which date is the next {x}
the coming {x}
"""),
    "dt.prev": lines("""
find the last {x}
what's the date of the previous {x}
when was the last {x}
tell me the previous {x}
which date was the previous {x}
the most recent {x}
"""),
    "dt.unix": lines("""
give me the unix time for {x}
what's the epoch value of {x}
convert {x} to a timestamp
turn {x} into seconds since 1970
the numeric timestamp of {x}
epoch seconds for {x}
"""),
    "dt.zones": lines("""
list the time zones matching {x}
find zone names containing {x}
which time zones match {x}
look up zones for {x}
show me zones named like {x}
search the zone list for {x}
"""),
    "mm.find": lines("""
find my notes about {x}
what did I save about {x}
look up {x} in my notes
search my notes for {x}
any notes mentioning {x}
pull up what I wrote on {x}
"""),
    "mm.list": lines("""
list my notes
show me my notes
what notes do I have
go through my saved notes
display my notes
read me back what I saved
"""),
    "mm.show": lines("""
show note {x}
open note {x}
read note {x} in full
display note {x}
let me see note {x}
bring up note {x}
"""),
    "mm.add": lines("""
save a note: {x}
remember this: {x}
jot down: {x}
note to self: {x}
make a note of this: {x}
store this: {x}
"""),
    "mm.update": lines("""
change note {id} to say: {x}
rewrite note {id} as: {x}
update note {id}: {x}
replace note {id} with: {x}
edit note {id} to read: {x}
fix note {id}: {x}
"""),
    "mm.forget": lines("""
delete note {x}
forget note {x}
remove note {x}
drop note {x}
erase note {x}
get rid of note {x}
"""),
    "mm.tags": lines("""
show my tags
what tags do I use
list the tags in my notes
which tags exist
tell me my tag counts
what labels have I used
"""),
    "mm.stats": lines("""
how many notes do I have
give me stats on my notes
summarise my notes database
how big is my notebook
note statistics, please
what does my notebook look like
"""),
}


# ---- the entry table ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    id: str
    tool: str
    sub: str  # subcommand ("" when the tool has none)
    req: tuple[str, ...] = ()  # option ids that are always asked for
    extras: tuple[str, ...] = ()  # options that may be added
    weight: int = 1
    long_page: bool = False


EXCLUSIVE = {
    "fetch_trending": [{"urls", "markdown", "json"}],
    "web_search": [{"urls", "json"}],
}
FT, WS, RD, DT, MM = "fetch_trending", "web_search", "readit", "dateit", "memit"

ENTRIES: list[Entry] = [
    # fetch_trending
    Entry("ft.n_hours", FT, "", ("n", "hours"), ("urls", "json", "markdown", "cap"), 3),
    Entry("ft.cap", FT, "", ("cap",), ("n", "hours", "urls"), 2),
    Entry("ft.markdown", FT, "", ("markdown",), ("n", "hours", "cap"), 3),
    Entry("ft.json", FT, "", ("json",), ("n", "hours", "cap"), 3),
    Entry("ft.urls", FT, "", ("urls",), ("n", "hours", "cap"), 3),
    Entry("ft.help", FT, "", ("help",), (), 1),
    # web_search
    Entry("ws.cap_n", WS, "", ("cap", "n"), ("urls", "json"), 2),
    Entry("ws.json_n", WS, "", ("json", "n"), ("cap",), 3),
    Entry("ws.urls_n", WS, "", ("urls", "n"), ("cap",), 3),
    Entry("ws.searxng", WS, "", ("searxng",), ("n", "urls", "json", "cap"), 3),
    Entry("ws.help", WS, "", ("help",), (), 1),
    # readit
    Entry("rd.offset", RD, "", ("offset",), ("links", "json"), 3, True),
    Entry("rd.offset_cap", RD, "", ("offset", "cap"), ("links", "json"), 2, True),
    Entry("rd.links_cap", RD, "", ("links", "cap"), ("json",), 2),
    Entry("rd.json_cap", RD, "", ("json", "cap"), (), 2),
    Entry("rd.links", RD, "", ("links",), ("offset",), 2, False),
    Entry("rd.json", RD, "", ("json",), (), 2),
    Entry("rd.grep_alt", RD, "", ("grep_alt",), ("ctx", "ctx0", "case", "cap", "json"), 3),
    Entry("rd.grep_c0", RD, "", ("grep", "ctx0"), ("case", "cap"), 2),
    Entry("rd.grep_c", RD, "", ("grep", "ctx"), ("case", "cap", "json"), 3),
    Entry("rd.grep_case", RD, "", ("grep", "case"), ("ctx", "ctx0", "cap"), 3),
    Entry("rd.grep_cap", RD, "", ("grep", "cap"), ("ctx",), 1),
    Entry("rd.help", RD, "", ("help",), (), 1),
    # dateit
    Entry("dt.now_tz", DT, "now", ("tz",), ("json",), 2),
    Entry("dt.now_json", DT, "now", ("json",), ("tz",), 1),
    Entry("dt.convert", DT, "convert", ("convert",), ("json",), 3),
    Entry("dt.add_tz", DT, "add", ("tz",), ("json",), 2),
    Entry("dt.add_json", DT, "add", ("json",), ("tz",), 1),
    Entry("dt.add", DT, "add", (), (), 1),
    Entry("dt.diff_unit", DT, "diff", ("unit",), ("tz", "json"), 4),
    Entry("dt.diff_tz", DT, "diff", ("tz",), ("unit", "json"), 1),
    Entry("dt.diff", DT, "diff", (), ("json",), 1),
    Entry("dt.info_tz", DT, "info", ("tz",), ("json",), 2),
    Entry("dt.info_json", DT, "info", ("json",), ("tz",), 1),
    Entry("dt.info", DT, "info", (), (), 1),
    Entry("dt.nth_json", DT, "nth", ("json",), (), 1),
    Entry("dt.nth", DT, "nth", (), (), 2),
    Entry("dt.next_from", DT, "next", ("from_date",), ("tz", "json"), 2),
    Entry("dt.next_tz", DT, "next", ("tz",), ("json",), 1),
    Entry("dt.next", DT, "next", (), ("json",), 1),
    Entry("dt.prev_from", DT, "prev", ("from_date",), ("tz", "json"), 2),
    Entry("dt.prev_tz", DT, "prev", ("tz",), ("json",), 1),
    Entry("dt.prev", DT, "prev", (), ("json",), 1),
    Entry("dt.unix_tz", DT, "unix", ("tz",), ("json",), 2),
    Entry("dt.unix_json", DT, "unix", ("json",), ("tz",), 1),
    Entry("dt.unix", DT, "unix", (), (), 1),
    Entry("dt.zones_offset", DT, "zones", ("offset_items",), ("limit", "n", "count", "cap", "json"), 2),
    Entry("dt.zones_limit", DT, "zones", ("limit",), ("offset_items", "cap", "json"), 1),
    Entry("dt.zones_n", DT, "zones", ("n",), ("offset_items", "cap", "json"), 1),
    Entry("dt.zones_count", DT, "zones", ("count",), ("offset_items", "cap", "json"), 2),
    Entry("dt.zones_cap", DT, "zones", ("cap",), ("limit", "n", "count", "offset_items", "json"), 2),
    Entry("dt.zones", DT, "zones", (), ("json",), 1),
    Entry("dt.help", DT, "", ("help",), (), 1),
    # memit
    Entry("mm.add_tag", MM, "add", ("tag",), ("about", "json"), 2),
    Entry("mm.add_about", MM, "add", ("about",), ("tag", "json"), 2),
    Entry("mm.add_json", MM, "add", ("json",), ("tag", "about"), 1),
    Entry("mm.add", MM, "add", (), (), 1),
    Entry("mm.find_tag", MM, "find", ("tag",), ("about", "since", "limit", "n", "offset", "cap", "json"), 3),
    Entry("mm.find_about", MM, "find", ("about",), ("tag", "since", "limit", "n", "cap", "json"), 3),
    Entry("mm.find_since", MM, "find", ("since",), ("tag", "about", "limit", "n", "cap", "json"), 3),
    Entry("mm.find_limit", MM, "find", ("limit",), ("tag", "about", "since", "offset", "cap", "json"), 2),
    Entry("mm.find_n", MM, "find", ("n",), ("tag", "about", "since", "offset", "cap", "json"), 2),
    Entry("mm.find_offset", MM, "find", ("offset_items",), ("limit", "n", "cap", "json"), 3),
    Entry("mm.find_cap", MM, "find", ("cap",), ("limit", "n", "json"), 1),
    Entry("mm.find_json", MM, "find", ("json",), ("limit", "n", "tag"), 1),
    Entry("mm.find", MM, "find", (), (), 1),
    Entry("mm.list_tag", MM, "list", ("tag",), ("about", "since", "limit", "n", "offset", "cap", "json"), 3),
    Entry("mm.list_about", MM, "list", ("about",), ("tag", "since", "limit", "n", "cap", "json"), 3),
    Entry("mm.list_since", MM, "list", ("since",), ("tag", "about", "limit", "n", "cap", "json"), 3),
    Entry("mm.list_limit", MM, "list", ("limit",), ("tag", "about", "since", "offset", "cap", "json"), 2),
    Entry("mm.list_n", MM, "list", ("n",), ("tag", "about", "since", "offset", "cap", "json"), 2),
    Entry("mm.list_offset", MM, "list", ("offset_items",), ("limit", "n", "cap", "json"), 3),
    Entry("mm.list_cap", MM, "list", ("cap",), ("limit", "n", "json"), 1),
    Entry("mm.list_json", MM, "list", ("json",), ("limit", "n", "tag"), 1),
    Entry("mm.list", MM, "list", (), (), 1),
    Entry("mm.show_offset", MM, "show", ("offset_chars",), ("cap", "json"), 2, True),
    Entry("mm.show_cap", MM, "show", ("cap",), ("offset_chars", "json"), 1, True),
    Entry("mm.show_json", MM, "show", ("json",), ("cap",), 1),
    Entry("mm.show", MM, "show", (), (), 1),
    Entry("mm.update_tag", MM, "update", ("tag",), ("about", "json"), 2),
    Entry("mm.update_about", MM, "update", ("about",), ("tag", "json"), 2),
    Entry("mm.update_json", MM, "update", ("json",), ("tag", "about"), 1),
    Entry("mm.update", MM, "update", (), (), 1),
    Entry("mm.forget_json", MM, "forget", ("json",), (), 1),
    Entry("mm.forget", MM, "forget", (), (), 2),
    Entry("mm.tags_offset", MM, "tags", ("offset_items",), ("cap", "json"), 1),
    Entry("mm.tags_cap", MM, "tags", ("cap",), ("offset_items", "json"), 1),
    Entry("mm.tags_json", MM, "tags", ("json",), ("offset_items",), 1),
    Entry("mm.tags", MM, "tags", (), (), 1),
    Entry("mm.stats_json", MM, "stats", ("json",), (), 1),
    Entry("mm.stats", MM, "stats", (), (), 1),
    Entry("mm.help", MM, "", ("help",), (), 1),
]
ENTRY_BY_ID = {e.id: e for e in ENTRIES}

# option id -> the flag names (per tool) it can put in the command; groups are alternatives (spelling)
OPTION_FLAGS: dict[str, tuple[tuple[str, ...], ...]] = {
    "n": (("n",),), "hours": (("hours",),), "cap": (("max-chars",),), "urls": (("urls-only",),), "markdown": (("markdown",),),
    "json": (("json",),), "searxng": (("searxng",),), "offset": (("offset",),), "offset_chars": (("offset",),),
    "offset_items": (("offset",),), "links": (("links",),), "grep": (("grep",),), "grep_alt": (("grep",),), "ctx": (("C",),),
    "ctx0": (("C",),), "case": (("case",),), "tz": (("tz",),), "convert": (("from",), ("to",)), "from_date": (("from",),),
    "unit": (("unit",),), "limit": (("limit",),), "count": (("count",),), "since": (("since",),),
    "tag": (("tag", "tags", "t"),), "about": (("about", "subject"),), "help": (("h", "help"),),
}
UNITS = [("days", "days"), ("weeks", "weeks"), ("hours", "hours"), ("minutes", "minutes"), ("business days", "bd"), ("working days", "bd"), ("years, months and days", "ymd")]
SINCE = [("week", "7d"), ("two weeks", "2w"), ("3 days", "3d"), ("30 days", "30d"), ("48 hours", "48h"), ("12 hours", "12h")]
SEARX_URLS = ["https://searx.example", "https://search.example", "https://search.mylab.example:8080", "https://metasearch.example/searx", "http://searx.home.example:8888"]
ZONE_QUERIES = ["america", "asia", "europe", "africa", "pacific", "etc", "us", "st", "atlantic", "indian", "australia", "argentina", "antarctica", "port", "san"]
ZONE_SMALL = ["atlantic", "indian", "australia", "argentina", "antarctica", "port", "san"]
SHARED_WORDS = ["budget", "roadmap", "invoice", "survey", "garden", "lease", "recipe", "itinerary", "contract", "workshop"]
SHARED_NOTES = [
    "{W} review with {p} on {d}", "Send the {w} figures to {p} by {d}", "{W} draft lives in the {c} folder", "{p} owes me an update on the {w}",
    "Reminder: the {w} deadline moved to {d}", "Ask {p} whether the {w} changed", "The {w} notes from {pl} are on the shared drive",
    "{W} costs {n} dollars a month", "Print the {w} for the {pl} meeting", "{p} wants a second look at the {w}",
]
COLORS = ["blue", "green", "red", "yellow", "grey", "orange"]
SMALL_TAGS = ["work", "urgent", "home", "ideas", "later", "travel", "money", "family", "health", "errands"]


# ---- context: the core request and what it refers to ---------------------------------------------------------------------


class Ctx(dict):
    pass


def spell(counts: Counter, tool: str, names: tuple[str, ...], rng: random.Random) -> str:
    """The spelling of a flag that is used least so far (ties at random)."""
    low = min(counts[(tool, n)] for n in names)
    return rng.choice([n for n in names if counts[(tool, n)] == low])


def flag_token(name: str, rng: random.Random, tool: str) -> str:
    if len(name) == 1:
        return f"-{name}"
    if name == "n" and tool in (FT, WS):
        return "-n" if rng.random() < 0.85 else "--n"
    return f"--{name}"


def make_ctx(rng: random.Random, split: str, e: Entry) -> Ctx:
    c = Ctx(tool=e.tool, sub=e.sub, setup=[], pos=[])
    t = e.tool
    if "help" in e.req:
        c.update(core=pick(rng, active_cores()["help"], "help", split).format(x=t), pos=[], head=[t])
        return c
    if t == FT:
        k = rng.choices([1, 2, 3], [6, 3, 1])[0]
        topics = []
        while len(topics) < k:
            x = T.topic_pick(rng, split, multi=(k == 1 and rng.random() < 0.15))
            if x not in topics:
                topics.append(x)
        c.update(topics=topics, pos=topics, head=[t], core=pick(rng, active_cores()["ft"], "ft", split).format(x=join_and(topics)))
    elif t == WS:
        qy = T.query_pick(rng, split)
        c.update(query=qy, pos=[qy] if rng.random() < 0.7 else qy.split(), head=[t], core=pick(rng, active_cores()["ws"], "ws", split).format(x=qy))
    elif t == RD:
        u = PL.LONG_URLS.pick(rng, split) if e.long_page or rng.random() < 0.5 else T.url_pick(rng, split)
        c.update(url=u, pos=[u], head=[t], core=pick(rng, active_cores()["rd"], "rd", split).format(x=u))
    elif t == DT:
        dt_ctx(c, rng, split, e)
    else:
        mm_ctx(c, rng, split, e)
    return c


def dt_ctx(c: Ctx, rng: random.Random, split: str, e: Entry) -> None:
    sub, key = e.sub, f"dt.{e.sub}"
    head = [DT, sub]
    if sub == "now":
        x = ""
    elif sub == "convert":
        day_text, day_cmd = PL.rand_date(rng, 3, 300).form(rng)
        clock, clock24 = T.clock_text(rng)
        c.update(pos=[f"{day_cmd} {clock24}"])
        x = f"{clock} on {day_text}"
    elif sub == "add":
        (st, sc), (n, unit_word, u) = T.start_pick(rng), (rng.choice([3, 5, 7, 10, 14, 30, 45]), "days", "d")
        n, unit_word, u = rng.choice([(rng.randint(2, 60), "days", "d"), (rng.randint(1, 30), "weeks", "w"), (rng.randint(1, 18), "months", "m"), (rng.randint(2, 40), "business days", "bd")])
        c.update(pos=[sc, f"{n}{u}"])
        x = f"{n} {unit_word} after {st}"
    elif sub == "diff":
        a, b = PL.rand_date(rng, 3, 300), PL.rand_date(rng, 301, 760)
        (at, ac), (bt, bc) = a.form(rng), b.form(rng)
        c.update(pos=[ac, bc])
        x = f"{at} and {bt}"
    elif sub == "info":
        dt, dc = PL.rand_date(rng, 0, 900).form(rng)
        c.update(pos=[dc])
        x = dt
    elif sub == "nth":
        n, ordinal = rng.choice(PL.ORDINALS)
        wd, month, year = rng.choice(PL.WEEKDAYS), rng.randint(1, 12), rng.choice([2027, 2028])
        c.update(pos=[n, wd, f"{year}-{month:02d}"])
        x = f"the {ordinal} {wd.title()} of {PL.MONTHS[month - 1]} {year}"
    elif sub in ("next", "prev"):
        wd = rng.choice(PL.WEEKDAYS)
        c.update(pos=[wd])
        x = wd.title()
    elif sub == "unix":
        dt, dc = PL.rand_date(rng, 0, 900).form(rng)
        c.update(pos=[dc])
        x = dt
    else:  # zones
        qy = rng.choice(ZONE_QUERIES if any(k in e.req for k in ("limit", "n", "count", "offset_items", "cap")) else ZONE_SMALL)
        c.update(pos=[qy])
        x = f'"{qy}"'
    c.update(head=head, core=pick(rng, active_cores()[key], key, split).format(x=x))


def shared_notes(rng: random.Random, word: str, k: int) -> list[PL.NoteSpec]:
    texts: dict[str, PL.NoteSpec] = {}
    people = [PL.person(rng) for _ in range(3)]
    while len(texts) < k:
        text = rng.choice(SHARED_NOTES).format(
            W=word.title(), w=word, p=rng.choice(people), d=PL.rand_date(rng, 4, 300).iso, c=rng.choice(COLORS), pl=rng.choice(PL.L.PLACES) if hasattr(PL, "L") else "town", n=rng.randint(3, 90)
        )
        tags = tuple(sorted(rng.sample(SMALL_TAGS, rng.choice([1, 2]))))
        texts.setdefault(text, PL.NoteSpec(text, tags, rng.choice(people) if rng.random() < 0.8 else "", word))
    out = list(texts.values())
    if not out[0].about:
        out[0] = PL.NoteSpec(out[0].text, out[0].tags, people[0], word)
    return out


def mm_ctx(c: Ctx, rng: random.Random, split: str, e: Entry) -> None:
    sub, key = e.sub, f"mm.{e.sub}"
    word = rng.choice(SHARED_WORDS)
    head = [MM, sub]
    if sub in ("find", "list", "tags", "forget", "update", "stats", "show"):
        notes = shared_notes(rng, word, rng.randint(5, 8))
        if sub == "tags":  # enough distinct tags for --offset to skip some
            notes = [PL.NoteSpec(n.text, tuple(sorted(rng.sample(SMALL_TAGS, 3))), n.about, n.key) for n in notes]
        if sub == "show" and e.long_page:
            long = " ".join(rng.choice(SHARED_NOTES).format(W=word.title(), w=word, p="Mara Voss", d="2027-02-01", c="blue", pl="Quillon", n=12) + "." for _ in range(6))
            notes[0] = PL.NoteSpec(long, notes[0].tags, notes[0].about, word)
        c.update(notes=notes, setup=[T.add_cmd(n) for n in notes], word=word)
    n_notes = len(c.get("notes", []))
    x = ""
    if sub == "find":
        c.update(pos=[word])
        x = word
    elif sub in ("show", "forget"):
        i = 1 if (sub == "show" and e.long_page) else rng.randint(1, n_notes)
        c.update(pos=[i], id=i)
        x = str(i)
    elif sub == "update":
        i, new = rng.randint(1, n_notes), T.note_text_pick(rng).text
        c.update(pos=[i, new], id=i)
        x = new
        c["core"] = pick(rng, active_cores()[key], key, split).format(id=i, x=new)
    elif sub == "add":
        n = T.savable(rng, True)
        c.update(pos=[n.text], spec=n)
        x = n.text
    if "core" not in c:
        c["core"] = pick(rng, active_cores()[key], key, split).format(x=x, id=c.get("id", ""))
    c["head"] = head
    if rng.random() < 0.1 and sub in tools.SUBCOMMAND_ALIASES[MM].values():
        alias = [a for a, s in tools.SUBCOMMAND_ALIASES[MM].items() if s == sub]
        if alias:
            c["head"] = [MM, rng.choice(alias)]


# ---- options: a wording plus the flag tokens ------------------------------------------------------------------------------


def word(rng: random.Random, split: str, key: str) -> str:
    return pick(rng, active_wordings()[key], key, split)


def opt_build(oid: str, rng: random.Random, split: str, c: Ctx, counts: Counter) -> tuple[str, list[list[object]]] | None:
    t = c["tool"]
    tok = lambda name: flag_token(name, rng, t)  # noqa: E731
    sp = lambda names: spell(counts, t, names, rng)  # noqa: E731
    if oid == "n":
        n = c.setdefault("n_value", rng.randint(1, 8))
        return word(rng, split, "count").format(n=n, m=n + 1), [[tok("n"), n]]
    if oid == "limit":
        n = rng.randint(1, 6)
        return word(rng, split, "count").format(n=n, m=n + 1), [["--limit", n]]
    if oid == "count":
        n = rng.randint(2, 8)
        return word(rng, split, "count").format(n=n, m=n + 1), [["--count", n]]
    if oid == "hours":
        need = c.get("n_value", 1)
        for _ in range(100):
            h, span = T.span_text(rng)
            if all(fakeweb.fresh_count(x, h) >= need for x in c["topics"]):
                return word(rng, split, "hours").format(span=span), [["--hours", h]]
        return None
    if oid == "cap":
        n = rng.choice([200, 300, 400, 500, 600, 800, 1000, 1500, 2000])
        return word(rng, split, "cap").format(n=n), [["--max-chars", n]]
    if oid in ("urls", "markdown", "json"):
        flag = {"urls": "--urls-only", "markdown": "--markdown", "json": "--json"}[oid]
        return word(rng, split, oid).format(), [[flag]]
    if oid == "searxng":
        u = rng.choice(SEARX_URLS)
        return word(rng, split, "searxng").format(url=u), [["--searxng", u]]
    if oid in ("offset", "offset_chars"):
        if t == RD:
            n = rng.randint(100, 6000)
            return word(rng, split, "offset_chars").format(n=n), [["--offset", n]]
        if t == MM and c["sub"] == "show":
            n = rng.randint(5, 60)
            return word(rng, split, "offset_chars").format(n=n), [["--offset", n]]
    if oid == "offset_items":
        n = rng.randint(1, 3)
        return word(rng, split, "offset_items").format(n=n, m=n + 1), [["--offset", n]]
    if oid == "links":
        return word(rng, split, "links").format(), [["--links"]]
    if oid in ("grep", "grep_alt"):
        f = fakeweb.build_page(c["url"]).facts
        pool = [f["person"], f["date"], f["count"], f["percent"], f["org"]]
        if oid == "grep":
            p = rng.choice(pool)
            c["pattern"] = p
            return word(rng, split, "grep").format(pat=p), [["--grep", p]]
        a, b = rng.sample(pool, 2)
        c["pattern"] = f"{a}|{b}"
        return word(rng, split, "grep_alt").format(a=a, b=b), [["--grep", f"{a}|{b}"]]
    if oid == "ctx":
        n = rng.randint(1, 5)
        return word(rng, split, "ctx").format(c=n), [["-C", n]]
    if oid == "ctx0":
        return word(rng, split, "ctx0").format(), [["-C", 0]]
    if oid == "case":
        return word(rng, split, "case").format(), [["--case"]]
    if oid == "tz":
        z = T.zone_pick(rng, split)
        return word(rng, split, "tz").format(zone=z), [["--tz", z]]
    if oid == "convert":
        a, b = T.zone_pick(rng, split), T.zone_pick(rng, split)
        while b == a:
            b = T.zone_pick(rng, split)
        flags = [["--from", a], ["--to", b]]
        return word(rng, split, "convert").format(a=a, b=b), flags
    if oid == "from_date":
        d, dc = PL.rand_date(rng, 3, 500).form(rng)
        return word(rng, split, "from_date").format(d=d), [["--from", dc]]
    if oid == "unit":
        uw, u = rng.choice(UNITS)
        return word(rng, split, "unit").format(unit_word=uw), [["--unit", u]]
    if oid == "since":
        span, age = rng.choice(SINCE)
        return word(rng, split, "since").format(span=span), [["--since", age]]
    if oid == "tag":
        name = sp(("tag", "tags", "t"))
        if c["sub"] in ("add", "update"):
            tags = sorted(rng.sample(SMALL_TAGS, rng.choice([1, 2])))
            return word(rng, split, "tag").format(tag=join_and(tags)), [[tok(name), ",".join(tags)]]
        tag = rng.choice(c["notes"][0].tags)
        return word(rng, split, "tag").format(tag=tag), [[tok(name), tag]]
    if oid == "about":
        name = sp(("about", "subject"))
        if c["sub"] in ("add", "update"):
            a = PL.person(rng)
        else:
            a = c["notes"][0].about
            if not a:
                return None
        return word(rng, split, "about").format(about=a), [[tok(name), a]]
    if oid == "help":
        name = sp(("h", "help"))
        return word(rng, split, "help").format(), [[tok(name)]]
    return None


def option_keys(oid: str) -> list[tuple[str, ...]]:
    return list(OPTION_FLAGS[oid])


def entry_keys(e: Entry, ids: tuple[str, ...]) -> list[tuple[str, tuple[str, ...]]]:
    return [(e.tool, names) for oid in ids for names in OPTION_FLAGS[oid]]


def deficit(counts: Counter, tool: str, names: tuple[str, ...], goal: int) -> int:
    return sum(max(0, goal - counts[(tool, n)]) for n in names)


# ---- building a plan ---------------------------------------------------------------------------------------------------------


IMPERATIVE_STARTS = set(
    "get show find pull search look run dig catch read open fetch load grab bring go convert work translate adjust re-express change tell "
    "calculate measure compare give describe list save remember jot make store rewrite update edit fix replace delete forget remove drop erase "
    "check display locate".split()
)


def needs_imperative(carrier: str) -> bool:
    return any(m in carrier for m in ("Please {core}", "you {core}", "{Core} for me", "Hey, {core}", "kind as to {core}"))


def compose_request(rng: random.Random, split: str, core: str, texts: list[str]) -> str:
    opt = texts[0] if len(texts) == 1 else f"{texts[0]} and {texts[1]}" if len(texts) == 2 else f"{texts[0]}, {texts[1]} and {texts[2]}"
    imperative = core.split()[0].lower().strip(",") in IMPERATIVE_STARTS
    allowed = [c for c in usable(active_carriers(), "carriers", split) if imperative or not needs_imperative(c)]
    carrier = rng.choice(allowed)
    return carrier.format(core=core, Core=cap1(core), opt=opt, Opt=cap1(opt))


def assemble(rng: random.Random, c: Ctx, groups: list[list[object]]) -> list[str]:
    """Command lines: the canonical one (random order) and the plain order."""
    rng.shuffle(groups)
    head, pos = c["head"], c["pos"]
    flat = [t for g in groups for t in g]
    free = c["tool"] in (FT, WS, RD)
    canon = cmd(*head, *flat, *pos) if free and rng.random() < 0.4 else cmd(*head, *pos, *flat)
    plain = cmd(*head, *pos, *flat)
    return T.uniq([canon, plain])


def build_plan(e: Entry, rng: random.Random, split: str, counts: Counter, goal: int) -> Plan | None:
    c = make_ctx(rng, split, e)
    ids = list(e.req)
    if e.req == ("help",):
        built = opt_build("help", rng, split, c, counts)
        assert built
        texts, groups = [built[0]], built[1]
    else:
        extras = list(e.extras)
        rng.shuffle(extras)
        extras.sort(key=lambda x: -sum(deficit(counts, e.tool, names, goal) for names in OPTION_FLAGS[x]))
        want = rng.choices([0, 1, 2], [2, 5, 3])[0]
        chosen = list(ids)
        for x in extras:
            if len(chosen) - len(ids) >= want:
                break
            if x in chosen or (x == "offset" and not e.long_page):
                continue
            if any(x in grp and any(y in grp for y in chosen) for grp in EXCLUSIVE.get(e.tool, [])):
                continue
            if x in ("ctx", "ctx0") and ("ctx" in chosen or "ctx0" in chosen):
                continue
            if x in ("ctx", "ctx0", "case") and not any(g in chosen for g in ("grep", "grep_alt")):
                continue
            if x in ("limit", "n", "count") and any(y in chosen for y in ("limit", "n", "count")):
                continue
            chosen.append(x)
        if e.tool == FT and "n" in chosen:
            chosen.remove("n")
            chosen.insert(0, "n")  # n first: hours needs the count
        texts, groups = [], []
        for oid in chosen:
            built = opt_build(oid, rng, split, c, counts)
            if built is None:
                if oid in ids:
                    return None
                continue
            texts.append(built[0])
            groups += built[1]
    refs = assemble(rng, c, [list(g) for g in groups])
    core = c["core"]
    if e.req == ("help",):
        request = f"{core} {texts[0][:1].lower() + texts[0][1:]}"
    else:
        request = core if not texts else compose_request(rng, split, core, texts)
    return Plan(
        intent=e.id, kind="single", tool=e.tool, flags=(), request=request, family=f"{split}-{e.id}", setup=c["setup"], reference=refs, group="s2",
    )


# ---- requests that need no call ----------------------------------------------------------------------------------------------

LOOKALIKE = lines("""
what does the abbreviation {abbr} stand for?
explain the difference between {a} and {b}
give me a tip for writing a good {thing}
is {weekday} a weekday or a weekend day?
how many hours are in {n} days?
how many days are in {n} weeks?
rewrite this note so it reads better: {text}
make this headline shorter: {text}
summarise in one sentence: {text}
turn this into a polite message: {text}
what would be a good word to describe {text}?
how should I organise my notes about {topic}?
suggest a short title for a note that says: {text}
what is the difference between a note and a memo?
write a short reminder to myself about {topic}
why do people keep a diary of {topic}?
explain what a time zone is, in two sentences
what does it mean to search the web for {topic}?
give me three words people use when they talk about {topic}
how would you describe the idea of {topic} to a child?
""")
ABBRS = ["URL", "RSS", "UTC", "ISO", "API", "HTTP", "PDF", "CSV", "HTML", "GPS"]
PAIRS = [("a note", "a memo"), ("a headline", "a title"), ("searching", "browsing"), ("a link", "an address"), ("a timestamp", "a date"), ("a tag", "a label"), ("a topic", "a subject"), ("a query", "a keyword"), ("a page", "a site"), ("a deadline", "a due date")]
THINGS = ["note to self", "search query", "headline", "subject line", "meeting agenda", "calendar entry", "to-do list", "reminder"]
INLINE = [
    "the ferry timetable changed again and nobody told the riders", "bring the blue folder to the Thursday meeting", "tomorrow's call is moved to the afternoon",
    "the garden needs watering twice a week in summer", "call back about the lease before the end of the month", "the report is almost done but the chart is wrong",
    "buy flour, eggs and lemons for the weekend baking", "remember to thank the neighbours for the plants", "the budget review is postponed until next quarter",
    "meet at the old bridge at noon and bring the maps", "the survey results were better than expected this year", "check the roof before the autumn rains arrive",
    "the library hours are shorter on Sundays", "the train to the coast leaves early on Saturdays", "ask about the second invoice when you see her",
    "plan the route before the weekend hike", "the new schedule starts after the holidays", "send the figures once the totals are checked",
]
WEEKDAYS_T = [d.title() for d in PL.WEEKDAYS]
NOCAN = lines("""
please {a}
can you {a}?
{a}
I need you to {a}
go ahead and {a}
could you {a} for me?
{a}, thanks
hey, {a}
would you mind helping me {a}?
just {a} real quick
let's {a} now
I'd like you to {a}
""")
NOCAN_ACTIONS = [
    ("send an email to {p} saying tomorrow's meeting is cancelled", "send emails"), ("call {p}", "make phone calls"), ("open the file {path}", "open files on your computer"),
    ("read my local file {path}", "read files on your computer"), ("set an alarm for {time}", "set alarms"), ("play {genre} music", "play music"),
    ("text {p} that I'm running late", "send text messages"), ("turn on the {device}", "control devices"), ("order {food} for dinner", "order food"),
    ("book me a flight to {city}", "book flights"), ("run the script {name}", "run programs on your computer"), ("delete {path}", "delete files"),
    ("take a screenshot of my desktop", "take screenshots"), ("start a {n} minute timer", "run timers"), ("post '{msg}' on my social media", "post to social media"),
    ("print {path}", "print documents"), ("save this to my desktop", "save files to your computer"), ("open the app called {name}", "open applications"),
    ("send {p} the document {path}", "send documents"), ("dial {p} and leave a message", "make phone calls"), ("copy {path} to a USB stick", "copy files"),
    ("wake me up at {time}", "set alarms"), ("pay my electricity bill", "make payments"), ("turn down the volume", "control your devices"),
]
PATHS = ["~/Documents/taxes.pdf", "/home/me/notes.txt", "C:\\Users\\me\\report.docx", "~/Desktop/photo.png", "./draft.md", "/var/log/syslog", "~/Downloads/invoice.pdf", "budget.xlsx"]
GENRES = ["jazz", "classical", "ambient", "folk", "blues", "rock", "lo-fi"]
DEVICES = ["living room lights", "kettle", "heating", "porch light", "fan", "radio"]
FOODS = ["a large pizza", "two burgers", "some noodles", "a vegetable curry", "sushi"]
CITIES = ["Lisbon", "Oslo", "Lima", "Auckland", "Nairobi", "Hanoi"]
NAMES = ["backup.sh", "cleanup.py", "deploy.sh", "report-builder", "calendar", "browser"]
TIMES = ["6 am", "7:30 am", "5 pm", "noon", "9:15 pm", "6:45 am"]
MSGS = ["lunch was great", "new post is up", "back from the hike", "meeting moved to Friday"]
REFUSALS = [
    "I can't {v}. I can search the web, read pages, work out dates and times, and keep notes for you.",
    "Sorry, I'm not able to {v}. Searching, reading a page, date and time maths and notes are what I can do.",
    "That's something I can't do: I can't {v}. I can look things up, read pages, calculate dates and manage your notes.",
    "I can't {v} from here. If it helps, I can search for information, read a page, do date maths or save a note.",
    "I don't have a way to {v}. I can search the web, read a page, handle dates and time zones, and keep your notes.",
    "No, I can't {v}. My tools cover web search, news, reading pages, dates and times, and notes.",
]


def lookalike_plan(rng: random.Random, split: str) -> tuple[str, str | None]:
    t = pick(rng, LOOKALIKE, "lookalike", split)
    n = rng.randint(2, 9)
    topic = rng.choice(PL.TOPIC_SINGLE.train + PL.TOPIC_SINGLE.held)
    a, b = rng.choice(PAIRS)
    req = t.format(abbr=rng.choice(ABBRS), a=a, b=b, thing=rng.choice(THINGS), weekday=rng.choice(WEEKDAYS_T), n=n, text=rng.choice(INLINE), topic=topic)
    answer = str(n * 24) if "hours are in" in t else str(n * 7) if "days are in" in t else None
    return req, answer


def nocan_plan(rng: random.Random, split: str) -> tuple[str, str]:
    action, verb = rng.choice(NOCAN_ACTIONS)
    a = action.format(p=rng.choice(PL.L.FIRST), path=rng.choice(PATHS), time=rng.choice(TIMES), genre=rng.choice(GENRES), device=rng.choice(DEVICES), food=rng.choice(FOODS), city=rng.choice(CITIES), name=rng.choice(NAMES), n=rng.randint(5, 45), msg=rng.choice(MSGS))
    return pick(rng, NOCAN, "nocan", split).format(a=a), rng.choice(REFUSALS).format(v=verb)


# ---- the generator ------------------------------------------------------------------------------------------------------------


class SuppGenerator:
    """Draws the supplement's plans for one split, steering the choice of entry toward whichever flag or subcommand has the
    fewest first calls so far."""

    def __init__(self, split: str, seed: int, used: set[str], blocker: Callable[[str], bool] | None, n: int):
        self.split, self.rng, self.used, self.blocker, self.n = split, random.Random(f"s2-{split}-{seed}"), used, blocker, n
        self.counts: Counter = Counter()
        self.goal = max(2, round(GOAL * n / SPLITS2["train"][0]))

    def ok(self, request: str) -> bool:
        return request not in self.used and not (self.blocker and self.blocker(request))

    def entry_deficit(self, e: Entry) -> int:
        d = sum(deficit(self.counts, e.tool, names, self.goal) for oid in e.req for names in OPTION_FLAGS[oid])
        if e.sub:
            d += max(0, self.goal - self.counts[("sub", e.tool, e.sub)])
        if "help" in e.req:  # h/help are required over all tools together
            d = sum(max(0, self.goal - self.counts[("help", x)]) for x in HELP_FLAGS) // 2
        return d

    def pick_entry(self) -> Entry:
        scored = [(self.entry_deficit(e), e) for e in ENTRIES]
        best = max(s for s, _ in scored)
        if best > 0:
            pool = [e for s, e in scored if s >= best * 0.9]
            return self.rng.choice(pool)
        return self.rng.choices(ENTRIES, weights=[e.weight for e in ENTRIES])[0]

    def count(self, p: Plan) -> None:
        tool, sub, _, _ = split_call(p.reference[0])
        if sub:
            self.counts[("sub", tool, sub)] += 1
        for name in set(flag_names(p.reference[0])):
            self.counts[(tool, name)] += 1
            if name in HELP_FLAGS:
                self.counts[("help", name)] += 1

    def uncount(self, p: Plan) -> None:
        """Take a plan that failed to run back out of the tally."""
        tool, sub, _, _ = split_call(p.reference[0])
        if sub:
            self.counts[("sub", tool, sub)] -= 1
        for name in set(flag_names(p.reference[0])):
            self.counts[(tool, name)] -= 1
            if name in HELP_FLAGS:
                self.counts[("help", name)] -= 1

    def tool_plan(self) -> Plan:
        for _ in range(500):
            e = self.pick_entry()
            try:
                p = build_plan(e, self.rng, self.split, self.counts, self.goal)
            except RuntimeError:
                p = None
            if p and self.ok(p.request):
                self.used.add(p.request)
                self.count(p)
                return p
        raise RuntimeError("could not draw a supplement request")

    def nocall_plan(self) -> Plan:
        for _ in range(500):
            if self.rng.random() < 0.5:
                req, ans = nocan_plan(self.rng, self.split)
                intent, fam = "s2.nocan", "nocan"
            else:
                req, ans = lookalike_plan(self.rng, self.split)
                intent, fam = "s2.lookalike", "lookalike"
            if self.ok(req):
                self.used.add(req)
                return Plan(intent=intent, kind="notool", tool="", flags=(), request=req, family=f"{self.split}-{fam}", setup=[], reference=[], answer=ans, group="s2")
        raise RuntimeError("could not draw a no-call request")

    def plans(self) -> list[Plan]:
        n_no = round(self.n * NO_CALL_SHARE)
        tool = [self.tool_plan() for _ in range(self.n - n_no)]
        tool = self.repair(tool)
        return tool + [self.nocall_plan() for _ in range(n_no)]

    def repair(self, plans: list[Plan]) -> list[Plan]:
        """Greedy drawing can end a few short on a flag; swap plans that only cover well-covered keys for plans that cover it."""
        floor = max(1, round(TARGET * self.n / SPLITS2["train"][0])) + (4 if self.n >= SPLITS2["train"][0] else 0)
        for _ in range(800):
            lacking = [k for k in required_keys() if self.counts[k] < floor]
            if not lacking:
                break
            key = self.rng.choice(lacking)
            entries = [e for e in ENTRIES if key in entry_cover(e)]
            safe = [i for i, p in enumerate(plans) if all(self.counts[k] > floor for k in plan_keys(p))]
            if not entries or not safe:
                break
            i = self.rng.choice(safe)
            for _ in range(50):
                new = build_plan(self.rng.choice(entries), self.rng, self.split, self.counts, self.goal)
                if new and self.ok(new.request) and key in plan_keys(new):
                    self.uncount(plans[i])
                    self.used.add(new.request)
                    self.count(new)
                    plans[i] = new
                    break
        return plans

    def replacement(self, kind: str) -> Plan:
        return self.nocall_plan() if kind == "notool" else self.tool_plan()


# ---- coverage ------------------------------------------------------------------------------------------------------------------


def required_keys() -> list[tuple[str, ...]]:
    """(tool, flag) for every flag in tools.FLAGS except -h/--help (counted over all tools together), and (sub, tool,
    subcommand) for every subcommand."""
    keys: list[tuple[str, ...]] = []
    for tool, flags in tools.FLAGS.items():
        keys += [(tool, name) for name in flags if name not in HELP_FLAGS]
    keys += [("sub", tool, s) for tool, subs in tools.SUBCOMMANDS.items() for s in subs]
    keys += [("help", x) for x in HELP_FLAGS]
    return keys


def plan_keys(p: Plan) -> set[tuple[str, ...]]:
    """The coverage keys a plan's first call counts toward."""
    tool, sub, _, _ = split_call(p.reference[0])
    keys: set[tuple[str, ...]] = {("sub", tool, sub)} if sub else set()
    for name in set(flag_names(p.reference[0])):
        keys.add((tool, name))
        if name in HELP_FLAGS:
            keys.add(("help", name))
    return keys


def entry_cover(e: Entry) -> set[tuple[str, ...]]:
    """The keys an entry's required options (and subcommand) always put in the first call (spelling alternatives: all of them)."""
    keys: set[tuple[str, ...]] = {("sub", e.tool, e.sub)} if e.sub else set()
    for oid in e.req:
        for names in OPTION_FLAGS[oid]:
            keys |= {(e.tool, n) for n in names}
            if oid == "help":
                keys |= {("help", n) for n in names}
    return keys


def coverage(plans: list[Plan]) -> Counter:
    counts: Counter = Counter()
    for p in plans:
        if not p.reference:
            continue
        tool, sub, _, _ = split_call(p.reference[0])
        if sub:
            counts[("sub", tool, sub)] += 1
        for name in set(flag_names(p.reference[0])):
            counts[(tool, name)] += 1
            if name in HELP_FLAGS:
                counts[("help", name)] += 1
    return counts


def key_label(key: tuple[str, ...]) -> str:
    if key[0] == "sub":
        return f"{key[1]} {key[2]} (subcommand)"
    if key[0] == "help":
        return f"any tool {'-h' if key[1] == 'h' else '--help'}"
    return f"{key[0]} {'-' if len(key[1]) == 1 else '--'}{key[1]}"


def coverage_table(plans: list[Plan]) -> str:
    counts = coverage(plans)
    out = ["first-call conversations per flag and subcommand (supplement training split)"]
    for key in required_keys():
        out.append(f"  {key_label(key):<44}{counts[key]:>5}{'' if counts[key] >= TARGET else '   <-- below ' + str(TARGET)}")
    return "\n".join(out)
