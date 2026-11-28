"""The frozen web: a local HTTP server that answers the replay protocol of the three Go tools.

Every request the tools would make arrives as ``GET /fetch?url=<original URL>&method=GET|POST[&body=<form body>]``.
What this server returns (status, headers, body) is treated as coming from the original URL. All content is
generated deterministically from the URL or query (a ``random.Random`` seeded with a hash of it), out of invented
publishers, people and places, and every link is a ``.example`` host. The same input gives byte-identical output in
any process. See ``world/README.md`` for the rules a test author needs.
"""

from __future__ import annotations

import base64
import hashlib
import html
import random
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

import lexicon as L
from sameness import canon_key, canon_words

NOW = datetime(2026, 11, 26, 18, 0, 0, tzinfo=timezone.utc)  # LLM_WEB_TOOLS_NOW
WINDOW_HOURS = 72
MIN_CHARS, MAX_CHARS = 1500, 30000

# Hosts that behave specially (documented in world/README.md).
HOST_404 = "missing.example"
HOST_403 = "private.example"
HOST_JS = "app.example"
HOST_HOP = "hop.example"
HOST_LONG = "long.example"
SPECIAL_URLS = {
    "404": f"https://{HOST_404}/gone",
    "403": f"https://{HOST_403}/members",
    "js": f"https://{HOST_JS}/dashboard",
    "redirect": f"https://{HOST_HOP}/start",
    "long": f"https://{HOST_LONG}/almanac",
    "pdf": "https://files.example/handbook.pdf",
}


def rng_for(*parts: str) -> random.Random:
    digest = hashlib.sha256("\x1f".join(parts).encode()).digest()
    return random.Random(int.from_bytes(digest[:16], "big"))


def norm(text: str) -> str:
    return " ".join(text.lower().split())


def hash_frac(text: str) -> float:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") / 2**64


def fresh_count(topic: str, hours: int) -> int:
    """How many items of a news topic are newer than ``hours`` hours (what `--hours` keeps)."""
    return sum(1 for it in news_items(topic) if it.minutes <= hours * 60)


PRESET_KEYS = {canon_key(t) for t in ("tech", "space", "trucks", "games", "technology", "latest technology", "pickup trucks", "video games")}


def is_empty_query(query: str) -> bool:
    """About one query in 25 finds nothing, decided by a hash of the query's normal form (sameness.canon_key);
    `zzyzx` always finds nothing."""
    q = canon_key(query)
    return "zzyzx" in q or int(hash_frac("empty-search:" + q) * 25) == 0


def is_empty_topic(topic: str) -> bool:
    """About one news topic in 40 has no items, on both news feeds (normal form again); the presets never do."""
    q = canon_key(topic)
    if q in PRESET_KEYS:
        return False
    return "zzyzx" in q or int(hash_frac("empty-news:" + q) * 40) == 0


def host_label(name: str) -> str:
    return L.slugify(name).replace("-", "")


HOST_NAMES: dict[str, str] = {
    host_label(f"{p} {k}"): f"{p} {k}" for p in L.PLACES for k in L.KINDS
} | {host_label(f"{p} {k}"): f"{p} {k}" for p in L.PLACES for k in L.SITE_KINDS}


HOST_LABELS = sorted(HOST_NAMES)


def publisher_for(rng: random.Random, kinds: list[str] | None = None) -> tuple[str, str]:
    name = f"{L.pick(rng, L.PLACES)} {L.pick(rng, kinds or L.KINDS)}"
    return name, host_label(name) + ".example"


def person(rng: random.Random) -> str:
    return f"{L.pick(rng, L.FIRST)} {L.pick(rng, L.LAST)}"


def age_minutes(url: str) -> int:
    """How long before the frozen now a page was published: 20 minutes to 72 hours, from a hash of the URL."""
    return 20 + int(hash_frac("age:" + url) * (WINDOW_HOURS * 60 - 20))


def published_at(url: str) -> datetime:
    return (NOW - timedelta(minutes=age_minutes(url))).replace(second=0)


def title_from_slug(slug: str) -> str:
    toks = [t for t in re.split(r"[-_+.]+", slug) if t]
    while toks and (toks[-1].isdigit() or re.fullmatch(r"[0-9a-f]{6,}", toks[-1])):
        toks.pop()
    return L.title_case(" ".join(toks))


def url_slug_words(url: str) -> list[str]:
    parts = urlsplit(url)
    segs = [s for s in parts.path.split("/") if s]
    for seg in reversed(segs):
        seg = re.sub(r"\.(html?|php|aspx?|txt|pdf)$", "", seg)
        title = title_from_slug(unquote(seg))
        if len(title.split()) >= 2:
            return title.split()
    return []


# ---- news and search listings -------------------------------------------------------------------------------------


@dataclass
class Item:
    title: str
    publisher: str
    host: str
    url: str
    minutes: int
    snippet: str = ""

    @property
    def published(self) -> datetime:
        return NOW - timedelta(minutes=self.minutes)


def topic_phrase(query: str) -> str:
    return L.title_case(canon_key(query) or "local news")


def fill(rng: random.Random, shape: str, topic: str) -> str:
    keys = L.key_words(topic) or [topic]
    subset = topic
    if len(keys) > 1 and rng.random() < 0.35:
        i = rng.randrange(len(keys))
        subset = " ".join(keys[i : i + 2])
    return (
        shape.replace("{T}", subset)
        .replace("{P2}", L.pick(rng, L.PLACES))
        .replace("{P}", L.pick(rng, L.PLACES))
        .replace("{N}", person(rng))
        .replace("{O}", f"{L.pick(rng, L.PLACES)} {L.pick(rng, L.ORG_KINDS)}")
        .replace("{A}", L.pick(rng, L.ADJ).title())
    )


def news_items(query: str, count: int = 40) -> tuple[Item, ...]:
    """Headlines for a topic, newest first, each containing the topic's (singular) content words. Seeded from the
    normal form of the topic, so word order, case, plurals and filler words give the same items."""
    return _news_items(canon_key(query), count)


@lru_cache(maxsize=4096)
def _news_items(key: str, count: int) -> tuple[Item, ...]:
    topic = topic_phrase(key)
    rng = rng_for("news", key)
    items: dict[str, Item] = {}
    for _ in range(count * 4):
        if len(items) >= count:
            break
        title = L.title_case(fill(rng, L.pick(rng, L.HEAD_SHAPES), topic))
        slug = L.slugify(title)
        if slug in items:
            continue
        name, host = publisher_for(rng)
        section = L.pick(rng, L.SECTIONS)
        style = rng.randrange(3)
        path = (
            f"/{section}/{slug}"
            if style == 0
            else f"/2026/11/{slug}"
            if style == 1
            else f"/story/{slug}-{rng.randint(1000, 9999)}"
        )
        url = f"https://{host}{path}"
        items[slug] = Item(title, name, host, url, age_minutes(url))
    return tuple(sorted(items.values(), key=lambda i: (i.minutes, i.url)))


def search_hits(query: str, count: int = 20) -> tuple[Item, ...]:
    return _search_hits(canon_key(query), count)


@lru_cache(maxsize=4096)
def _search_hits(key: str, count: int) -> tuple[Item, ...]:
    topic = topic_phrase(key)
    rng = rng_for("search", key)
    hits: dict[str, Item] = {}
    for _ in range(count * 4):
        if len(hits) >= count:
            break
        title = L.title_case(fill(rng, L.pick(rng, L.HEAD_SHAPES), topic))
        slug = L.slugify(title)
        if slug in hits:
            continue
        kinds = L.SITE_KINDS if rng.random() < 0.45 else L.KINDS
        name, host = publisher_for(rng, kinds)
        url = f"https://{host}/{rng.choice(['a', 'p', 'articles', 'pages', 'guide'])}/{slug}"
        snippet = fill(rng, L.pick(rng, L.SNIPPET_SHAPES), topic)
        hits[slug] = Item(f"{title} - {name}", name, host, url, age_minutes(url), snippet)
    return tuple(hits.values())


def google_id(url: str) -> str:
    raw = url.encode()
    n, varint = len(raw), bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        varint.append(byte | (0x80 if n else 0))
        if not n:
            break
    blob = b"\x08\x13\x22" + bytes(varint) + raw + b"\xd2\x01\x00"
    return base64.urlsafe_b64encode(blob).decode().rstrip("=")


def rfc1123(dt: datetime) -> str:
    return format_datetime(dt, usegmt=True)


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def bing_news_rss(query: str) -> str:
    items = [] if is_empty_topic(query) else news_items(query)
    head = (
        '<?xml version="1.0" encoding="utf-8" ?><rss version="2.0" xmlns:News="https://www.bing.com/news/search?q='
        f'{quote(query)}&amp;format=rss"><channel><title>{esc(query)} - BingNews</title>'
        f"<link>https://www.bing.com/news/search?q={quote(query)}&amp;format=rss</link><description>Search results</description>\n"
    )
    rows = []
    for n, it in enumerate(items):
        link = (
            f"http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid={1000 + n}"
            f"&amp;url={quote(it.url, safe='')}&amp;c={n % 7}&amp;mkt=en-us"
        )
        rows.append(
            f"<item><title>{esc(it.title)}</title><link>{link}</link><description>{esc(it.title)}.</description>"
            f"<pubDate>{rfc1123(it.published)}</pubDate><News:Source>{esc(it.publisher)}</News:Source></item>"
        )
    return head + "\n".join(rows) + "\n</channel></rss>"


def google_news_rss(query: str) -> str:
    items = [] if is_empty_topic(query) else news_items(query)
    head = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">'
        f'<channel><title>"{esc(query)}" - Google News</title>\n'
    )
    rows = [
        f"<item><title>{esc(it.title)} - {esc(it.publisher)}</title>"
        f"<link>https://news.google.com/rss/articles/{google_id(it.url)}?oc=5</link>"
        f"<pubDate>{rfc1123(it.published)}</pubDate>"
        f'<source url="https://{it.host}">{esc(it.publisher)}</source></item>'
        for it in items
    ]
    return head + "\n".join(rows) + "\n</channel></rss>"


def bing_web_rss(query: str) -> str:
    hits = [] if is_empty_query(query) else search_hits(query)
    rows = []
    for n, it in enumerate(hits):
        if n % 5 == 3:
            link = f"https://www.bing.com/ck/a?!&amp;&amp;p=x{n}&amp;u=a1{base64.urlsafe_b64encode(it.url.encode()).decode().rstrip('=')}&amp;ntb=1"
        else:
            link = it.url
        title = it.title.rsplit(" - ", 1)[0]
        rows.append(
            f"<item><title>{esc(title)}</title><link>{link}</link><description>{esc(it.snippet)}</description>"
            f"<pubDate>{rfc1123(it.published)}</pubDate></item>"
        )
    return (
        f'<?xml version="1.0" encoding="utf-8" ?><rss version="2.0"><channel><title>Bing: {esc(query)}</title>'
        f"<link>http://www.bing.com:80/search?q={quote(query)}</link><description>Search results</description>\n"
        + "\n".join(rows)
        + "\n</channel></rss>"
    )


def highlight(text: str, query: str) -> str:
    out = esc(text)
    for w in sorted(set(L.key_words(query)), key=len, reverse=True)[:3]:
        out = re.sub(rf"\b({re.escape(esc(w))})\b", r"<b>\1</b>", out, count=1, flags=re.I)
    return out


def ddg_html(query: str) -> str:
    head = f"<!DOCTYPE html><html><head><title>{esc(query)} at DuckDuckGo</title></head><body>\n"
    if is_empty_query(query):
        return head + '<div class="no-results">No results.</div></body></html>'
    ad_host = host_label(f"{query} deals")[:30] or "deals"
    ad = (
        '<div class="result results_links results_links_deep result--ad">\n  <div class="links_main links_deep result__body">\n'
        f'    <h2 class="result__title"><a rel="nofollow" class="result__a" href="//duckduckgo.com/y.js?ad_domain={ad_host}.example'
        f'&amp;ad_provider=bingv7aa&amp;u3=https%3A%2F%2F{ad_host}.example%2F">Best {esc(query)} deals - SPONSORED</a></h2>\n'
        f'    <a class="result__snippet" href="//duckduckgo.com/y.js?ad_domain={ad_host}.example">Buy now and save on {esc(query)}.</a>\n'
        "  </div>\n</div>\n"
    )
    rows = []
    for n, it in enumerate(search_hits(query)):
        title = it.title
        wrapped = f"//duckduckgo.com/l/?uddg={quote(it.url, safe='')}&amp;rut={hashlib.md5(it.url.encode()).hexdigest()[:10]}"
        rows.append(
            '<div class="result results_links results_links_deep web-result ">\n  <div class="links_main links_deep result__body">\n'
            f'    <h2 class="result__title"><a rel="nofollow" class="result__a" href="{wrapped}">{highlight(title, query)}</a></h2>\n'
            f'    <div class="result__extras"><a class="result__url" href="{wrapped}">{it.host}</a></div>\n'
            f'    <a class="result__snippet" href="{wrapped}">{highlight(it.snippet, query)}</a>\n  </div>\n</div>'
        )
    return head + '<div class="serp__results"><div id="links" class="results">\n' + ad + "\n".join(rows) + "\n</div></div></body></html>"


# ---- article pages -------------------------------------------------------------------------------------------------


@dataclass
class Page:
    url: str
    title: str
    publisher: str
    author: str
    published: datetime
    blocks: list[tuple[str, object]] = field(default_factory=list)
    facts: dict[str, str] = field(default_factory=dict)
    links: list[str] = field(default_factory=list)
    html: str = ""

    @property
    def text_chars(self) -> int:
        n = 0
        for kind, val in self.blocks:
            n += len(val) if isinstance(val, str) else sum(len(str(v)) for v in val)  # type: ignore[arg-type]
        return n


MONTH_DAYS = [("December", 31), ("January", 31)]


class Ctx:
    """Slot values for the sentences of one page."""

    def __init__(self, rng: random.Random, topic: str):
        self.rng, self.topic = rng, topic
        keys = L.key_words(topic)
        self.word = max(keys, key=len).lower() if keys else topic.lower()
        self.places = [L.pick(rng, L.PLACES) for _ in range(4)]
        self.people = [person(rng) for _ in range(3)]
        self.org = f"{self.places[0]} {L.pick(rng, L.ORG_KINDS)}"
        self.deck: list[str] = []

    def sentence(self) -> str:
        r = self.rng
        if not self.deck:  # every shape once before any repeats
            self.deck = list(L.SENTENCES)
            r.shuffle(self.deck)
        s = self.deck.pop()
        return (
            s.replace("{T}", self.topic.lower())
            .replace("{W}", self.word)
            .replace("{P2}", self.places[1])
            .replace("{P}", self.places[0] if r.random() < 0.6 else self.places[2])
            .replace("{N2}", self.people[1])
            .replace("{N}", self.people[0] if r.random() < 0.6 else self.people[2])
            .replace("{O}", self.org)
            .replace("{A}", L.pick(r, L.ADJ))
            .replace("{X}", L.pick(r, L.NOUNS))
            .replace("{Th}", L.pick(r, L.THINGS))
            .replace("{pc}", f"{r.randint(12, 88)} percent")
            .replace("{k}", str(r.randint(2, 9)))
        )


def plan_length(rng: random.Random, host: str) -> tuple[int, int]:
    """(paragraphs, sentences per paragraph): six to twenty paragraphs, 1,500 to 30,000 characters in all."""
    if host == HOST_LONG:
        return 1100, 3
    target = int(MIN_CHARS * (MAX_CHARS / MIN_CHARS) ** rng.random())
    paragraphs = max(6, min(20, round(target / 450)))
    per = max(2, round(target / paragraphs / 98))
    return paragraphs, per


def build_page(url: str) -> Page:
    return _build_page(url)


@lru_cache(maxsize=2048)
def _build_page(url: str) -> Page:
    parts = urlsplit(url)
    host = (parts.hostname or "site.example").lower()
    rng = rng_for("page", url)
    slug_words = url_slug_words(url)
    ctx_seed = rng_for("ctx", url)
    title = (
        " ".join(slug_words)
        if slug_words
        else L.title_case(f"{L.pick(ctx_seed, L.ADJ)} {L.pick(ctx_seed, L.NOUNS)} in {L.pick(ctx_seed, L.PLACES)}")
    )
    topic = " ".join(L.key_words(title)[:3]) or title
    label = host.split(".")[0] if host.count(".") == 1 else host.rsplit(".", 2)[-2]
    publisher = HOST_NAMES.get(label, L.title_case(label.replace("-", " ")))
    ctx = Ctx(rng, topic)
    author = ctx.people[0]
    n_par, per = plan_length(rng, host)
    section = L.pick(rng, L.SECTIONS)

    facts = {
        "person": ctx.people[1],
        "role": L.pick(rng, L.ROLES),
        "org": ctx.org,
        "percent": f"{rng.randint(11, 89)} percent",
        "date": f"{rng.choice(['December', 'January'])} {rng.randint(2, 28)}",
        "money": f"${rng.randint(2, 98)}.{rng.randint(1, 9)} million",
        "count": f"{rng.randint(41, 980)} {L.pick(rng, L.THINGS)}",
        "place": ctx.places[0],
    }
    fact_sentences = [
        f"{facts['person']}, {facts['role']} of the {facts['org']}, said interest in {ctx.word} had grown {facts['percent']} since last year.",
        f"A public meeting about {topic.lower()} is set for {facts['date']} at the town hall in {facts['place']}.",
        f"The {L.pick(rng, L.NOUNS)} sets aside {facts['money']} for {topic.lower()} in {facts['place']}.",
        f"Inspectors counted {facts['count']} across {facts['place']} last month.",
    ]
    spots = [
        rng.randrange(0, max(1, n_par // 3)),
        rng.randrange(n_par // 3, max(n_par // 3 + 1, 2 * n_par // 3)),
        rng.randrange(2 * n_par // 3, n_par),
        rng.randrange(n_par // 2, n_par),
    ]
    by_spot: dict[int, list[str]] = {}
    for s, spot in zip(fact_sentences, spots):
        by_spot.setdefault(spot, []).append(s)

    related: list[str] = []
    blocks: list[tuple[str, object]] = []
    long_page = host == HOST_LONG
    code_at = rng.randrange(2, n_par) if rng.random() < 0.3 and not long_page else -1
    table_at = rng.randrange(2, n_par) if rng.random() < 0.3 and not long_page else -1
    list_at = rng.randrange(1, n_par) if rng.random() < 0.7 else -1
    for i in range(n_par):
        if i and (i % (4 if not long_page else 40) == 0):
            blocks.append(("h2", L.title_case(f"{L.pick(rng, L.ADJ)} {L.pick(rng, L.NOUNS)} notes {ctx.word}")))
        sents = [ctx.sentence() for _ in range(per + rng.randint(-1, 1))]
        for extra in by_spot.get(i, []):
            sents.insert(rng.randrange(len(sents) + 1), extra)
        text = " ".join(dict.fromkeys(sents))
        if rng.random() < 0.3:
            target = f"https://{L.pick(rng, HOST_LABELS)}.example/{section}/{L.slugify(ctx.sentence())[:40]}"
            related.append(target)
            words = text.split(" ")
            j = rng.randrange(len(words))
            words[j] = f"<a href=\"{target}\">{html.escape(words[j])}</a>"
            text = " ".join(esc(w) if not w.startswith("<a ") else w for w in words)
            blocks.append(("p_html", text))
        else:
            blocks.append(("p", text))
        if i == list_at:
            blocks.append(("ul", [_item(ctx) for _ in range(rng.randint(3, 6))]))
        if i == code_at:
            slug = L.slugify(topic)[:24] or "site"
            snippet = L.pick(rng, L.CODE_SNIPPETS).format(slug=slug, host=host_label(publisher)[:14] or "data", k=rng.randint(2, 9))
            blocks.append(("pre", snippet))
        if i == table_at:
            head = L.pick(rng, [list(h) for h in L.TABLE_HEADS])
            rows = [[L.pick(rng, L.PLACES), str(rng.randint(40, 990)), f"{rng.choice(['+', '-'])}{rng.randint(1, 19)} percent"] for _ in range(rng.randint(3, 5))]
            blocks.append(("table", [head] + rows))

    page = Page(url, title, publisher, author, published_at(url), blocks, facts, related)
    page.html = render_page(page, section, ctx)
    return page


def _item(ctx: Ctx) -> str:
    r = ctx.rng
    return (
        L.pick(r, L.LIST_ITEMS)
        .replace("{T}", ctx.topic.lower())
        .replace("{W}", ctx.word)
        .replace("{P2}", ctx.places[1])
        .replace("{P}", ctx.places[0])
        .replace("{N}", ctx.people[0])
        .replace("{O}", ctx.org)
        .replace("{A}", L.pick(r, L.ADJ))
        .replace("{X}", L.pick(r, L.NOUNS))
    )


def render_page(p: Page, section: str, ctx: Ctx) -> str:
    out: list[str] = []
    for kind, val in p.blocks:
        if kind == "p":
            out.append(f"<p>{esc(str(val))}</p>")
        elif kind == "p_html":
            out.append(f"<p>{val}</p>")
        elif kind == "h2":
            out.append(f"<h2>{esc(str(val))}</h2>")
        elif kind == "ul":
            out.append("<ul>" + "".join(f"<li>{esc(str(v))}</li>" for v in val) + "</ul>")  # type: ignore[union-attr]
        elif kind == "pre":
            out.append(f'<pre><code class="language-sh">{html.escape(str(val))}\n</code></pre>')
        elif kind == "table":
            rows = val  # type: ignore[assignment]
            body = "".join(
                "<tr>" + "".join(f"<{'th' if n == 0 else 'td'}>{esc(c)}</{'th' if n == 0 else 'td'}>" for c in row) + "</tr>"
                for n, row in enumerate(rows)  # type: ignore[arg-type]
            )
            out.append(f"<table>{body}</table>")
    stamp = p.published.strftime("%B %-d, %Y at %H:%M UTC")
    nav = "".join(f'<li><a href="/{w.lower()}">{w}</a></li>' for w in L.NAV)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{esc(p.title)}</title>\n"
        f'<meta property="og:title" content="{html.escape(p.title)}">\n'
        "<style>.x{color:red}</style>\n<script>window.track=function(){return 'tracking'};</script>\n</head>\n<body>\n"
        f'<header class="site-header"><a href="/">{esc(p.publisher)}</a><h1>{esc(p.publisher.upper())} SITE BANNER</h1></header>\n'
        f"<nav><ul>{nav}</ul></nav>\n"
        '<div class="cookie-banner">We use cookies. Accept all cookies to continue.</div>\n'
        '<div id="page">\n  <aside class="promo">Subscribe to our weekly digest today</aside>\n  <article>\n'
        f"    <h1>{esc(p.title)}</h1>\n"
        f'    <p class="byline">By {esc(p.author)}, {esc(p.publisher)}</p>\n'
        f'    <p class="dateline"><time datetime="{p.published.strftime("%Y-%m-%dT%H:%M:%SZ")}">Published {stamp}</time></p>\n    '
        + "\n    ".join(out)
        + '\n    <div class="newsletter"><h3>Join our newsletter</h3><form action="/subscribe"><input name="email"><button>Sign up</button></form></div>\n'
        "  </article>\n  <div class=\"comments\">Reader comments: first!</div>\n</div>\n"
        f"<footer><p>Copyright {esc(p.publisher)}. All rights reserved.</p></footer>\n"
        "<svg><text>SVG TEXT</text></svg>\n<noscript>Please enable JavaScript</noscript>\n</body>\n</html>\n"
    )


JS_PAGE = (
    '<!DOCTYPE html><html><head><title>Loading</title><script src="/bundle.js"></script></head>\n'
    '<body><div id="root"></div><noscript>You need to enable JavaScript to run this app.</noscript></body></html>\n'
)
FORBIDDEN = "<html><head><title>403 Forbidden</title></head><body><h1>Forbidden</h1><p>Members only.</p></body></html>"
REDDIT_BLOCK = (
    "<html><head><title>Blocked</title></head><body><h1>whoa there, pardner!</h1>"
    "<p>Your request has been blocked due to a network policy.</p></body></html>"
)


# ---- request handling ----------------------------------------------------------------------------------------------


@dataclass
class Reply:
    status: int
    body: bytes
    content_type: str = "text/html; charset=utf-8"
    headers: dict[str, str] = field(default_factory=dict)


def text_reply(body: str, status: int = 200, ctype: str = "text/html; charset=utf-8") -> Reply:
    return Reply(status, body.encode(), ctype)


def answer(url: str, method: str = "GET", body: str = "") -> Reply:
    parts = urlsplit(url)
    host, path = (parts.hostname or "").lower(), parts.path
    query = parse_qs(parts.query)
    q = (query.get("q") or [""])[0]
    if host in ("www.bing.com", "bing.com"):
        if path == "/news/search":
            return text_reply(bing_news_rss(q), ctype="application/rss+xml; charset=utf-8")
        if path == "/search":
            return text_reply(bing_web_rss(q), ctype="application/rss+xml; charset=utf-8")
    if host == "news.google.com":
        if path.startswith("/rss/search"):
            return text_reply(google_news_rss(q), ctype="application/rss+xml; charset=utf-8")
        if path.startswith("/rss/headlines/section/topic/"):
            return text_reply(google_news_rss("technology"), ctype="application/rss+xml; charset=utf-8")
        if path.startswith("/rss/articles/"):
            return Reply(404, b"unknown article", "text/plain")
    if host.endswith("reddit.com"):
        return text_reply(REDDIT_BLOCK, 403)
    if host == "html.duckduckgo.com":
        form = parse_qs(body) if method == "POST" else query
        return text_reply(ddg_html((form.get("q") or [""])[0]))
    if host == HOST_404:
        return text_reply("<html><head><title>Not Found</title></head><body><h1>404</h1><p>Nothing here.</p></body></html>", 404)
    if host == HOST_403:
        return text_reply(FORBIDDEN, 403)
    if host == HOST_JS:
        return text_reply(JS_PAGE)
    if host == HOST_HOP and path in ("/start", "/middle"):
        nxt = "/middle" if path == "/start" else "/final"
        return Reply(302, b"", "text/plain", {"Location": f"https://{HOST_HOP}{nxt}"})
    if path.lower().endswith(".pdf"):
        return Reply(200, b"%PDF-1.4\n% frozen world\n", "application/pdf")
    if path.lower().endswith(".txt"):
        page = build_page(url)
        text = "\n\n".join(str(v) for k, v in page.blocks if k == "p")
        return text_reply(f"{page.title}\n\n{text}\n", ctype="text/plain; charset=utf-8")
    return text_reply(build_page(url).html)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args: object) -> None:  # silence
        pass

    def do_GET(self) -> None:
        req = urlsplit(self.path)
        if req.path != "/fetch":
            reply = Reply(404, b"not a replay request", "text/plain")
        else:
            args = parse_qs(req.query, keep_blank_values=True)
            url = (args.get("url") or [""])[0]
            method = (args.get("method") or ["GET"])[0]
            body = (args.get("body") or [""])[0]
            try:
                reply = answer(url, method, body)
            except Exception as exc:  # a bug in the generator must show up as a failed fetch, not a hang
                reply = Reply(500, f"fake web error: {exc}".encode(), "text/plain")
        self.send_response(reply.status)
        self.send_header("Content-Type", reply.content_type)
        self.send_header("Content-Length", str(len(reply.body)))
        for k, v in reply.headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(reply.body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256


_server: Server | None = None
_lock = threading.Lock()


def start() -> str:
    """Start the fake web once per process on a free port; returns its address."""
    global _server
    with _lock:
        if _server is None:
            _server = Server(("127.0.0.1", 0), Handler)
            threading.Thread(target=_server.serve_forever, daemon=True).start()
        host, port = _server.server_address[:2]
        return f"http://{host}:{port}"
