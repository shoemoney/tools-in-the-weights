"""What counts as the same call: the normal forms used to compare free-text arguments and note text."""

import re

STOPWORDS = frozenset("a an the of for about on in to and with is are what how latest news".split())


def words(text: str) -> list[str]:
    """Casefolded words with punctuation removed (apostrophes vanish, other marks split words)."""
    return re.findall(r"[^\W_]+", text.casefold().replace("'", "").replace("’", ""))


def stem(word: str) -> str:
    """Strip one plural `s` from words longer than three letters that do not end in `ss`."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def canon_words(text: str) -> list[str]:
    """Normal form of a query or topic: content words, singular, sorted. Word order, case, plurals, quotes and filler
    words do not change it. A text made only of filler words keeps its words."""
    ws = words(text)
    kept = [stem(w) for w in ws if w not in STOPWORDS] or [stem(w) for w in ws]
    return sorted(kept)


def canon_key(text: str) -> str:
    return " ".join(canon_words(text))


def note_bag(text: str) -> tuple[str, ...]:
    """A note's text as a bag of content words: casefolded, punctuation stripped, filler words and a leading
    `that` or `to` dropped."""
    ws = words(text)
    if ws and ws[0] in ("that", "to"):
        ws = ws[1:]
    return tuple(sorted(w for w in ws if w not in STOPWORDS))
