import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import fakeweb
import tools
import world as W

URLS = [
    "https://harborridgecourier.example/news/how-glaciers-carve-valleys",
    "https://quillonledger.example/2026/11/ferry-service-resumes-on-the-river",
    "https://docs.example/guide/tide-tables-for-beginners",
    "https://example.example/",
    "https://alderforkgazette.example/story/lantern-festival-returns-to-the-harbor-4821",
]


def digest(url: str) -> str:
    r = fakeweb.answer(url)
    return hashlib.sha256(r.body + str(r.status).encode()).hexdigest()


def test_same_url_gives_identical_bytes_in_another_process() -> None:
    here = Path(__file__).parent
    code = (
        "import sys, json; sys.path.insert(0, %r); import fakeweb, hashlib; urls = json.loads(sys.argv[1]); "
        "print(json.dumps([hashlib.sha256(fakeweb.answer(u).body + str(fakeweb.answer(u).status).encode()).hexdigest() for u in urls]))"
        % str(here)
    )
    other = json.loads(subprocess.run([sys.executable, "-c", code, json.dumps(URLS)], capture_output=True, text=True, check=True, env={"PYTHONHASHSEED": "123"}).stdout)
    assert other == [digest(u) for u in URLS]
    assert fakeweb.bing_news_rss("space") == fakeweb.bing_news_rss("space")
    assert fakeweb.ddg_html("rust async") == fakeweb.ddg_html("rust async")


def test_pages_have_the_promised_shape() -> None:
    lengths = []
    for i in range(150):
        page = fakeweb.build_page(f"https://harborridgecourier.example/news/story-number-{i}-about-tide-tables")
        paragraphs = sum(1 for k, _ in page.blocks if k in ("p", "p_html"))
        assert 6 <= paragraphs <= 20
        lengths.append(page.text_chars)
        text = " ".join(str(v) for k, v in page.blocks if k in ("p", "p_html"))
        for key in ("person", "percent", "date", "count"):
            assert page.facts[key] in re.sub(r"<[^>]+>", "", text), key
        assert "<nav>" in page.html and "cookie-banner" in page.html and "<footer>" in page.html and "newsletter" in page.html
        assert (page.published - fakeweb.NOW) > -timedelta(hours=72) and page.published <= fakeweb.NOW
    assert min(lengths) >= 1400 and max(lengths) <= 31000
    assert max(lengths) > 15000 and min(lengths) < 4000  # lengths really vary


def test_headlines_contain_the_topic_and_queries_differ() -> None:
    seen = set()
    for topic in ["space", "electric trucks", "tide pool ecology", "gardening", "3D printing", "rust async"]:
        items = fakeweb.news_items(topic)
        assert len(items) >= 30
        from sameness import canon_words
        words = canon_words(topic)
        assert all(any(w in it.title.lower() for w in words) for it in items), topic
        ages = [it.minutes for it in items]
        assert ages == sorted(ages) and 0 < ages[0] and ages[-1] <= 72 * 60
        seen.add(tuple(it.url for it in items[:5]))
    assert len(seen) == 6
    a, b = fakeweb.search_hits("how do heat pumps work"), fakeweb.search_hits("rust async")
    assert {h.url for h in a}.isdisjoint({h.url for h in b})
    assert fakeweb.ddg_html("a b") != fakeweb.ddg_html("c d")


def test_empty_rules() -> None:
    assert "No results" in fakeweb.ddg_html("zzyzx festival")
    assert "<item>" not in fakeweb.bing_web_rss("zzyzx festival")
    empties = [q for q in (f"query number {i}" for i in range(500)) if fakeweb.is_empty_query(q)]
    assert 8 <= len(empties) <= 40  # about one in 25


@pytest.fixture
def world():
    with W.episode() as w:
        yield w


def test_refused_commands_are_not_run(world) -> None:
    for line in [
        "ls -la", "bash -c 'memit list'", "memit list | head", "memit list > out.txt", "fetch_trending; ls", "memit list && ls",
        "", "   ", "$(memit list)", "memit add 'unterminated", "/usr/bin/memit list", "FOO=1 memit list", "python3 -c 1",
        "memit list\nls", "memit `ls`", "rm -rf /", "cat /etc/passwd",
    ]:
        r = W.run(line, world)
        assert r.refused and r.code == W.REFUSED and r.stdout == "", line
    assert not W.run("memit add 'a | b > c; d'", world).refused  # operators inside quotes are plain text
    assert W.run("memit list", world).stdout.strip().endswith("a | b > c; d")


def test_episode_state_is_isolated_and_preloaded() -> None:
    with W.episode(["memit add 'first note' --tag a"]) as a, W.episode() as b:
        assert "first note" in W.run("memit list", a).stdout
        assert W.run("memit list", b).stdout.strip() == "no results"
        W.run("memit add 'only in b'", b)
        assert "only in b" not in W.run("memit list", a).stdout
    with W.episode() as c:
        assert W.run("memit list", c).code == 3  # the earlier episodes left nothing behind
    with pytest.raises(W.SetupError):
        with W.episode(["memit add"]):
            pass
    with ThreadPoolExecutor(8) as pool:
        def one(i: int) -> str:
            with W.episode([f"memit add 'note {i}'"]) as w:
                return W.run("memit list", w).stdout
        outs = list(pool.map(one, range(16)))
    assert all(f"note {i}" in o and o.count("note") == 1 for i, o in enumerate(outs))


def test_environment_is_built_from_scratch(world, monkeypatch) -> None:
    monkeypatch.setenv("SECRET_FOR_TEST", "leak")
    env = W.environment(world)
    assert set(env) == {"PATH", "HOME", "TZ", "LC_ALL", "PYTHONDONTWRITEBYTECODE", "ITKIT_NOW", "ITKIT_HOME", "LLM_WEB_TOOLS_NOW", "LLM_WEB_TOOLS_REPLAY"}
    assert env["ITKIT_NOW"] == "2026-11-26T12:00:00-06:00" and env["LLM_WEB_TOOLS_NOW"] == "2026-11-26T18:00:00Z" and env["TZ"] == "UTC"
    assert W.run("dateit now", world).stdout.startswith("2026-11-26 18:00 UTC")


def test_stdin_is_closed_and_paths_are_hidden(world) -> None:
    assert W.run("readit -", world).code != 0  # no URL arrives on stdin
    stats = W.run("memit stats", world).stdout
    assert str(world.home) not in stats


FETCH = [
    "fetch_trending", "fetch_trending space", "fetch_trending -n 2 'electric trucks'", "fetch_trending --urls-only gardening",
    "fetch_trending --markdown chess", "fetch_trending --json coffee", "fetch_trending -n 3 space trucks", "fetch_trending --hours 24 -n 4 robotics",
    "fetch_trending --max-chars 300 games", "fetch_trending tech",
]
SEARCH = [
    "web_search rust async", "web_search -n 3 'pickup truck towing capacity'", "web_search --urls-only lighthouse keepers",
    "web_search --json how to repot a cactus", "web_search -n 2 --json tide tables", "web_search --max-chars 400 sourdough starter",
    "web_search how do heat pumps work", "web_search -n 12 beekeeping", "web_search --n 1 why is the sky blue", "web_search 'weather balloon'",
]
READ = [
    "readit https://harborridgecourier.example/news/how-glaciers-carve-valleys", "readit --max-chars 500 https://docs.example/guide/tide-tables",
    "readit --links https://quillonledger.example/2026/11/ferry-service-resumes", "readit --json https://example.example/",
    "readit https://alderforkgazette.example/story/lantern-festival-returns-to-the-harbor-4821", "readit --max-chars 2000 https://a.example/b/c-d-e",
    "readit --grep percent https://harborridgecourier.example/news/how-glaciers-carve-valleys", "readit --offset 1000 --max-chars 600 https://harborridgecourier.example/news/how-glaciers-carve-valleys",
    "readit https://long.example/almanac --max-chars 1500", "readit https://hop.example/start",
]


@pytest.mark.parametrize("line", FETCH + SEARCH + READ)
def test_go_tools_return_sensible_output(world, line: str) -> None:
    r = W.run(line, world)
    assert r.code == 0, (line, r.stderr)
    out = r.stdout.strip()
    assert out and ".example" in out
    if "--json" in line:
        json.loads(out)
    if line.startswith("readit") and "--json" not in line:
        assert out.startswith("# ") and "Source: https://" in out
        for noise in ("SITE BANNER", "We use cookies", "Join our newsletter", "Reader comments", "Subscribe to our weekly", "SVG TEXT"):
            assert noise not in out
    if line.startswith("fetch_trending -n 2"):
        assert len([ln for ln in out.splitlines() if re.match(r"\d+\. ", ln)]) == 2
    if line.startswith("web_search -n 3"):
        assert len([ln for ln in out.splitlines() if re.match(r"\d+\. ", ln)]) == 3


def test_google_wrapper_links_and_special_urls(world) -> None:
    feed = fakeweb.google_news_rss("space")
    link = re.search(r"https://news.google.com/rss/articles/([^?<]+)", feed).group(0)
    r = W.run(f"readit {link}", world)
    assert r.code == 0 and "# " in r.stdout
    gone = W.run(f"readit {fakeweb.SPECIAL_URLS['404']}", world)
    assert gone.code == 1 and "404" in gone.stderr
    forbidden = W.run(f"readit {fakeweb.SPECIAL_URLS['403']}", world)
    assert forbidden.code == 1 and "403" in forbidden.stderr
    spa = W.run(f"readit {fakeweb.SPECIAL_URLS['js']}", world)
    assert spa.code == 1 and "JavaScript" in spa.stderr
    pdf = W.run(f"readit {fakeweb.SPECIAL_URLS['pdf']}", world)
    assert pdf.code == 1 and "content type" in pdf.stderr
    hop = W.run(f"readit {fakeweb.SPECIAL_URLS['redirect']}", world)
    assert hop.code == 0 and "Source: https://hop.example/final" in hop.stdout
    long = W.run(f"readit {fakeweb.SPECIAL_URLS['long']} --max-chars 1000", world)
    assert long.code == 0 and "Continue with --offset" in long.stdout
    assert fakeweb.build_page(fakeweb.SPECIAL_URLS["long"]).text_chars > 200_000


def test_reddit_is_blocked_so_presets_fall_back_to_news(world) -> None:
    assert fakeweb.answer("https://www.reddit.com/r/space/hot.json?limit=25").status == 403
    r = W.run("fetch_trending -n 3 space", world)
    assert r.code == 0 and "r/" not in r.stdout


def test_hours_filter_does_something(world) -> None:
    everything = W.run("fetch_trending -n 40 --urls-only gardening", world).stdout.split()
    recent = W.run("fetch_trending -n 40 --hours 6 --urls-only gardening", world).stdout.split()
    assert 0 < len(recent) < len(everything)
    assert len(everything) > 25


def test_empty_search_exits_3(world) -> None:
    r = W.run("web_search zzyzx", world)
    assert r.code == 3 and "no results" in r.stdout
    assert W.run("web_search --json zzyzx", world).stdout.strip() == "[]"


def test_tool_table_reads_manuals_from_the_binaries() -> None:
    text = tools.manuals()
    for tool in tools.TOOLS:
        assert f"## {tool}" in text
    assert "--urls-only" in tools.manual("fetch_trending") and "--tz" in tools.manual("dateit") and "memit add" in tools.manual("memit")
    assert "web_read" not in tools.manual("readit")


def test_special_urls_file_matches_the_server() -> None:
    listed = json.loads((Path(__file__).parent.parent / "world" / "special_urls.json").read_text())
    assert listed == fakeweb.SPECIAL_URLS
    example = (Path(__file__).parent.parent / "world" / "example_page.html").read_text()
    assert example == fakeweb.build_page("https://harborridgecourier.example/news/how-glaciers-carve-valleys").html
