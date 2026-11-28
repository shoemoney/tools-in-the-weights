"""Supplement three: half of it needs no call, the rest teaches quoting, the right flag for each tool, and help.

What round two's adapter did wrong: it called tools (and saved notes) where none was asked for; its rejected calls were
unquoted values with spaces (``dateit diff 2026-12-02 10:15 ...``), compound durations split apart (``1y 2m``), borrowed
flags (``fetch_trending --limit``) and misspelt names. This set draws

  * 50% requests that need no call (nocall3.py),
  * quoted values: date-times with a space, multi-word values, compound durations as one token in every combination and in
    every unit, a time zone option on every dateit subcommand that takes one,
  * "the right flag for this tool": the same everyday words for an idea (a count, a cap on output, a subject or topic
    filter, links only, a search inside the text, skipping ahead), asked of every tool that has it,
  * `-h` / `--help` for each of the five tools and every dateit and memit subcommand.

Required counts (first call, supplement training split): each (idea, tool) 30, each help target 10 (both spellings used),
80 first calls with a quoted argument that has a space, 60 with a compound duration of two or more parts, and every
duration unit and zone option 10.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Callable

import fakeweb
import nocall3
import pools as PL
import supplement as S
import tasks as T
import tools
import world as W
from callsig import split_call
from phrasings import w as lines
from tasks import Plan, cmd
from wordings import WORDINGS

SPLITS3 = {"train": (1800, 20281125), "valid": (150, 20281126), "test": (150, 20281127)}
NO_CALL_SHARE = 0.50
FT, WS, RD, DT, MM = S.FT, S.WS, S.RD, S.DT, S.MM
TARGET_IDEA, TARGET_HELP, TARGET_QUOTED, TARGET_COMPOUND, TARGET_UNIT, TARGET_TZ = 30, 10, 80, 60, 10, 10
GOAL_FACTOR = 1.08  # draw a little above each target

# idea -> tool -> the subcommands it is asked of (the count of a tool is over all of them)
IDEAS: dict[str, dict[str, list[str]]] = {
    "count": {FT: [""], WS: [""], DT: ["zones"], MM: ["find", "list"]},
    "cap": {FT: [""], WS: [""], RD: [""], DT: ["zones"], MM: ["find", "list", "show"]},
    "subject": {FT: [""], MM: ["list"]},
    "links": {FT: [""], WS: [""], RD: [""]},
    "search": {RD: [""], MM: ["find"], DT: ["zones"]},
    "skip": {RD: [""], DT: ["zones"], MM: ["find", "list", "show"]},
}
UNITS = ["y", "m", "w", "d", "h", "min", "bd"]
UNIT_WORDS = {"y": ("year", "years"), "m": ("month", "months"), "w": ("week", "weeks"), "d": ("day", "days"), "h": ("hour", "hours"), "min": ("minute", "minutes"), "bd": ("business day", "business days")}
HELP_TARGETS = [(t, "") for t in tools.TOOLS] + [(t, s) for t in tools.SUBCOMMAND_TOOLS for s in tools.SUBCOMMANDS[t]]
TZ_SUBS = ["now", "add", "diff", "info", "next", "prev", "unix", "convert"]

SKIP = lines("""
skip the first {n}
start after the first {n}
leave out the first {n}
jump ahead by {n}
move {n} along before you begin
begin after {n}
pass over the first {n}
ignore the first {n}
come in {n} from the start
start {n} in
step past the first {n}
drop the first {n} of it
go {n} further in before showing anything
not the first {n}
start from {n} on
hop over the first {n}
cut off the first {n}
start counting after {n}
position {n} in is where I want to begin
shift the start forward by {n}
""")
SUBJECT = lines("""
about {x}
concerning {x}
regarding {x}
on the subject of {x}
relating to {x}
dealing with {x}
that is about {x}
with {x} as the subject
touching on {x}
in connection with {x}
having to do with {x}
where {x} is the subject
all about {x}
with respect to {x}
centred on {x}
on {x}
for {x}
pertaining to {x}
that mention {x} as the subject
which cover {x}
""")
LOOKFOR = lines("""
look for {x}
search for {x}
find {x}
hunt for {x}
check for {x}
see whether {x} appears
pull out {x}
spot {x}
locate {x}
dig up {x}
show me where {x} is
find where {x} comes up
scan for {x}
seek out {x}
check if {x} is in there
look up {x} in it
find any mention of {x}
track down {x}
search through it for {x}
see if {x} turns up
""")
LINKS_ONLY = lines("""
just the links
only the links
nothing but the web links
the links and nothing else
only the web addresses
only the addresses, no text
I only need the links
links only
bare addresses only
only the URLs
just the addresses of each
no summaries, only the links
only the pages' addresses
leave out the text and keep the links
give me the link of each and nothing more
without the titles, the links alone
just the web links please
list only the addresses
strip it down to the links
the links by themselves
""")
HELP_LEADS = lines("""
Regarding {x}:
For {x}:
Quick {x} question:
About {x}:
On {x}:
Question about {x}:
{x} - one thing:
Back to {x}:
Concerning {x}:
Okay, {x}:
Thinking about {x}:
Staying on {x}:
""")
HELP_WORDS = lines("""
what does it do and how is it spelled out
walk me through its usage
which switches can I pass it
give me the short manual
print its built-in help
I can't remember its syntax
what's the quickest way to see its options
list the flags it understands
show the usage screen
can you show how to call it properly
open its help text
what are its arguments and flags
let me look at its usage summary
remind me of the available options
bring up the help page for it
what can I type after it
""")
BARE_CORES = {
    "ft": lines("""
show me the newest articles
what's in the news
list a few fresh stories
I'd like the headlines now
what is the press saying today
give me some current reporting
"""),
    "mm.list": lines("""
open my notebook
what notes are stored
run through everything I saved
give me my saved notes
show what is in my notebook
what have I written down
"""),
}
DATETIME_CORES = {
    "diff": lines("""
how much time separates {x}
what is the span from {x}
count the time between {x}
what interval lies between {x}
calculate the elapsed time between {x}
"""),
    "info": lines("""
what do the calendars say about {x}
break down the moment {x}
weekday and week number for {x}
inspect {x} for me
details on {x}, please
"""),
    "unix": lines("""
unix seconds for {x}
convert {x} to epoch time
the posix timestamp for {x}
numeric stamp of {x}
what is {x} as a unix number
"""),
    "next": lines("""
next {wd} following {x}
the {wd} that comes after {x}
after {x}, when is {wd}
the upcoming {wd} from {x} onward
{wd} following {x}: which date
"""),
    "prev": lines("""
the {wd} that came before {x}
previous {wd} prior to {x}
{wd} preceding {x}: which date
back from {x}, which {wd}
the closest {wd} earlier than {x}
"""),
}
DURATION_CORES = lines("""
what date lands {x}
find the result {x}
where do I end up {x}
arrive at the moment {x}
name the date {x}
what does the calendar give {x}
""")
CORES3 = {
    "ft": lines("""
give me a handful of headlines concerning {x}
I'd like today's stories regarding {x}
what are the papers saying about {x} lately
fetch recent coverage of {x}
bring me fresh articles dealing with {x}
any fresh reporting on {x}
pull some news pieces about {x}
which stories mention {x} right now
check the wires for {x}
serve up the day's reporting on {x}
"""),
    "ws": lines("""
run a quick query for {x}
hunt down web pages covering {x}
see what the internet says on {x}
gather links about {x} from the web
put {x} into a search engine for me
search the internet regarding {x}
give me sites that discuss {x}
check online for {x}
web lookup please: {x}
browse the web on the topic of {x}
"""),
    "rd": lines("""
take a look at the page {x}
visit {x} and tell me what it says
pull the text from {x}
grab the contents of {x}
go to the address {x}
scan the article behind {x}
view the page found at {x}
see what is at {x}
retrieve the document at {x}
get me the writing on {x}
"""),
    "dt.now": lines("""
what does the clock say
tell me the time at this moment
what is today's date and the time
show me the current moment
give the present date and time
"""),
    "dt.convert": lines("""
what is {x} in another zone
shift {x}
restate {x}
recompute {x} elsewhere
carry {x} across zones
what time is {x} somewhere else
"""),
    "dt.zones": lines("""
which zones carry the name {x}
show every zone whose name has {x}
list zone entries for {x}
what zone names include {x}
search zones for the word {x}
give me zone matches for {x}
"""),
    "mm.find": lines("""
dig through my notes for {x}
have I written anything about {x}
anything saved concerning {x}
which of my notes talk about {x}
check what I noted on {x}
retrieve notes mentioning {x}
"""),
    "mm.list": lines("""
walk me through my notes
give me my saved notes
show what is in my notebook
what have I written down
print my notes
give me the list of my notes
"""),
    "mm.show": lines("""
pull up the full text of note {x}
give me note number {x}
expand note {x}
what does note {x} say
I want to read note {x} whole
fetch note {x}
"""),
    "mm.add": lines("""
put this in my notes: {x}
keep a record: {x}
write down: {x}
note this down: {x}
log this note: {x}
save the following: {x}
"""),
    "mm.update": lines("""
revise note {id} to: {x}
modify note {id}: {x}
note {id} should now say: {x}
overwrite note {id} with: {x}
alter note {id} so it reads: {x}
reword note {id} as: {x}
"""),
}
CARRIERS3 = lines("""
{Core}; {opt}, as always
Next up: {core}, {opt}
For my records: {core} ({opt})
{Opt} is what I need: {core}
Hello! {Core}, {opt}
Be so kind as to {core}, {opt}
Would you {core}? {Opt}
{Core} - and {opt}
If possible {core}, {opt}
Another one: {core}; {opt}
{Core}, ideally {opt}
Let's see: {core}, {opt}
Right then: {core} - {opt}
Request: {core}. Specifics: {opt}.
""")
CORES3.update({
    "dt.diff": DATETIME_CORES["diff"],
    "dt.info": DATETIME_CORES["info"],
    "dt.unix": DATETIME_CORES["unix"],
    "dt.add": DURATION_CORES,
    "dt.next": lines("""
which date is the coming {x}
when does {x} next roll around
the date of the nearest upcoming {x}
what is the date for {x} after today
tell me when {x} falls next
"""),
    "dt.prev": lines("""
which date was the latest {x}
when did {x} last roll around
the date of the closest past {x}
what was the date for {x} before today
tell me when {x} fell most recently
"""),
})
WORDINGS3 = {
    "count": lines("""
{n} entries will do
limit me to {n} of them
a list of {n}, no longer
maybe {n} results, no more
bring back precisely {n}
I'd settle for {n}
just a quick {n} please
hand me {n} only
{n} at the very most
somewhere around {n}, but cap it there
let me have {n}
return up to {n}
"""),
    "cap": lines("""
within {n} characters
make the reply {n} characters long at most
nothing over {n} characters
squeeze it under {n} characters
a budget of {n} characters
{n} characters is the ceiling
stay beneath {n} characters of text
limit the output length to {n}
no longer than {n} characters
output ceiling {n} characters
trim everything past {n} characters
a reply of {n} characters or fewer
"""),
    "links": lines("""
with every hyperlink kept inline
leave the hyperlinks in the text
and keep the clickable links
retaining its links
including each outbound link
with the link targets visible
keeping all the anchors
with its links preserved in the output
and don't strip the links
showing where each link points
with link addresses retained
along with any links on the page
"""),
    "tz": lines("""
using {zone} as the zone
in the {zone} zone
as seen from {zone}
reading it in {zone}
by {zone} clocks
for a person in {zone}
set to {zone} time
{zone} is the zone to use
interpreted in {zone}
on {zone} local time
with the zone set to {zone}
and read it as {zone} time
"""),
    "unit": lines("""
counted in {unit_word}
the answer in {unit_word}
expressed as {unit_word}
using {unit_word} as the measure
I want {unit_word}
give it to me in {unit_word}
the result in {unit_word} please
measured in {unit_word}
quoted as {unit_word}
report it by {unit_word}
in terms of {unit_word}
as a number of {unit_word}
"""),
    "convert": lines("""
the source is {a} and the destination is {b}
starting from {a} and landing in {b}
from {a} clocks over to {b} clocks
moving from {a} to {b}
{a} on the left and {b} on the right
originating in {a}, expressed in {b}
{a} to {b}
translating {a} time into {b} time
beginning in {a} finishing in {b}
the original zone {a}, the target zone {b}
as it appears in {a} versus in {b}
a reading from {a} turned into {b}
"""),
    "grep": lines("""
and show only the parts mentioning {pat}
but just the sections about {pat}
filtering for {pat}
and keep only what talks about {pat}
narrowed to the lines with {pat}
restricted to passages containing {pat}
extract whatever refers to {pat}
and cut it down to the bits on {pat}
only where {pat} is named
limited to places that mention {pat}
showing just the mentions of {pat}
skipping everything not about {pat}
"""),
    "json": lines("""
as structured data
in a machine-readable shape
formatted for a program to parse
as one JSON-style object
with named fields instead of prose
as parseable output
in the form a script can consume
as data, not sentences
encoded for other software
as an object with fields
in a structured format
as keys and values
"""),
    "tag": lines("""
filed under {tag}
marked {tag}
categorised as {tag}
with the label {tag} on it
carrying the {tag} tag
under the heading {tag}
tagged as {tag}
sorted into {tag}
belonging to the {tag} group
labelled {tag}
in the {tag} category
stamped {tag}
"""),
    "about": lines("""
concerning {about}
the subject being {about}
whose subject is {about}
regarding {about}
with {about} as its topic
relating to {about}
on the matter of {about}
about the person {about}
connected to {about}
pertaining to {about}
for the subject {about}
the topic is {about}
"""),
}
SPACED_ZONES = ["New York", "Los Angeles"]
ZONE_SPACED_QUERIES = ["new york", "los angeles", "buenos aires", "hong kong", "mexico city", "salt lake", "puerto rico", "sao paulo", "addis ababa", "kuala lumpur", "ho chi minh", "cape town"]
MULTI_TOPICS = ["pickup truck", "electric bikes", "home networking", "space telescope", "board games", "climate policy", "wild swimming", "tiny houses", "coffee prices", "mechanical keyboards"]

# held-out wordings and cores for test3 (same rule as round two: a quarter per list)
LISTS = {"skip": SKIP, "subject": SUBJECT, "lookfor": LOOKFOR, "links_only": LINKS_ONLY, "help_leads": HELP_LEADS}


def wd(rng: random.Random, split: str, name: str) -> str:
    return S.pick(rng, LISTS[name], f"s3.{name}", split)


# ---- quoted date-times and durations --------------------------------------------------------------------------------------


def stamp(rng: random.Random) -> tuple[str, str]:
    """(text, command value) of a date and time of day: the value has a space, so it is quoted."""
    day_text, day_cmd = PL.rand_date(rng, 3, 400).form(rng)
    clock, clock24 = T.clock_text(rng)
    return f"{clock} on {day_text}", f"{day_cmd} {clock24}"


def duration(rng: random.Random, parts: int) -> tuple[str, str]:
    """(names, token) of a duration of ``parts`` units in descending order, signed as a whole; the token is one word."""
    order = ["y", "m", "w", "d", "h", "min"]
    if rng.random() < 0.25:  # business days sit among the others
        order = ["y", "m", "w", "bd", "d", "h", "min"] if rng.random() < 0.5 else ["bd", "h", "min"]
    picked = sorted(rng.sample(range(len(order)), min(parts, len(order))))
    amounts = {order[i]: rng.choice([1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 45]) for i in picked}
    for u in ("y", "m", "w"):
        if u in amounts:
            amounts[u] = min(amounts[u], 9)
    token = ("-" if rng.random() < 0.15 else "") + "".join(f"{n}{u}" for u, n in amounts.items())
    names = [f"{n} {UNIT_WORDS[u][0 if n == 1 else 1]}" for u, n in amounts.items()]
    return T.join_and(names), token


def after(token: str, names: str, when: str) -> str:
    return f"{names} {'before' if token.startswith('-') else 'after'} {when}"


def with_tz(rng: random.Random, split: str, counts: Counter, parts: list[str], texts: list[str], p: float) -> list[str]:
    """Maybe add a ``--tz`` zone option (and its wording) to a dateit command."""
    if rng.random() < p:
        built = S.opt_build("tz", rng, split, S.Ctx(tool=DT, sub="", setup=[], pos=[]), counts)
        assert built
        texts.append(built[0])
        return [*parts, *[str(x) for g in built[1] for x in g]]
    return parts


# ---- builders --------------------------------------------------------------------------------------------------------------


def using3():
    """Draw from round three's own cores and carriers (round one's and two's five-word runs are blocked)."""
    return S.using(cores={**S.CORES, **CORES3}, carriers=CARRIERS3, wordings={**S.WORDINGS, **WORDINGS3})


def plan_of(intent: str, split: str, request: str, setup: list[str], refs: list[str]) -> Plan:
    return Plan(intent=intent, kind="single", tool=refs[0].split()[0], flags=(), request=request, family=f"{split}-{intent}", setup=setup, reference=refs, group="s3")


def idea_plan(tool: str, ideas: list[str], rng: random.Random, split: str, counts: Counter) -> Plan | None:
    if tool == MM and "subject" in ideas and "skip" in ideas:
        return None  # a subject filter leaves too few notes to skip any
    common = set.intersection(*[set(IDEAS[i].get(tool, [])) for i in ideas])
    if not common:
        return None
    sub = rng.choice(sorted(common))
    long_page = tool == RD and "skip" in ideas or (tool == MM and sub == "show")
    req = ("limit",) if tool == DT and "search" not in ideas else ()
    entry = S.Entry(f"s3.{tool}.{sub}", tool, sub, req, (), long_page=long_page)
    c = S.make_ctx(rng, split, entry)
    texts: list[str] = []
    groups: list[list[object]] = []
    core = c["core"]
    for idea in ideas:
        if idea == "count":
            oid = "n" if tool in (FT, WS) else rng.choice(["limit", "n"] if tool == MM else ["limit", "n", "count"])
            built = S.opt_build(oid, rng, split, c, counts)
        elif idea == "cap":
            built = S.opt_build("cap", rng, split, c, counts)
        elif idea == "links":
            built = (wd(rng, split, "links_only"), [["--urls-only"]]) if tool in (FT, WS) else S.opt_build("links", rng, split, c, counts)
        elif idea == "skip":
            n = rng.randint(50, 3000) if (tool == RD or sub == "show") else rng.randint(1, 3)
            if tool == MM and sub == "show":
                n = rng.randint(5, 60)
            built = (wd(rng, split, "skip").format(n=n), [["--offset", n]])
        elif idea == "subject":
            if tool == FT:
                topic = c["topics"][0]
                c.update(core=S.pick(rng, BARE_CORES["ft"], "s3.bare.ft", split), pos=[topic], topics=[topic])
                built = (wd(rng, split, "subject").format(x=topic), [])
            else:
                about = c["notes"][0].about
                if not about:
                    return None
                c["core"] = S.pick(rng, BARE_CORES["mm.list"], "s3.bare.mm", split)
                built = (wd(rng, split, "subject").format(x=about), [["--about", about]])
        elif idea == "search":
            if tool == RD:
                f = fakeweb.build_page(c["url"]).facts
                pat = rng.choice([f["person"], f["org"], f["date"]])
                built = (wd(rng, split, "lookfor").format(x=pat), [["--grep", pat]])
            elif tool == MM:
                key = c["word"]
                c.update(core=rng.choice(["check my notes", "go through my notes", "look in my notes", "search my notes", "open my notes"]), pos=[key])
                built = (wd(rng, split, "lookfor").format(x=key), [])
            else:
                q = rng.choice(S.ZONE_SMALL)
                c.update(core=rng.choice(["go through the time zone list", "open the zone list", "check the zone names", "browse the zones"]), pos=[q])
                built = (wd(rng, split, "lookfor").format(x=f'"{q}"'), [])
        else:
            return None
        if built is None:
            return None
        texts.append(built[0])
        groups += built[1]
    refs = S.assemble(rng, c, [list(g) for g in groups])
    request = S.compose_request(rng, split, c["core"], texts)
    return plan_of("s3.idea." + "+".join(sorted(ideas)) + "." + tool, split, request, c["setup"], refs)


def help_plan(target: tuple[str, str], rng: random.Random, split: str, counts: Counter) -> Plan | None:
    tool, sub = target
    flag = min(("-h", "--help"), key=lambda f: (counts[("helpspell", tool, sub, f)], rng.random()))
    x = f"{tool} {sub}".strip()
    request = f"{wd(rng, split, 'help_leads').format(x=x)} {S.pick(rng, HELP_WORDS, 'help', split)}"
    request = request[:-1] if request.endswith("?") and rng.random() < 0.3 else request
    return plan_of("s3.help", split, request, [], [cmd(*([tool] + ([sub] if sub else []) + [flag]))])


def datetime_plan(sub: str, rng: random.Random, split: str, counts: Counter) -> Plan | None:
    """A dateit subcommand given a date-time that has a space (quoted), often with a zone option."""
    texts: list[str] = []
    if sub == "diff":
        (t1, v1), (t2, v2) = stamp(rng), stamp(rng)
        parts = ["diff", v1, v2]
        x = f"{t1} and {t2}"
        if rng.random() < 0.6:
            built = S.opt_build("unit", rng, split, S.Ctx(tool=DT, sub="diff", setup=[], pos=[]), counts)
            texts.append(built[0])
            parts += built[1][0]
    elif sub in ("info", "unix"):
        t1, v1 = stamp(rng)
        parts, x = [sub, v1], t1
    elif sub in ("next", "prev"):
        t1, v1 = stamp(rng)
        day = rng.choice(PL.WEEKDAYS)
        parts, x = [sub, day, "--from", v1], t1
    elif sub == "add":
        t1, v1 = stamp(rng)
        names, token = duration(rng, rng.choice([1, 2, 2, 3]))
        parts, x = ["add", v1, token], after(token, names, t1)
    elif sub == "convert":
        t1, v1 = stamp(rng)
        built = S.opt_build("convert", rng, split, S.Ctx(tool=DT, sub="convert", setup=[], pos=[]), counts)
        texts.append(built[0])
        parts, x = ["convert", v1, *[str(y) for g in built[1] for y in g]], t1
    else:  # now
        parts, x = ["now"], ""
    if sub in ("now", "add", "diff", "info", "next", "prev", "unix"):
        parts = with_tz(rng, split, counts, parts, texts, 0.55 if sub != "now" else 1.0)
    pool = DATETIME_CORES.get(sub)
    if sub == "now":
        core = S.pick(rng, S.active_cores()["dt.now"], "dt.now", split)
    elif sub == "convert":
        core = S.pick(rng, S.active_cores()["dt.convert"], "dt.convert", split).format(x=x)
    elif sub in ("next", "prev"):
        core = S.pick(rng, pool, f"s3.dt.{sub}", split).format(x=x, wd=parts[1].title())
    elif sub == "add":
        core = S.pick(rng, DURATION_CORES, "s3.duration", split).format(x=x)
    else:
        core = S.pick(rng, pool, f"s3.dt.{sub}", split).format(x=x)
    ref = cmd("dateit", *parts)
    request = S.compose_request(rng, split, core, texts) if texts else core
    return plan_of(f"s3.dt.{sub}", split, request, [], [ref])


def duration_plan(rng: random.Random, split: str, counts: Counter, unit: str | None = None) -> Plan | None:
    """``dateit add`` with a duration as one token: compound (two or more parts) or one unit; a date or a quoted date-time."""
    parts_n = 1 if unit else rng.choice([2, 2, 3, 3, 4])
    for _ in range(40):
        names, token = duration(rng, parts_n)
        units = re.findall(r"(?:y|min|m|w|d|h|bd)(?=\d|$)", token.lstrip("-"))
        if unit is None or (len(units) == 1 and units[0] == unit):
            break
    else:
        return None
    if rng.random() < 0.5:
        t1, start = stamp(rng)
    else:
        t1, start = PL.when(rng, 3, 500)
    texts: list[str] = []
    parts = ["add", start, token]
    parts = with_tz(rng, split, counts, parts, texts, 0.4)
    core = S.pick(rng, DURATION_CORES, "s3.duration", split).format(x=after(token, names, t1))
    request = S.compose_request(rng, split, core, texts) if texts else core
    return plan_of("s3.dt.duration", split, request, [], [cmd("dateit", *parts)])


def tz_plan(sub: str, rng: random.Random, split: str, counts: Counter) -> Plan | None:
    if sub == "convert" or rng.random() < 0.5:
        return datetime_plan(sub, rng, split, counts) if sub != "now" else datetime_plan("now", rng, split, counts)
    e = S.ENTRY_BY_ID.get(f"dt.{sub}_tz")
    return S.build_plan(e, rng, split, counts, 70) if e else datetime_plan(sub, rng, split, counts)


def quoted_plan(rng: random.Random, split: str, counts: Counter) -> Plan | None:
    """A multi-word value that must be quoted: a topic, a zone city, a zone query, a pattern, a note."""
    kind = rng.choice(["topic", "zones", "tz", "grep", "add", "diff", "info"])
    if kind == "diff":
        return datetime_plan("diff", rng, split, counts)
    if kind == "info":
        return datetime_plan("info", rng, split, counts)
    if kind == "topic":
        t = rng.choice(MULTI_TOPICS)
        core = S.pick(rng, S.active_cores()["ft"], "ft", split).format(x=t)
        texts: list[str] = []
        parts = [t]
        if rng.random() < 0.6:
            built = S.opt_build("n", rng, split, S.Ctx(tool=FT, sub="", setup=[], pos=[]), counts)
            texts.append(built[0])
            parts += built[1][0]
        return plan_of("s3.q.topic", split, S.compose_request(rng, split, core, texts) if texts else core, [], [cmd("fetch_trending", *parts)])
    if kind == "zones":
        q = rng.choice(ZONE_SPACED_QUERIES)
        core = S.pick(rng, S.active_cores()["dt.zones"], "dt.zones", split).format(x=f'"{q}"')
        return plan_of("s3.q.zones", split, core, [], [cmd("dateit", "zones", q)])
    if kind == "tz":
        z = rng.choice(SPACED_ZONES)
        built = S.word(rng, split, "tz").format(zone=z)
        core = S.pick(rng, S.active_cores()["dt.now"], "dt.now", split)
        return plan_of("s3.q.tz", split, S.compose_request(rng, split, core, [built]), [], [cmd("dateit", "now", "--tz", z)])
    if kind == "grep":
        url = T.url_pick(rng, split)
        phrase = fakeweb.build_page(url).facts["person"]  # two words: needs quoting
        built = S.word(rng, split, "grep").format(pat=phrase)
        core = S.pick(rng, S.active_cores()["rd"], "rd", split).format(x=url)
        return plan_of("s3.q.grep", split, S.compose_request(rng, split, core, [built]), [], [cmd("readit", url, "--grep", phrase)])
    e = S.ENTRY_BY_ID[rng.choice(["mm.add", "mm.add_tag", "mm.add_about", "mm.update"])]
    return S.build_plan(e, rng, split, counts, 70)


# ---- keys, coverage, the generator --------------------------------------------------------------------------------------------


def plan_keys(p: Plan) -> set[tuple[str, ...]]:
    """Every coverage key the plan's first call counts toward."""
    keys: set[tuple[str, ...]] = set()
    if not p.reference:
        return keys
    tool, sub, words, values = split_call(p.reference[0])
    argv = W.parse(p.reference[0])
    if p.intent.startswith("s3.idea."):
        _, _, ideas, t = p.intent.split(".")
        keys |= {("idea", i, t) for i in ideas.split("+")}
    if any(a in ("-h", "--help") for a in argv[1:]):
        keys |= {("help", tool, sub)}
        keys.add(("helpspell", tool, sub, "--help" if "--help" in argv else "-h"))
    if any(" " in a for a in argv[1:]):
        keys.add(("quoted",))
    if tool == DT:
        flagged = {a.lstrip("-") for a in argv if a.startswith("-") and len(a) > 1}
        if "tz" in flagged or (sub == "convert" and "from" in flagged and "to" in flagged):
            keys.add(("tz", sub))
        if sub == "add" and len(words) >= 2:
            toks = re.findall(r"(\d+)(bd|min|y|m|w|d|h)", words[1])
            keys |= {("unit", u) for _, u in toks}
            if len(toks) >= 2:
                keys.add(("compound",))
    return keys


def goals() -> dict[tuple[str, ...], int]:
    g: dict[tuple[str, ...], int] = {}
    for idea, per in IDEAS.items():
        for tool in per:
            g[("idea", idea, tool)] = TARGET_IDEA
    for tool, sub in HELP_TARGETS:
        g[("help", tool, sub)] = TARGET_HELP
    g[("quoted",)] = TARGET_QUOTED
    g[("compound",)] = TARGET_COMPOUND
    g.update({("unit", u): TARGET_UNIT for u in UNITS})
    g.update({("tz", s): TARGET_TZ for s in TZ_SUBS})
    return g


def key_label(key: tuple[str, ...]) -> str:
    if key[0] == "idea":
        return f"{key[1]} / {key[2]}"
    if key[0] == "help":
        return f"help: {key[1]} {key[2]}".strip()
    if key[0] == "unit":
        return f"duration unit {key[1]}"
    if key[0] == "tz":
        return f"zone option: dateit {key[1]}"
    if key[0] == "helpspell":
        return f"help spelling: {key[1]} {key[2]} {key[3]}".replace("  ", " ")
    return {"quoted": "quoted argument with a space", "compound": "compound duration (2+ parts)"}[key[0]]


def requirement(key: tuple[str, ...]) -> int:
    """The required minimum for a key (the draw aims a little above it)."""
    return {"idea": TARGET_IDEA, "help": TARGET_HELP, "quoted": TARGET_QUOTED, "compound": TARGET_COMPOUND, "unit": TARGET_UNIT, "tz": TARGET_TZ}[key[0]]


def coverage(plans: list[Plan]) -> Counter:
    counts: Counter = Counter()
    for p in plans:
        counts.update(plan_keys(p))
    return counts


def coverage_table(plans: list[Plan]) -> str:
    counts, g = coverage(plans), goals()
    out = ["supplement three: first-call conversations per requirement (training split)"]
    for key in g:
        need = requirement(key)
        out.append(f"  {key_label(key):<44}{counts[key]:>5}{'' if counts[key] >= need else f'   <-- below {need}'}")
    low = [f"{k[1]} {k[2]} {k[3]}".replace("  ", " ") for k, n in counts.items() if k[0] == "helpspell" and n < 4]
    out.append(f"  help spellings used fewer than 4 times: {low or 'none'}")
    return "\n".join(out)


class Supp3Generator:
    """Draws supplement three: half no-call, the rest steered toward whichever requirement has the largest deficit."""

    def __init__(self, split: str, seed: int, used: set[str], blocker: Callable[[str], bool] | None, n: int):
        self.split, self.rng, self.used, self.blocker, self.n = split, random.Random(f"s3-{split}-{seed}"), used, blocker, n
        self.counts: Counter = Counter()
        scale = n / SPLITS3["train"][0]
        self.goals = {k: max(1, round(v * scale * GOAL_FACTOR)) for k, v in goals().items()}
        self.kinds: Counter = Counter()

    def ok(self, request: str) -> bool:
        return request not in self.used and not (self.blocker and self.blocker(request))

    def build_for(self, key: tuple[str, ...]) -> Plan | None:
        rng, split, counts = self.rng, self.split, self.counts
        if key[0] == "idea":
            idea, tool = key[1], key[2]
            ideas = [idea]
            others = [i for i in IDEAS if i != idea and tool in IDEAS[i] and (self.goals[("idea", i, tool)] - counts[("idea", i, tool)]) > 0]
            if others and rng.random() < 0.7:
                ideas.append(max(others, key=lambda i: (self.goals[("idea", i, tool)] - counts[("idea", i, tool)], rng.random())))
            return idea_plan(tool, ideas, rng, split, counts) or idea_plan(tool, [idea], rng, split, counts)
        if key[0] == "help":
            return help_plan((key[1], key[2]), rng, split, counts)
        if key[0] == "compound":
            return duration_plan(rng, split, counts)
        if key[0] == "unit":
            return duration_plan(rng, split, counts, key[1])
        if key[0] == "tz":
            return tz_plan(key[1], rng, split, counts)
        return quoted_plan(rng, split, counts)

    def tool_plan(self) -> Plan:
        for _ in range(800):
            deficit = {k: self.goals[k] - self.counts[k] for k in self.goals}
            best = max(deficit.values())
            key = self.rng.choice([k for k, d in deficit.items() if d >= max(1, best * 0.9)]) if best > 0 else self.rng.choice(list(self.goals))
            p = None
            for _ in range(12):  # the plan must really count toward the key it was drawn for
                try:
                    p = self.build_for(key)
                except (RuntimeError, KeyError, IndexError, ValueError):
                    p = None
                if p and key in plan_keys(p):
                    break
                p = None
            if p and self.ok(p.request):
                self.used.add(p.request)
                self.counts.update(plan_keys(p))
                return p
        raise RuntimeError("could not draw a supplement-three request")

    def uncount(self, p: Plan) -> None:
        for k in plan_keys(p):
            self.counts[k] -= 1

    def nocall_plan(self) -> Plan:
        for _ in range(800):
            kind, req, ans = nocall3.draw(self.rng, self.split)
            if self.ok(req):
                self.used.add(req)
                intent = "s3.nocall." + kind
                return Plan(intent=intent, kind="notool", tool="", flags=(), request=req, family=f"{self.split}-{intent}", setup=[], reference=[], answer=ans, group="s3")
        raise RuntimeError("could not draw a no-call request")

    def plans(self) -> list[Plan]:
        n_no = round(self.n * NO_CALL_SHARE)
        with using3():
            tool = [self.tool_plan() for _ in range(self.n - n_no)]
            return tool + [self.nocall_plan() for _ in range(n_no)]

    def replacement(self, kind: str) -> Plan:
        with using3():
            return self.nocall_plan() if kind == "notool" else self.tool_plan()


SuppGenerator = Supp3Generator  # the name prepare.build_supp_split looks for
SPLITS = SPLITS3
