import json
import re

import pytest

import fakeweb
import score as S
import world as W
from data import Task
from sameness import canon_key, canon_words, note_bag


def task(ref, **kw):
    return Task(id="t", request="r", reference=[ref] if isinstance(ref, str) else ref, **kw)


def right(ref, model, **kw):
    return S.first_command_right(task(ref, **kw), model).right


def test_normal_form_of_queries():
    assert canon_key("pickup truck towing capacity") == canon_key("Towing capacity of pickup trucks!") == "capacity pickup towing truck"
    assert canon_words("the news") == ["new", "the"]  # only filler words: kept rather than emptied
    assert canon_key("glass") == "glass" and canon_key("buses") == "buse" and canon_key("gps") == "gps"  # ss and short words stay
    assert canon_key("AI") == canon_key("ai")


def test_fake_web_returns_the_same_results_for_equivalent_queries():
    pairs = [
        ("pickup truck towing capacity", "towing capacity of pickup trucks"),
        ("How to repot a cactus", "repot cactus"),
        ("Space", "space"),
        ("electric trucks", "Electric Truck"),
    ]
    def items(xml: str) -> list[str]:  # the feed's own title line echoes the raw query; the items are what tools read
        return re.findall(r"<item>.*?</item>", xml, re.S)

    for a, b in pairs:
        assert items(fakeweb.bing_web_rss(a)) == items(fakeweb.bing_web_rss(b))
        assert items(fakeweb.bing_news_rss(a)) == items(fakeweb.bing_news_rss(b))
        assert items(fakeweb.google_news_rss(a)) == items(fakeweb.google_news_rss(b)) and items(fakeweb.bing_news_rss(a))
        assert [i.url for i in fakeweb.search_hits(a)] == [i.url for i in fakeweb.search_hits(b)]
        assert fakeweb.is_empty_query(a) == fakeweb.is_empty_query(b) and fakeweb.is_empty_topic(a) == fakeweb.is_empty_topic(b)
    assert fakeweb.bing_news_rss("space") != fakeweb.bing_news_rss("games")
    assert items(fakeweb.bing_web_rss("rust async")) != items(fakeweb.bing_web_rss("rust async runtime"))


def test_headlines_still_contain_the_content_words():
    for q in ["towing capacity of pickup trucks", "Electric Trucks", "heat pumps", "tide pool ecology"]:
        stems = canon_words(q)
        for it in fakeweb.news_items(q):
            assert any(w in it.title.lower() for w in stems), (q, it.title)
        for hit in fakeweb.search_hits(q):
            assert any(w in hit.title.lower() for w in stems), (q, hit.title)


def test_empty_rule_uses_the_normal_form():
    empties = [q for q in (f"query number {i}" for i in range(500)) if fakeweb.is_empty_query(q)]
    assert 8 <= len(empties) <= 40
    for q in empties[:5]:
        assert fakeweb.is_empty_query(f"The {q.upper()}!")
    assert fakeweb.is_empty_query("zzyzx") and not fakeweb.is_empty_topic("Space") and not fakeweb.is_empty_topic("pickup trucks")


@pytest.mark.parametrize(
    "ref,model",
    [
        ("web_search -n 2 pickup truck towing capacity", "web_search -n 2 towing capacity of pickup trucks"),
        ("web_search -n 2 pickup truck towing capacity", 'web_search "Pickup Trucks Towing Capacity" -n 2'),
        ("web_search --urls-only how to repot a cactus", "web_search --urls-only repot cactus"),
        ("fetch_trending -n 2 space", "fetch_trending -n 2 Space"),
        ("fetch_trending -n 2 --json ai", "fetch_trending -n 2 --json AI"),
        ("fetch_trending -n 2 --urls-only 'electric trucks'", "fetch_trending -n 2 --urls-only 'Electric Truck'"),
    ],
)
def test_equivalent_free_text_calls_score_right(ref, model):
    assert right(ref, model)


@pytest.mark.parametrize(
    "ref,model",
    [
        ("web_search -n 2 pickup truck towing capacity", "web_search -n 3 pickup truck towing capacity"),  # wrong count
        ("web_search -n 2 --urls-only pickup truck", "web_search -n 2 pickup truck"),  # missing flag
        ("web_search -n 2 pickup truck towing capacity", "web_search -n 2 pickup truck towing"),  # different words
        ("fetch_trending -n 2 space", "fetch_trending -n 2 games"),  # different topic
        ("fetch_trending -n 2 --urls-only gardening", "fetch_trending -n 2 gardening"),
        ("readit https://harborridgecourier.example/news/how-glaciers-carve-valleys", "readit https://harborridgecourier.example/news/how-glaciers-carve-rivers"),
        ("readit https://harborridgecourier.example/news/how-glaciers-carve-valleys --max-chars 500", "readit https://harborridgecourier.example/news/how-glaciers-carve-valleys --max-chars 600"),
        ("dateit add today 30d", "dateit add today 31d"),
    ],
)
def test_real_differences_still_score_wrong(ref, model):
    assert not right(ref, model)


def test_normalize_casefolds():
    assert S.normalize("Topic: AI  \nNext Line\t") == "topic: ai\nnext line"


def test_note_bag_rules():
    assert note_bag("the wifi password is tulip42") == note_bag("Wifi password is tulip42.") == ("password", "tulip42", "wifi")
    assert note_bag("to buy milk") == note_bag("that buy milk") == note_bag("Buy milk!")
    assert note_bag("buy milk later") != note_bag("buy milk")
    assert note_bag("pay 40 dollars") != note_bag("pay 41 dollars")
    assert note_bag("visit on 2026-12-04") != note_bag("visit on 2026-12-05")


def test_memit_stores_compare_by_content_words_tags_subject_and_ids():
    ref = "memit add 'the wifi password is tulip42' --tag Home --about Cabin"
    assert right(ref, 'memit add "Wifi password is tulip42." --tag home --about cabin')
    assert not right(ref, "memit add 'wifi password is tulip43' --tag home --about cabin")  # different content word
    assert not right(ref, "memit add 'the wifi password is tulip42' --tag work --about cabin")  # different tag
    assert not right(ref, "memit add 'the wifi password is tulip42' --tag home --about lodge")  # different subject
    assert not right(ref, "memit add 'the wifi password is tulip42' --tag home")  # missing subject
    setup = ["memit add one", "memit add two"]
    assert right("memit update 2 'to buy the milk'", "memit update 2 'Buy milk.'", setup=setup)
    assert not right("memit update 2 'buy milk'", "memit update 1 'buy milk'", setup=setup)  # ids exact
    assert not right("memit forget 2", "memit forget 1", setup=setup)


def test_notes_printed_by_find_list_and_show_compare_loosely_by_text_but_exactly_by_id_and_tags():
    # the stored texts differ only in filler words and punctuation, so every read prints the same notes
    a = ["memit add 'the key is under the mat' --tag Home"]
    b = ["memit add 'Key is under mat.' --tag home"]
    with W.episode(a) as wa, W.episode(b) as wb:
        for cmd in ["memit list", "memit find key", "memit show 1", "memit list --json", "memit find key --json"]:
            ra, rb = W.run(cmd, wa), W.run(cmd, wb)
            assert S.loose_notes_stdout(ra.stdout) == S.loose_notes_stdout(rb.stdout), cmd
    with W.episode(["memit add 'the key is under the mat' --tag home"]) as wa, W.episode(["memit add 'the key is under the mat' --tag work"]) as wb:
        assert S.loose_notes_stdout(W.run("memit show 1", wa).stdout) != S.loose_notes_stdout(W.run("memit show 1", wb).stdout)
    with W.episode(["memit add 'the key is under the mat'"]) as wa, W.episode(["memit add 'the key is under the pot'"]) as wb:
        assert S.loose_notes_stdout(W.run("memit list --json", wa).stdout) != S.loose_notes_stdout(W.run("memit list --json", wb).stdout)


def test_the_state_snapshot_ignores_only_timestamps():
    with W.episode(["memit add 'x y z' --tag A"]) as w:
        snap = S.loose_state(W.state(w))
    data = json.loads(snap)
    assert data["notes"][0]["tags"] == ["a"] and data["notes"][0]["text"] == ["x", "y", "z"] and data["notes"][0]["id"] == 1
    assert "created_at" not in data["notes"][0]
