"""Word lists and sentence shapes for the frozen web. Everything here is invented: places, people,
publishers and hosts do not exist, and every link points at a `.example` host."""

import random
import re


def words(text: str) -> list[str]:
    return text.split("|")


PLACES = words(
    "Harbor Ridge|Brindlemoor|Quillon|Tarn Valley|Alder Fork|Westmere|Ashgrove|Calder Point|Dunmarrow|Eastlake Hollow|"
    "Fenwick Reach|Galloway Bend|Hollin Cross|Ironwell|Juniper Falls|Kestrel Bay|Lowmere|Marrowby|Northcote Vale|"
    "Oakhaven|Pennyroyal|Redfern Quay|Saltmarsh End|Thistledown|Umberley|Vantage Hill|Wrenfield|Yarrow Bridge|"
    "Zephyr Cove|Applewick|Bramblecombe|Cinder Mills|Drystone|Elmstead|Foxhollow|Gannet Rock|Hartsmere|Inglenook|"
    "Jessamy|Kirkwater|Larkspur Ford|Mistral Heights|Nettlebed|Oldcastle Green|Pinewood Gap|Quarry Hythe|"
    "Rookery Lane|Stonebridge Mere|Tolliver|Underhill Court|Violet Marsh|Whinmoor|Ashby Lock|Bellwether|"
    "Copperfield Rise|Dovetail|Embergate|Fairweather Dell"
)
FIRST = words(
    "Mara|Tobias|Imelda|Corwin|Linnea|Dashiell|Odalys|Prudence|Evander|Soledad|Barnaby|Wilhelmina|Casimir|Ottoline|"
    "Thaddeus|Marguerite|Lucian|Philippa|Anselm|Rosalind|Desmond|Fenella|Gideon|Henrietta|Ignatius|Josephine|Leopold|"
    "Matilda|Nikolai|Octavia|Percival|Quentin|Rhiannon|Silas|Tamsin|Ulrich|Verity|Warwick|Ximena|Yusuf|Zelda|"
    "Alaric|Beatrix|Cormac|Delphine|Emeric|Freya|Gareth|Honora|Isidore|Juno|Kasimir|Lavinia|Magnus|Nerys|Orson|"
    "Petra|Radley|Sunniva|Tiberius"
)
LAST = words(
    "Voss|Okafor|Lindqvist|Marchetti|Abernathy|Delacroix|Fairbairn|Grindlay|Haverford|Ivanova|Jessop|Kowalczyk|"
    "Lockhart|Montague|Nakamura Reyes|Oyelaran|Pemberton|Quist|Rutherglen|Sorensen|Thackeray|Ulloa|Vandermeer|"
    "Whitcombe|Xenakis|Yarborough|Zielinski|Ashcroft|Brightwater|Castellano|Dunmore|Ellsworth|Fontaine|Gallagher|"
    "Hargreave|Iyer|Jankowski|Kettering|Lamontagne|Maddox|Northrop|Ostrander|Prewitt|Quigley|Radcliffe|Stavros|"
    "Tolland|Underwood|Varga|Wetherby|Yeoman|Zamora|Aldous|Birch|Coulter|Draycott|Everhart|Falconer|Gunnarsson"
)
KINDS = words(
    "Courier|Ledger|Gazette|Herald|Dispatch|Tribune|Observer|Chronicle|Standard|Review|Bulletin|Journal|Beacon|"
    "Post|Times|Sentinel"
)
ORG_KINDS = words(
    "Water Board|Transit Authority|Research Institute|Heritage Society|Growers Cooperative|Harbour Trust|"
    "Friends of the Library|Engineering Guild|Weather Service|Community Fund|Maritime Museum|Planning Council|"
    "Skills Academy|Energy Cooperative|Observatory Society"
)
ROLES = words(
    "chair|director|spokesperson|lead researcher|treasurer|chief engineer|programme manager|coordinator|inspector|curator"
)
SECTIONS = words("news|local|business|science|world|features|culture|opinion|tech|life")
SITE_KINDS = words(
    "Reference|Wiki|Guide|Forum|Docs|Handbook|Notes|Library|Atlas|Almanac|Exchange|Workshop|Lab|Index"
)
ADJ = words(
    "quiet|steady|surprising|modest|sharp|careful|early|late|local|regional|renewed|tentative|broad|narrow|"
    "unusual|welcome|persistent|gradual|sudden|ambitious"
)
NOUNS = words(
    "plan|survey|report|proposal|trial|programme|review|forecast|agreement|pilot|study|audit|campaign|project"
)
THINGS = words(
    "bridges|water meters|bicycles|market stalls|weather stations|street lamps|bus shelters|allotments|"
    "greenhouses|ferries|signal boxes|public benches|reading rooms|charging points|rain gauges"
)
NAV = words("Home|News|Sport|Weather|Business|Culture|Opinion|Contact|About")
TECH_TERMS = words(
    "battery storage|open hardware|edge computing|mesh networks|quantum sensors|robot kitchens|solar tiles|"
    "satellite broadband|voice interfaces|chip packaging|smart grids|3D printing|drone delivery|wearable monitors|"
    "digital archives|low power displays"
)

HEAD_SHAPES = words(
    "{T} Draws Fresh Attention In {P}|What {N} Learned About {T}|{T}: A {A} Look From {P}|"
    "{P} Weighs New {T} Plan|{N} Explains Why {T} Matters Now|How {P} Is Changing Its Approach To {T}|"
    "{T} Faces {A} Test In {P}|Inside The {A} Rise Of {T}|{O} Backs {T} Pilot In {P}|"
    "Questions Grow Over {T} In {P}|Why {T} Is Back In The Spotlight|{P} Residents React To {T} Report|"
    "{N} Calls For {A} Review Of {T}|The Quiet Story Behind {T}|{T} Numbers Surprise {O}|"
    "A Year Of {T}: Lessons From {P}|{O} Publishes {A} {T} Survey|{T} Takes Centre Stage At {P} Meeting|"
    "From {P} To {P2}: The Spread Of {T}|{N} On The Future Of {T}"
)
SNIPPET_SHAPES = words(
    "A clear overview of {T}, with notes from {P} and a short list of sources.|"
    "{N} walks through {T} step by step, from the basics to the details that usually get missed.|"
    "Everything the {O} has published on {T}, in one place and updated this week.|"
    "Readers in {P} ask about {T}; this page collects the most common questions and the plain answers.|"
    "What changed with {T} in the last year, and what is still being argued about.|"
    "A short guide to {T} for newcomers, with a glossary and links to the original records.|"
    "Notes and figures on {T} gathered by volunteers around {P}.|"
    "How {T} works in practice, with examples from {P} and {P2}."
)

# Sentence shapes for article bodies. {T} topic phrase, {W} one topic word, {P}/{P2} places, {N}/{N2} people,
# {O} organisation, {A} adjective, {X} noun, {Th} things, {k} a small number, {pc} a percentage.
SENTENCES = words(
    "Work on {T} has moved slowly in {P}, according to people close to the {X}.|"
    "{N} said the {A} approach to {T} would be tested through the winter.|"
    "Few in {P} expected {T} to become a talking point this season.|"
    "The {O} has asked for more time before it publishes its findings on {T}.|"
    "Local volunteers say {W} has become part of daily life in {P}.|"
    "A {A} {X} released on Tuesday looks at {T} across {k} districts.|"
    "In {P2}, a similar {X} on {T} ended after {k} months.|"
    "Critics argue that {T} receives too little attention outside {P}.|"
    "Supporters point to the {A} results from {P2} as proof that {T} can work.|"
    "{N2} has followed {T} in {P} for more than {k} years.|"
    "The first meeting about {T} drew about {k}0 people to the old hall in {P}.|"
    "Nobody at the {O} would say how much the {X} on {T} will eventually cost.|"
    "For now, {T} remains a {A} experiment rather than a settled policy.|"
    "{N} described the mood in {P} as {A} but hopeful.|"
    "The figures were collected between March and October and checked twice by the {O}.|"
    "Several residents said {W} had changed the way they plan their week.|"
    "A short film about {T} will be shown at the library in {P} next month.|"
    "The {O} plans to repeat the {X} on {T} next spring.|"
    "Local shops in {P} report a {A} rise in questions about {W}.|"
    "Even so, the {X} leaves open the question of who pays for {T}.|"
    "Engineers from {P2} visited last week to compare notes on {T}.|"
    "{N} stressed that the early numbers on {T} could still change.|"
    "The {X} also found that {pc} of people in {P} had heard of {T}.|"
    "Schools in {P} have begun to include {W} in their projects.|"
    "A neighbouring council has asked to join the {X} on {T}.|"
    "Maps showing where {T} is most visible were pinned up beside the entrance.|"
    "Some of the {Th} involved in {T} date back to the 1990s.|"
    "The {O} says it will answer questions about {T} at its open evening.|"
    "{N2} called the {A} {X} \"a useful first step\" for {T}.|"
    "Not everyone is convinced, and {N} admitted that {T} still has gaps in its record.|"
    "Over the summer, {k} new {Th} were added in {P} as part of the {X}.|"
    "The paper trail on {T} stretches back to a {A} proposal filed in {P2}.|"
    "Weather delayed the survey of {T} twice, the {O} said.|"
    "Anyone in {P} can read the full {X} on {T} at the town office.|"
    "A second round of talks on {T} is expected after the holidays.|"
    "Behind the scenes, staff at the {O} spent weeks cleaning the data on {T}.|"
    "In interviews, people in {P} used the word {W} more often than any other.|"
    "The {X} describes {T} as {A}, and warns against reading too much into one year.|"
    "{N} has promised an update on {T} before the end of the month."
)
LIST_ITEMS = words(
    "The {A} {X} on {T}|Notes from the {O}|A map of {P}|Questions for {N}|The full figures for {W}|"
    "A short history of {T} in {P}|What {P2} did differently|Where to read more about {W}|Open evening at the {O}|"
    "Volunteer sign-up for {T}"
)
CODE_SNIPPETS = [
    "survey --area {slug} --since 2026-01-01\nsurvey export --format csv > {slug}.csv",
    "curl -s https://data.{host}.example/{slug}.json | jq '.records | length'",
    "[{slug}]\ninterval = {k}\nunits = metric\nsource = \"https://data.{host}.example/\"",
    "for site in {slug}-north {slug}-south; do\n  echo \"checking $site\"\ndone",
]
TABLE_HEADS = [
    ("Site", "Count", "Change"),
    ("District", "Readings", "Share"),
    ("Month", "Visitors", "Rating"),
    ("Station", "Reports", "Delay"),
]
STOP = frozenset(
    "a an the of in on at to for and or but with from by is are was were be as it its this that these those how "
    "why what when where who which into over under about after before up down out off than then so if not no against between through during without within new how why can could will would should still back more most just also only very here there".split()
)
SMALL = frozenset("a an the and or but for nor of in on at to from by with as vs via".split())


def title_case(text: str) -> str:
    out = []
    for i, w in enumerate(text.split()):
        if w.lower() in SMALL and i > 0:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def key_words(text: str) -> list[str]:
    toks = re.findall(r"[A-Za-z0-9]+", text)
    keep = [t for t in toks if t.lower() not in STOP]
    return keep or toks


def pick(rng: random.Random, seq: list[str]) -> str:
    return seq[rng.randrange(len(seq))]
