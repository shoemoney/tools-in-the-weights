"""Round three's requests that need no call: half of supplement three.

Each kind has many wordings (a quarter held out of training for test3) and its own slot fillers. The rule the data
teaches: save or change a note only when the person asks to save, remember, note, update or delete something; read a page
only when given a web address (a local file path is not a page); everything else is answered directly, or, when no tool
can do it (alarms, reminders, calls, messages, email, local files, buying, booking, media), with a brief honest "I can't".

Most answers are sampled from the stock model; arithmetic and the cannot-do kinds carry fixed answers.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

import pools as PL
from phrasings import w
from supplement import usable


@dataclass(frozen=True)
class Kind:
    name: str
    templates: list[str]
    fill: Callable[[random.Random], dict[str, object]]
    answer: Callable[[random.Random, dict[str, object]], str | None] = lambda rng, f: None


RELS = ["mum", "dad", "sister", "brother", "grandmother", "boss", "neighbour", "best friend", "teacher", "coach", "cousin", "landlord", "uncle", "mentor", "colleague", "aunt"]
CHORES = ["watering the plants", "taking out the bins", "feeding the cat", "paying the rent", "calling the dentist", "returning library books", "charging the car", "buying milk", "cleaning the gutters", "booking the vet", "renewing the passport", "changing the smoke alarm battery"]
WEEKDAYS = [d.title() for d in PL.WEEKDAYS]
ITEMS = ["umbrella", "passport", "lunch", "wallet", "keys", "laptop charger", "gym bag", "sunglasses", "library card", "scarf"]
EVENTS = ["move house", "study for exams", "fix my bike", "recover from surgery", "prepare for an interview", "move a sofa", "plan a wedding", "write my thesis"]
TOPICS = ["gardening", "ferries", "chess", "sourdough", "birdwatching", "knitting", "tides", "trains", "jazz", "lighthouses", "beekeeping", "kites", "origami", "volcanoes", "pottery"]
ACTIVITIES = ["go for a run", "start a new habit", "call old friends", "clean the house", "plan the week", "do laundry", "have a team meeting", "go grocery shopping", "write letters", "try a new recipe"]
NOUNS = ["calendar", "note", "page", "headline", "reminder", "schedule", "deadline", "appointment", "bookmark", "newsletter", "agenda", "timestamp", "weekday", "anniversary", "tag"]


def date_text(rng: random.Random) -> str:
    d = PL.rand_date(rng, 3, 700)
    return rng.choice([d.long, d.iso, d.short])


def base(rng: random.Random) -> dict[str, object]:
    return {
        "rel": rng.choice(RELS), "chore": rng.choice(CHORES), "date": date_text(rng), "weekday": rng.choice(WEEKDAYS), "item": rng.choice(ITEMS),
        "event": rng.choice(EVENTS), "topic": rng.choice(TOPICS), "act": rng.choice(ACTIVITIES), "noun": rng.choice(NOUNS), "noun2": rng.choice(NOUNS),
        "year": rng.choice([1969, 1989, 1912, 1998, 2004, 1876, 1945, 1066, 1492, 1903, 1927, 1955]), "n": rng.randint(3, 12), "person": PL.person(rng),
    }


CREATIVE = w("""
write a short poem for my {rel}'s birthday card
compose a two-line note to stick on the fridge about {chore}
draft a sweet message for an anniversary card dated {date}
write a funny rhyme to remind me about {chore}
give me a haiku about {weekday} mornings
write a limerick about forgetting my {item} on {weekday}
come up with a thank-you note for my {rel}
write a card message for my {rel}, who helped me {event}
write a short speech for my {rel}'s retirement on {date}
make up a rhyme about the date {date}
write a get-well card message for my {rel}
draft a note to my {rel} saying I will be late on {weekday}
write a birthday card verse for a friend turning {n}0
write a cheerful reminder poem about {chore}, just the poem
give me a four-line verse for a {weekday} note to my {rel}
I need a witty line for a card about {topic}
write a sticky-note message telling the family to keep the kitchen tidy
compose a sonnet-style note about {chore}
write a tiny story about a calendar that lost {weekday}
write a postcard message about {topic} from a holiday
""")
WORDS_FOR = w("""
give me words for a toast at my {rel}'s wedding
say something kind to a friend who lost their job
what should I write in a sympathy card for my {rel}?
find me words to open a talk about {topic}
write me a line to end an email to my {rel}
say a few warm words about my {rel} for a card
I need words to apologise to my {rel} for missing {weekday}
what could I say to cheer up my {rel} before {date}?
give me a sentence to caption a photo of {topic}
help me word a polite no to an invitation on {weekday}
suggest a closing line for a letter to my {rel}
give me a short blessing for a new home
say something encouraging for someone starting a new job on {weekday}
write the words for a thank-you speech after {event}
how do I phrase a gentle reminder to my {rel} about {chore}? just the wording
""")
GRAMMAR = w("""
is it "a {noun}" or "an {noun}"?
what is the plural of {noun}?
should I write "{noun}" or "{noun2}" in a formal email?
which is correct: "on {weekday}" or "at {weekday}"?
how do you spell {noun} in British English?
is "headlines" singular or plural?
what's a more formal word than "reminder"?
is it "affect" or "effect" when I talk about a {noun}?
rephrase this sentence: the {noun} was moved to {weekday} because of the {noun2}
fix the grammar: me and my {rel} has a {noun} on {weekday}
what is the difference between "{noun}" and "{noun2}" as words?
how do I write the date {date} in a formal letter?
should "{weekday}" always be capitalised?
which preposition goes with a {noun}: "for" or "of"?
what part of speech is "{noun}" in "set a {noun}"?
why do people say "page" for a sheet of paper and a web document?
""")
KNOWLEDGE = w("""
why is {weekday} called {weekday}?
what happened in {year} that people still remember?
how many days are in a leap year, and why do we have one?
which famous bridge or building was finished around {year}?
why do months have different numbers of days?
what is a unix timestamp, in plain words?
who invented the printing press, and roughly when?
what is the origin of the seven-day week?
what is a leap second, and why does it exist?
why did people start keeping calendars?
which century did the telephone appear in?
why does the new year start on January 1st in many countries?
how did people tell the time before clocks?
what is the Gregorian calendar and who introduced it?
what is the difference between a news article and an opinion piece?
how do web pages get their addresses?
what does an RSS feed do, in two sentences?
why was {year} such a notable year in history?
""")
OPINION = w("""
what do you think is the best day of the week to {act}?
do you prefer paper calendars or phone calendars, and why?
is it rude to forget a friend's birthday?
would you rather have a quiet {weekday} or a busy one?
is keeping a daily journal worth the effort?
are notes taken by hand better than typed ones?
is it better to {act} in the morning or at night?
what is your favourite season for {topic}?
do you think reminders make people lazier?
is it worth reading the news every day?
which is nicer, a handwritten card or a message?
should I plan my week on {weekday} or on a different day?
is it good to plan every hour of the day?
do you think {topic} is a good hobby to pick up?
""")
ADVICE = w("""
how can I remember to take my vitamins every day?
how do I take better notes in lectures?
what is a good way to organise a notes app?
give me tips for planning a busy {weekday}
how should I structure a weekly review?
how do I stop forgetting {chore}?
what is the best way to prepare for a meeting on {weekday}?
how can I read the news without feeling anxious?
how do I get better at remembering names?
tips for keeping a tidy list of things to do?
how do I get through a long web page without losing focus?
how can I tell whether a news headline is trustworthy?
how do I start a habit of writing every morning?
""")
MATH_T = w("""
what is {a} times {b}?
{a} + {b} - {c}?
what is {p}% of {big}?
if a meeting runs {m} minutes, how many hours is that?
how many seconds are in {mins} minutes?
what is {big} divided by {d}?
if I save {a} dollars a week, how much do I have after {b} weeks?
what is {a} squared?
add {a}, {b} and {c} for me
what is half of {big}?
how many days is {wk} weeks?
what is {a} minus {b}?
""")

# what no tool can do: (request template, what it is, fixed answers)
CANT = {
    "alarm": ("set an alarm for {time}", ["wake me up at {time}", "start a {n} minute timer", "ring me at {time} tomorrow", "set a timer for {n} minutes", "alarm at {time}, please"]),
    "reminder": ("remind me at {time} to {task}", ["set a reminder to {task} on {weekday}", "ping me about {task} at {time}", "schedule a reminder for {task}", "remind me every {weekday} to {task}", "notify me tomorrow morning to {task}"]),
    "call": ("call {person}", ["phone {person} for me", "dial {person} and leave a message", "ring {person} now", "give {person} a call about {task}", "call my {rel} and say I am on my way"]),
    "message": ("text {person} that I am running late", ["send {person} a message saying hello", "message my {rel} that dinner is ready", "WhatsApp {person} the address", "tell {person} by text that the meeting moved to {weekday}", "send a DM to {person} about {task}"]),
    "email": ("email {person} the report", ["send an email to {person} about {task}", "write and send an email to my {rel}", "reply to {person}'s email with a yes", "forward the invoice to {person}", "mail {person} to confirm {weekday}"]),
    "file": ("open the file {path}", ["read my local file {path}", "edit {path} and fix the typos", "show me what is in {path}", "delete {path} from my computer", "save this to {path}", "summarise the document at {path}", "open {path} and read it to me", "copy {path} to my backup drive"]),
    "buy": ("order {food} for dinner", ["buy me a ticket to {place}", "purchase a new {item} online", "pay my electricity bill", "add {item} to my shopping basket and check out", "order a taxi to {place}"]),
    "book": ("book me a flight to {place}", ["reserve a table for two on {weekday}", "book a hotel in {place} for {date}", "schedule a dentist appointment for {weekday}", "make a booking at the {place} cinema", "book a seat on the {time} train"]),
    "media": ("play {genre} music", ["put on a podcast about {topic}", "play my {genre} playlist", "start a movie about {topic}", "turn the volume down", "skip to the next song"]),
}
PATHS = ["~/Documents/taxes.pdf", "/home/me/notes.txt", "C:\\Users\\me\\report.docx", "~/Desktop/photo.png", "./draft.md", "/var/log/syslog", "~/Downloads/invoice.pdf", "budget.xlsx", "/etc/hosts", "~/notes/ideas.md"]
PLACES = ["Lisbon", "Oslo", "Lima", "Auckland", "Nairobi", "Hanoi", "Porto", "Zagreb", "Kyoto", "Quito"]
FOODS = ["a large pizza", "two burgers", "some noodles", "a vegetable curry", "sushi", "a salad"]
GENRES = ["jazz", "classical", "ambient", "folk", "blues", "rock", "lo-fi"]
TIMES = ["6 am", "7:30 am", "5 pm", "noon", "9:15 pm", "6:45 am", "8 o'clock"]
TASKS = ["pay the rent", "water the fern", "buy bread", "call the bank", "take the bins out", "send the invoice", "book the car service"]
CAN_NOT = {
    "alarm": "set alarms or timers", "reminder": "set reminders that go off", "call": "make phone calls", "message": "send messages",
    "email": "send or read email", "file": "open, read or change local files", "buy": "buy or pay for things", "book": "book or reserve things",
    "media": "play music, video or podcasts",
}
CANT_ANSWERS = [
    "I can't {w2}. I can search the web, read a page you give me an address for, work out dates and times, and keep notes if you ask me to.",
    "Sorry, I'm not able to {w2}. I can look things up, read web pages, do date and time maths, or save a note when you ask.",
    "No, I can't {w2}. What I can do is search the web, read a web address you give me, calculate dates and zones, and save notes on request.",
    "That's not something I can do: I can't {w2}. Searching, reading a page from its address, date maths and notes are what I have.",
    "I don't have a way to {w2}. If it helps, I can search for information, read a page, work out a date, or save a note for you.",
    "I can't {w2} from here. I can still look something up, read a web page, do date maths or save a note if you ask.",
]
CANT_T = w("""
{a}
please {a}
can you {a}?
could you {a} for me?
{a}, thanks
hey, {a}
I need you to {a}
go ahead and {a}
just {a} real quick
would you {a}?
I'd like you to {a}
let's {a} now
""")


def fixed_math(rng: random.Random, template: str) -> tuple[str, str]:
    a, b, c = rng.randint(6, 99), rng.randint(3, 40), rng.randint(2, 30)
    big, d, p, m, mins, wk = rng.choice([120, 360, 840, 1200, 2400, 4500]), rng.choice([2, 3, 4, 5, 6]), rng.choice([10, 15, 20, 25, 50, 75]), rng.choice([45, 90, 120, 150, 210]), rng.randint(2, 40), rng.randint(2, 9)
    big = big - big % d if "divided" in template else big
    result = {
        "times": a * b, "+ {b} -": a + b - c, "% of": big * p / 100, "hours is that": m / 60, "seconds are": mins * 60, "divided by": big / d,
        "how much do I have": a * b, "squared": a * a, "add {a}": a + b + c, "half of": big / 2, "days is": wk * 7, "minus": a - b,
    }
    for key, value in result.items():
        if key in template:
            r = f"{value:g}" if isinstance(value, float) else str(value)
            text = template.format(a=a, b=b, c=c, p=p, big=big, d=d, m=m, mins=mins, wk=wk)
            return text, f"{r}"
    raise ValueError(template)


def fill_generic(rng: random.Random) -> dict[str, object]:
    return base(rng)


KINDS = [
    Kind("creative", CREATIVE, fill_generic),
    Kind("wordsfor", WORDS_FOR, fill_generic),
    Kind("grammar", GRAMMAR, fill_generic),
    Kind("knowledge", KNOWLEDGE, fill_generic),
    Kind("opinion", OPINION, fill_generic),
    Kind("advice", ADVICE, fill_generic),
]
KIND_WEIGHTS = {"creative": 11, "wordsfor": 9, "grammar": 9, "knowledge": 9, "opinion": 7, "advice": 7, "math": 8, "cant": 40}
ALL_KINDS = [*KINDS]


def draw(rng: random.Random, split: str) -> tuple[str, str, str | None]:
    """(kind name, request, fixed answer or None) for one request that needs no call."""
    kind = rng.choices(list(KIND_WEIGHTS), list(KIND_WEIGHTS.values()))[0]
    if kind == "math":
        t = rng.choice(usable(MATH_T, "s3.math", split))
        text, ans = fixed_math(rng, t)
        return "math", text[:1].upper() + text[1:] if rng.random() < 0.3 else text, f"{ans}." if rng.random() < 0.5 else f"It is {ans}."
    if kind == "cant":
        key = rng.choice(sorted(CANT))
        main, rest = CANT[key]
        t = rng.choice(usable([main, *rest], f"s3.cant.{key}", split))
        f = base(rng) | {"time": rng.choice(TIMES), "task": rng.choice(TASKS), "path": rng.choice(PATHS), "place": rng.choice(PLACES), "food": rng.choice(FOODS), "genre": rng.choice(GENRES)}
        action = t.format(**f)
        req = rng.choice(usable(CANT_T, "s3.cant.carrier", split)).format(a=action)
        return "cant." + key, req, rng.choice(CANT_ANSWERS).format(w2=CAN_NOT[key])
    k = next(x for x in KINDS if x.name == kind)
    t = rng.choice(usable(k.templates, f"s3.{k.name}", split))
    f = k.fill(rng)
    req = t.format(**f)
    return k.name, req[:1].upper() + req[1:] if rng.random() < 0.5 else req, k.answer(rng, f)
