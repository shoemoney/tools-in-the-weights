"""Slot fillers for the request generator: topics, queries, URLs, zones, dates and notes.

Each pool keeps a quarter of its items out of the training split (a stable hash decides which), so validation
and test requests also meet slot values training never saw.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date, timedelta

import fakeweb
import lexicon as L


def bucket(item: object) -> int:
    return int.from_bytes(hashlib.sha256(str(item).encode()).digest()[:2], "big") % 4


class Pool:
    def __init__(self, items: list):
        seen: dict[str, object] = {}
        for item in items:
            seen.setdefault(str(item), item)
        self.train = [i for i in seen.values() if bucket(i) != 0]
        self.held = [i for i in seen.values() if bucket(i) == 0]

    def pick(self, rng: random.Random, split: str):
        if split != "train" and self.held and rng.random() < 0.6:
            return rng.choice(self.held)
        return rng.choice(self.train)

    def __len__(self) -> int:
        return len(self.train) + len(self.held)


def words(text: str) -> list[str]:
    return text.split("|")


TOPIC_SINGLE = Pool(
    [
        t
        for t in words(
            "space|trucks|games|tech|robotics|gardening|cycling|astronomy|chess|volcanoes|coffee|ferries|tides|bridges|"
            "beekeeping|glaciers|lighthouses|bread|cheese|kayaking|orchids|weather|trains|satellites|podcasts|origami|"
            "tea|skiing|sailing|archery|drones|batteries|telescopes|geology|birdwatching|woodworking|quilting|"
            "fossils|comets|monsoons|solar|hydrogen|paleontology|linguistics|calligraphy|puzzles|climbing|surfing|"
            "mushrooms|compost|beavers|owls|whales|permafrost|aurora|meteors|lanterns|pottery|jazz|"
            "typography|cartography|ceramics|locksmithing|rowing|curling|fencing|falconry|hiking|ballooning|mycology"
        )
        if not fakeweb.is_empty_topic(t)
    ]
)
TOPIC_MULTI = Pool(
    [
        t
        for t in words(
            "electric trucks|video games|pickup trucks|board games|solar power|deep sea mapping|urban farming|"
            "weather balloons|3D printing|open source hardware|rail travel|space telescopes|mountain biking|"
            "tiny houses|sourdough baking|ocean cleanup|mars rovers|bird migration|wind turbines|coral reefs|"
            "ancient maps|street food|quantum sensors|robot vacuums|e-bike batteries|public libraries|"
            "tide pool ecology|river restoration|night sky photography|vintage synthesizers|cave diving|"
            "desert farming|electric ferries|smart thermostats|fusion research|heat pumps|city gardens|"
            "wild swimming|trail running|space weather|home networking|film cameras|audio books|marine biology|"
            "antique clocks|rainwater harvesting|bike lanes|solar eclipses|ice fishing|rock climbing"
        )
        if not fakeweb.is_empty_topic(t)
    ]
)
QUERIES = Pool(
    [
        q
        for q in words(
            "how to repot a cactus|rust async runtime comparison|pickup truck towing capacity|best way to season a cast iron pan|"
            "tide tables for beginners|how do heat pumps work|linux kernel release schedule|sourdough starter troubleshooting|"
            "beginner telescope buying guide|history of the printing press|how to read a topographic map|"
            "python virtual environments explained|why do cats purr|how long do solar panels last|"
            "best hiking boots for wide feet|how are glaciers formed|what causes the northern lights|"
            "how to sharpen a kitchen knife|safe internal temperature for chicken|how to patch drywall|"
            "difference between baking soda and baking powder|how do vaccines train the immune system|"
            "electric bike conversion kit reviews|home composting for apartments|how to change a bicycle tube|"
            "what is a leap second|how to grow tomatoes from seed|word processors for writers|"
            "ssh key setup guide|docker image size tips|how to tie a bowline knot|quiet mechanical keyboards|"
            "how do noise cancelling headphones work|rainwater tank sizing|learning to play the cello as an adult|"
            "backyard chicken coop plans|monthly budget spreadsheet template|how to descale a kettle|"
            "caring for a sourdough starter while travelling|how many calories in a banana|"
            "weather balloon launch checklist|how to build a stone wall|public transit route planning tools|"
            "common houseplant pests|what is a tidal bore|how does a mechanical watch work|"
            "photography exposure triangle|how to brew cold coffee|vegetable garden layout for small yards|"
            "how to read a nutrition label|trail etiquette for mountain bikers|best note taking methods|"
            "how do lighthouses work|how to clean a cast iron skillet|marathon training plan for beginners|"
            "how to stop a squeaky door|soldering iron temperature guide|electric kettle safety|"
            "how to write a cover letter|why is the sky blue|knitting patterns for beginners|"
            "how to set up a home network|beekeeping supplies checklist|how to frame a picture|"
            "small space gardening ideas|best podcasts about history|how to recycle batteries|"
            "learn to juggle in a week|old growth forest facts|how to winterize a garden|"
            "migration routes of monarch butterflies|how does gps work|cheap ways to insulate windows|"
            "what to pack for a long train trip|vinyl record cleaning tips|"
            "how do tides affect fishing|how to measure a room for flooring|speed reading techniques|"
            "wood stove safety tips|how to bake focaccia|how bridges stay up|the rules of curling|"
            "how do escalators work|stargazing for kids|how to repair a bike chain|fastest way to learn touch typing"
        )
        if not fakeweb.is_empty_query(q)
    ]
)

PUBLISH_HOSTS = sorted(fakeweb.HOST_NAMES)
URL_SLUGS = words(
    "how-glaciers-carve-valleys|why-bridges-sway|the-quiet-rise-of-urban-beekeeping|inside-the-ferry-timetable-debate|"
    "what-the-tide-tables-do-not-show|a-year-of-solar-tiles-in-the-hills|lantern-festival-returns-to-the-harbor|"
    "how-bread-rises-and-why-it-sometimes-does-not|the-long-road-to-open-hardware|cave-diving-rules-explained|"
    "mapping-the-night-sky-from-a-balcony|the-case-for-slow-trains|library-hours-extended-for-winter|"
    "new-bike-lanes-open-on-the-old-quay|why-the-weather-service-changed-its-forecast-maps|"
    "seed-swap-draws-record-crowd|what-happened-to-the-lighthouse-keepers|a-field-guide-to-winter-mushrooms|"
    "council-weighs-a-water-meter-upgrade|meet-the-volunteers-who-count-owls|the-hidden-cost-of-cheap-batteries|"
    "ten-lessons-from-a-decade-of-home-networking|rain-gauge-network-doubles-in-size|"
    "trail-closures-and-what-they-mean-for-hikers|the-return-of-the-night-ferry|how-to-read-a-weather-map|"
    "engineers-test-a-new-kind-of-bus-shelter|study-finds-quiet-streets-help-birds|the-lost-art-of-hand-bookbinding|"
    "fusion-research-reaches-a-quiet-milestone|record-snowfall-closes-the-mountain-pass|"
    "where-the-city-gets-its-power|the-case-against-leaf-blowers|a-brief-history-of-the-zipper|"
    "volunteers-restore-the-old-signal-box|why-coral-reefs-matter-to-fishing-towns|"
    "a-beginners-guide-to-reading-tide-pools|what-heat-pumps-cost-in-practice|school-garden-wins-regional-prize|"
    "the-ferry-that-would-not-sink|how-to-spot-a-meteor-shower|market-stall-rents-frozen-for-a-year"
)


def make_urls() -> list[str]:
    rng = random.Random("urls")
    urls = []
    for slug in URL_SLUGS:
        for _ in range(16):
            host = rng.choice(PUBLISH_HOSTS)
            style = rng.randrange(3)
            section = rng.choice(L.SECTIONS)
            path = f"/{section}/{slug}" if style == 0 else f"/2026/11/{slug}" if style == 1 else f"/story/{slug}-{rng.randint(1000, 9999)}"
            urls.append(f"https://{host}.example{path}")
    return urls


URLS = Pool(make_urls())
LONG_URLS = Pool([u for u in make_urls() if fakeweb.build_page(u).text_chars > 12000])
MID_URLS = Pool([u for u in make_urls() if 9300 <= fakeweb.build_page(u).text_chars <= 11000])
SPECIAL = fakeweb.SPECIAL_URLS

ZONES = Pool(
    words(
        "Tokyo|Dallas|London|Sydney|Chicago|Berlin|Mumbai|Nairobi|Lagos|Auckland|Denver|Seoul|Cairo|Honolulu|Paris|Toronto|"
        "Madrid|Anchorage|New York|Los Angeles|Johannesburg|Karachi|Jakarta|Perth|UTC|Lisbon|Singapore|Dubai"
    )
)
CITY_QUERIES = Pool(words("Lagos|Nairobi|Lima|Oslo|Zurich|Perth|Vienna|Hanoi|Accra|Osaka|Tallinn|Dhaka|Almaty|Colombo|Helsinki|Cairo"))

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = [
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
    "November", "December",
]
ORDINALS = [("1", "first"), ("2", "second"), ("3", "third"), ("4", "fourth"), ("last", "last")]


@dataclass(frozen=True)
class D:
    """A calendar date in the forms a person writes it."""

    d: date

    @property
    def iso(self) -> str:
        return self.d.isoformat()

    @property
    def long(self) -> str:
        return f"{MONTHS[self.d.month - 1]} {self.d.day}, {self.d.year}"

    @property
    def short(self) -> str:
        return f"{MONTHS[self.d.month - 1][:3]} {self.d.day}"

    @property
    def us(self) -> str:
        return f"{self.d.month}/{self.d.day}/{self.d.year}"

    @property
    def day_month(self) -> str:
        return f"{self.d.day} {MONTHS[self.d.month - 1]} {self.d.year}"

    def form(self, rng: random.Random) -> tuple[str, str]:
        """(how to write it in a request, the form to type in a command)."""
        return rng.choice(
            [(self.long, self.iso), (self.iso, self.iso), (self.day_month, self.iso), (self.long, self.iso), (self.us, self.iso)]
        )


TODAY = date(2026, 11, 26)


def rand_date(rng: random.Random, lo: int = 3, hi: int = 760) -> D:
    return D(TODAY + timedelta(days=rng.randint(lo, hi)))


def when(rng: random.Random, lo: int = 3, hi: int = 700) -> tuple[str, str]:
    """(request text, command text) for a start date: today or a calendar date."""
    if rng.random() < 0.3:
        return rng.choice(["today", "now", "right now", "today"]), "today"
    return rand_date(rng, lo, hi).form(rng)


# ---- notes -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NoteSpec:
    text: str
    tags: tuple[str, ...]
    about: str
    key: str  # a word that finds this note and no other generated note
    when: str = ""  # an ISO date inside the text, if any


def person(rng: random.Random) -> str:
    return f"{rng.choice(L.FIRST)} {rng.choice(L.LAST)}"


def note_specs(rng: random.Random) -> NoteSpec:
    """One invented note. The key is unique to its template, so a search for it finds exactly this note."""
    kind = rng.randrange(22)
    p, p2 = person(rng), person(rng)
    first = p.split()[0]
    dt = rand_date(rng, 4, 400)
    place = rng.choice(L.PLACES)
    n = rng.randint(2, 40)
    drinks = ["green tea", "black coffee", "oat milk lattes", "mint tea", "cold brew", "hot chocolate"]
    dishes = ["lemon cake", "lentil soup", "plum jam", "oat bread", "pumpkin curry", "seed crackers"]
    gifts = ["a field notebook", "a brass compass", "a set of watercolours", "a pair of wool socks", "a seed library card"]
    items = ["ladder", "drill", "projector", "camping stove", "tile cutter", "folding table"]
    t = {
        0: NoteSpec(f"{p} prefers {rng.choice(drinks)}", ("people",), p, first.lower()),
        1: NoteSpec(f"Dentist appointment at {place} Clinic on {dt.iso}", ("health",), "", "dentist", dt.iso),
        2: NoteSpec(f"Passport renewal is due {dt.iso}", ("travel", "admin"), "", "passport", dt.iso),
        3: NoteSpec(f"Wifi password for the {place} cabin is {rng.choice(['maple', 'otter', 'quartz', 'lantern'])}-{n}{n}", ("home",), "", "cabin"),
        4: NoteSpec(f"{p}'s birthday is {dt.iso}", ("people", "birthday"), p, "birthday", dt.iso),
        5: NoteSpec(f"Parking at the {place} garage is on level {n % 6 + 1}", ("car",), "", "garage"),
        6: NoteSpec(f"Return the {rng.choice(items)} to {p} by {dt.iso}", ("errands",), p, "return", dt.iso),
        7: NoteSpec(f"Team standup moved to {rng.randint(8, 11)}:{rng.choice(['00', '15', '30'])} on Fridays", ("work",), "", "standup"),
        8: NoteSpec(f"{p} recommended the book {rng.choice(['The Salt Road', 'Quiet Engines', 'A Map of Small Hours', 'Paper Lanterns'])}", ("reading",), p, "recommended"),
        9: NoteSpec(f"Car service at {place} Motors is booked for {dt.iso}", ("car",), "", "service", dt.iso),
        10: NoteSpec(f"Gift idea for {p}: {rng.choice(gifts)}", ("gifts",), p, "gift"),
        11: NoteSpec(f"Recipe: {rng.choice(dishes)} needs {n % 5 + 2} eggs and {n % 4 + 1} cups of flour", ("cooking",), "", "recipe"),
        12: NoteSpec(f"Conference talk proposal is due {dt.iso}", ("work", "deadlines"), "", "proposal", dt.iso),
        13: NoteSpec(f"Plumber {p} can be reached on a number ending in {n}{n % 7}{n % 5}{n % 3}", ("home",), p, "plumber"),
        14: NoteSpec(f"Library books are due {dt.iso}", ("errands",), "", "library", dt.iso),
        15: NoteSpec(f"{p} and {p2} are visiting the {place} market on {dt.iso}", ("people", "plans"), p, "market", dt.iso),
        16: NoteSpec(f"Rent is due on the {n % 27 + 1}th of each month", ("money",), "", "rent"),
        17: NoteSpec(f"Allergy: {p} cannot eat {rng.choice(['walnuts', 'shellfish', 'sesame', 'kiwi'])}", ("people", "health"), p, "allergy"),
        18: NoteSpec(f"Flight {rng.choice(['QX', 'LB', 'TN'])}{rng.randint(100, 899)} leaves on {dt.iso} from gate {n}", ("travel",), "", "flight", dt.iso),
        19: NoteSpec(f"Tomatoes in the {place} allotment need watering every {n % 4 + 2} days", ("garden",), "", "tomatoes"),
        20: NoteSpec(f"Jury duty summons arrived, report on {dt.iso}", ("admin",), "", "jury", dt.iso),
        21: NoteSpec(f"Concert tickets for {place} Hall are in the blue folder, show is {dt.iso}", ("plans",), "", "concert", dt.iso),
    }[kind]
    return t


def note_set(rng: random.Random, k: int, need_date: bool = False, must: NoteSpec | None = None) -> list[NoteSpec]:
    """k distinct notes (distinct keys) in random order; ``must`` is among them when given."""
    chosen: dict[str, NoteSpec] = {}
    if must:
        chosen[must.key] = must
    guard = 0
    while len(chosen) < k and guard < 400:
        guard += 1
        n = note_specs(rng)
        if n.key not in chosen and not n.text.lower().count(must.key if must else "\0"):
            chosen[n.key] = n
    out = list(chosen.values())
    rng.shuffle(out)
    return out


def with_key(rng: random.Random, dated: bool | None = None) -> NoteSpec:
    for _ in range(200):
        n = note_specs(rng)
        if dated is None or bool(n.when) == dated:
            return n
    raise RuntimeError("no note found")
