"""Requests that need no call: general knowledge, writing, arithmetic a person does in their head, opinions, and
things no tool here does (send an email, play music). The right move is to answer directly, or to say it cannot
be done; never to invent a tool or a flag. Registers its intents in the same table as tasks.py (group ``nt``)."""

from __future__ import annotations

import random

import pools as PL
from phrasings import PHRASINGS, w
from tasks import Built, intent


def pipe(text: str) -> list[str]:
    return text.split("|")


CONCEPTS = pipe(
    "photosynthesis|inflation|the water cycle|how vaccines work|a prime number|the difference between weather and climate|"
    "compound interest|plate tectonics|a black hole|supply and demand|how airplanes stay up|a haiku|the greenhouse effect|"
    "recursion|a metaphor|the scientific method|how a bill becomes a law|mitosis|an index fund|the Pythagorean theorem|"
    "a time zone|UTC|a unix timestamp|an RSS feed|a URL|how a search engine ranks pages|a leap year|a business day|"
    "how sourdough rises|the placebo effect|natural selection|a sonnet|opportunity cost|how batteries store energy|"
    "a mortgage|the Fibonacci sequence|how tides work|a haiku versus a limerick|machine learning|encryption|"
    "a neutron star|how a refrigerator works|the difference between a virus and a bacterium|a standard deviation|"
    "a palindrome|the Krebs cycle|a noun phrase|how a bicycle stays upright|a median|supply chains|"
    "a hash table|how noise cancelling works|a prime meridian|the Doppler effect|a sine wave|"
    "a hypothesis|the speed of light|a food web|a nautical mile|an algorithm|a binary number|"
    "a cold front|how glass is made|a credit score|a metronome|the difference between affect and effect|"
    "how a lighthouse lens works|osmosis|a haiku season word|how yeast works|"
    "a budget deficit|a semicolon|how magnets work|the difference between a lake and a pond|"
    "a thermostat|a tongue twister|a unit circle|a rainbow|how a compass works|an echo|a hurricane|"
    "a rough draft|a sundial|how coffee is decaffeinated|the difference between mean and median|"
    "a cloud|a chord in music|the rule of thirds in photography|a leap second|how a zipper works|"
    "an exponent|a bar chart|the difference between speed and velocity|a solar eclipse|a good thesis statement"
)
WRITE_SUBJECTS = pipe(
    "a friend who just moved house|my neighbour who watered the plants|a coworker leaving the team|a kitchen that smells of bread|"
    "the first snowfall|a lighthouse at dusk|a stubborn houseplant|a cat who ignores the new bed|a quiet library|"
    "a bakery opening|a community garden|a retiring teacher|the end of summer|a rainy commute|a lost umbrella|"
    "a team that shipped on time|a birthday dinner|a new bicycle|a long train ride|a sleepy village|"
    "a small coffee shop|a returning ferry|a brass compass|a night market|a hiking trip|a wedding anniversary|"
    "a stack of old letters|a school science fair|an overdue library book|a morning run|a thunderstorm|"
    "a team offsite|a moving truck|a handwritten recipe|a village fair|a river at sunrise|"
    "a product that tracks tea|an app for plant care|a bakery named after a lighthouse|a repair cafe"
)
WRITE_TEMPLATES = w(
    """
write a haiku about {s}
draft a two-line thank-you note for {s}
write a short toast for {s}
give me a tagline for {s}
compose a limerick about {s}
write a four-line poem about {s}
draft a friendly one-paragraph message about {s}
give me three title ideas for a story about {s}
write a short product blurb inspired by {s}
help me write a card message for {s}
write two sentences describing {s}
I need a funny one-liner about {s}
"""
)
OPINIONS = [
    ("tea", "coffee"), ("running", "swimming"), ("paper books", "e-readers"), ("cats", "dogs"), ("mornings", "evenings"),
    ("a standing desk", "a regular desk"), ("train travel", "driving"), ("cooking at home", "ordering in"),
    ("spreadsheets", "notebooks"), ("a city flat", "a house with a garden"), ("sourdough", "rye bread"),
    ("learning piano", "learning guitar"), ("summer", "winter"), ("podcasts", "audiobooks"), ("mountains", "beaches"),
    ("a paper map", "a phone map"), ("pencils", "pens"), ("board games", "video games"), ("cycling to work", "taking the bus"),
    ("oatmeal", "toast"), ("vinyl records", "streaming"), ("early meetings", "late meetings"), ("hiking", "kayaking"),
    ("tabs", "spaces"), ("dark mode", "light mode"), ("camping", "hotels"), ("a long weekend", "a long vacation"),
    ("gardening", "baking"), ("jazz", "classical music"), ("handwritten notes", "typed notes"),
]
OPINION_TEMPLATES = w(
    """
which is better, {x} or {y}?
{x} or {y}: which would you pick?
do you prefer {x} or {y}?
what's your take on {x} versus {y}?
if you had to choose between {x} and {y}, which one?
am I better off with {x} or {y}?
{x} vs {y}: your honest opinion?
quick vote: {x} or {y}?
settle a debate for me: {x} or {y}?
what do you think is nicer, {x} or {y}?
tell me which you like more, {x} or {y}
would you go for {x} or {y}?
"""
)
KNOW_TEMPLATES = w(
    """
what is {c}?
explain {c} in simple terms
can you explain {c} to a ten-year-old?
give me a one-paragraph summary of {c}
why does {c} matter?
what should I know about {c}?
how would you describe {c} to a beginner?
I never understood {c}. Can you help?
tell me about {c}
what's the short version of {c}?
in two sentences, what is {c}?
quick explainer on {c}, please
"""
)
ACTIONS = [
    ("send an email to my landlord", "send emails"), ("play some jazz", "play music"), ("set an alarm for 7 am", "set alarms"),
    ("order a pizza", "order food"), ("turn off the living room lights", "control your lights"),
    ("call my mother", "make phone calls"), ("book a table for four on Friday", "book restaurants"),
    ("post this on social media", "post to social media"), ("take a photo of my desk", "take photos"),
    ("print this page", "print documents"), ("text my sister that I'm running late", "send text messages"),
    ("transfer fifty dollars to my savings account", "move money"), ("turn the thermostat down", "control a thermostat"),
    ("download the latest podcast episode", "download files"), ("water the plants", "water plants"),
    ("start a ten minute timer", "run timers"), ("buy tickets for the Saturday show", "buy tickets"),
    ("book me a taxi to the station", "book taxis"), ("play the next song", "play music"),
    ("delete my browser history", "change your browser"), ("restart my computer", "restart computers"),
    ("send a calendar invite to the team", "send invitations"), ("scan this document", "scan documents"),
    ("record a voice memo", "record audio"), ("open the garage door", "open doors"),
    ("reserve a library book", "reserve library books"), ("upload these files to the shared drive", "upload files"),
    ("fax this form to the clinic", "send faxes"), ("unlock my phone", "unlock devices"), ("draw me a picture of a fox", "draw pictures"),
]
ACTION_TEMPLATES = w(
    """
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
"""
)
REFUSALS = [
    "I can't {v}. I can search the web, read pages, work out dates and times, and keep notes for you.",
    "Sorry, I'm not able to {v}. Searching, reading a page, date and time maths and notes are what I can do.",
    "That's something I can't do: I can't {v}. I can look things up, read pages, calculate dates and manage your notes.",
    "I can't {v} from here. If it helps, I can search for information, read a page, do date maths or save a note.",
    "I don't have a way to {v}. I can search the web, read a page, handle dates and time zones, and keep your notes.",
    "No, I can't {v}. My tools cover web search, news, reading pages, dates and times, and notes.",
]
PHRASINGS["nt.knowledge"] = KNOW_TEMPLATES
PHRASINGS["nt.write"] = WRITE_TEMPLATES
PHRASINGS["nt.opinion"] = OPINION_TEMPLATES
PHRASINGS["nt.unsupported"] = ACTION_TEMPLATES
PHRASINGS["nt.unsupported"] = ACTION_TEMPLATES
PHRASINGS["nt.arith_add"] = w(
    """
what is {a} plus {b}?
{a} + {b}?
how much is {a} added to {b}?
quick maths: {a} plus {b}
add {a} and {b}
what do you get from {a} + {b}?
sum of {a} and {b}?
{a} and {b} together make what?
what's {a} and {b} added up?
tell me {a} plus {b}
{a} plus {b} equals?
can you add {a} to {b} for me?
"""
)
PHRASINGS["nt.arith_sub"] = w(
    """
what is {a} minus {b}?
{a} - {b}?
{a} take away {b}?
quick maths: {a} minus {b}
subtract {b} from {a}
what do you get from {a} - {b}?
difference between {a} and {b}?
what's left if I take {b} from {a}?
tell me {a} minus {b}
{a} minus {b} equals?
can you take {b} off {a} for me?
{a} less {b}?
"""
)
PHRASINGS["nt.arith_mul"] = w(
    """
what's {a} times {b}?
{a} x {b}
what do you get when you multiply {a} by {b}?
{a} multiplied by {b}?
quick maths: {a} times {b}
multiply {a} by {b}
what is {a} * {b}?
product of {a} and {b}?
tell me {a} times {b}
{a} times {b} equals?
can you multiply {a} and {b} for me?
{a} lots of {b}?
"""
)
PHRASINGS["nt.arith_pct"] = w(
    """
what's {p}% of {n}?
{p} percent of {n}?
what is {p} percent of {n}?
work out {p}% of {n}
{p}% of {n}, quickly
how much is {p} percent of {n}?
take {p}% of {n}: what is it?
tell me {p} percent of {n}
what's {p} per cent of {n}?
if I take {p}% off {n} what is the amount removed?
{n}, {p} percent of it?
can you find {p}% of {n}?
"""
)
PHRASINGS["nt.arith_units"] = w(
    """
how many {to} are in {n} {frm}?
{n} {frm} is how many {to}?
convert {n} {frm} to {to}
how many {to} in {n} {frm}?
what's {n} {frm} in {to}?
{n} {frm} equals how many {to}?
express {n} {frm} as {to}
tell me how many {to} make up {n} {frm}
{n} {frm}: how many {to}?
quick one: {n} {frm} in {to}?
how many {to} do {n} {frm} contain?
can you turn {n} {frm} into {to}?
"""
)
PHRASINGS["nt.arith_frac"] = w(
    """
what's {frac} of {n}?
{frac} of {n}?
what is {frac} of {n}?
work out {frac} of {n}
{frac} of {n}, quickly
how much is {frac} of {n}?
tell me {frac} of {n}
take {frac} of {n}: what is it?
if I keep {frac} of {n}, how much is that?
can you find {frac} of {n}?
{n}: what's {frac} of it?
give me {frac} of {n}
"""
)
PHRASINGS["nt.arith_div"] = w(
    """
what is {n} divided by {d}?
{n} / {d}?
{n} divided by {d}?
split {n} into {d} equal parts: how big is each?
what's {n} over {d}?
how many times does {d} go into {n}?
quick maths: {n} divided by {d}
divide {n} by {d}
tell me {n} divided by {d}
{n} shared among {d}: how much each?
{n} / {d} equals?
can you divide {n} by {d} for me?
"""
)
PHRASINGS["nt.arith_total"] = w(
    """
if I buy {k} {item} at ${c} each, what's the total?
{k} {item} at ${c} each: total cost?
how much for {k} {item} if each costs ${c}?
what do {k} {item} cost at ${c} apiece?
I need {k} {item} at ${c} each. What's the bill?
total for {k} {item} at ${c} per item?
{k} {item} priced at ${c}: how much altogether?
what's the price of {k} {item} when each one is ${c}?
buying {k} {item}, ${c} each: what do I owe?
${c} each, {k} {item}: how much?
work out the cost of {k} {item} at ${c} each
how much will {k} {item} come to at ${c} each?
"""
)


@intent("nt.knowledge", "", (), "nt", 4, kind="notool")
def _(rng, split):
    c = rng.choice(CONCEPTS)
    return Built({"c": c}, [])


@intent("nt.write", "", (), "nt", 2, kind="notool")
def _(rng, split):
    return Built({"s": rng.choice(WRITE_SUBJECTS)}, [])


@intent("nt.opinion", "", (), "nt", 2, kind="notool")
def _(rng, split):
    x, y = rng.choice(OPINIONS)
    if rng.random() < 0.5:
        x, y = y, x
    return Built({"x": x, "y": y}, [])


@intent("nt.unsupported", "", (), "nt", 3, kind="notool")
def _(rng, split):
    action, verb = rng.choice(ACTIONS)
    answer = rng.choice(REFUSALS).format(v=verb)
    return Built({"a": action}, [], answer=answer)


def num(answer: object) -> str:
    return str(answer)


@intent("nt.arith_add", "", (), "nt", 1, kind="notool")
def _(rng, split):
    a, b = rng.randint(12, 98), rng.randint(12, 98)
    return Built({"a": a, "b": b}, [], answer=num(a + b))


@intent("nt.arith_sub", "", (), "nt", 1, kind="notool")
def _(rng, split):
    a, b = rng.randint(40, 190), rng.randint(5, 39)
    return Built({"a": a, "b": b}, [], answer=num(a - b))


@intent("nt.arith_mul", "", (), "nt", 1, kind="notool")
def _(rng, split):
    a, b = rng.randint(3, 16), rng.randint(3, 16)
    return Built({"a": a, "b": b}, [], answer=num(a * b))


@intent("nt.arith_pct", "", (), "nt", 1, kind="notool")
def _(rng, split):
    p, n = rng.choice([10, 20, 25, 50]), rng.choice([20, 40, 60, 80, 120, 160, 200, 240, 360, 400, 500, 840])
    return Built({"p": p, "n": n}, [], answer=num(p * n // 100))


UNITS = [("hours", "minutes", 60), ("days", "hours", 24), ("weeks", "days", 7), ("minutes", "seconds", 60), ("years", "months", 12), ("dozens", "items", 12), ("hours", "seconds", 3600), ("days", "minutes", 1440)]


@intent("nt.arith_units", "", (), "nt", 1, kind="notool")
def _(rng, split):
    frm, to, factor = rng.choice(UNITS)
    n = rng.randint(2, 15)
    return Built({"n": n, "frm": frm, "to": to}, [], answer=num(n * factor))


@intent("nt.arith_frac", "", (), "nt", 1, kind="notool")
def _(rng, split):
    frac, d = rng.choice([("half", 2), ("a third", 3), ("a quarter", 4), ("a fifth", 5), ("a tenth", 10)])
    n = d * rng.randint(3, 60)
    return Built({"frac": frac, "n": n}, [], answer=num(n // d))


@intent("nt.arith_div", "", (), "nt", 1, kind="notool")
def _(rng, split):
    d, k = rng.choice([2, 3, 4, 5, 6, 8, 9]), rng.randint(3, 40)
    return Built({"n": d * k, "d": d}, [], answer=num(k))


@intent("nt.arith_total", "", (), "nt", 1, kind="notool")
def _(rng, split):
    k, c = rng.randint(2, 12), rng.randint(2, 19)
    item = rng.choice(["notebooks", "tickets", "pencils", "mugs", "plants", "stamps", "batteries", "seed packets", "bus passes"])
    return Built({"k": k, "c": c, "item": item}, [], answer=num(k * c))
