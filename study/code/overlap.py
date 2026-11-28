"""Keep generated requests clear of a held-out test: no shared run of five words."""

import re


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))


def grams(text: str, n: int = 5) -> set[tuple[str, ...]]:
    toks = words(text)
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


URL = re.compile(r"https?://\S+")


class Blocker:
    """Rejects a request that shares any ``n``-word sequence with a held-out request.

    ``ignore_urls`` drops web addresses first: used against the round-one requests, whose addresses come from the same
    small pool the supplement draws from, so an address alone would otherwise block every request that names it."""

    def __init__(self, held_out: list[str], n: int = 5, ignore_urls: bool = False):
        self.n, self.ignore_urls = n, ignore_urls
        self.grams: set[tuple[str, ...]] = set()
        held_out = [self.clean(t) for t in held_out]
        self.whole = {" ".join(words(t)) for t in held_out}  # a request shorter than n words can only match whole
        for text in held_out:
            self.grams |= grams(text, n)

    def clean(self, text: str) -> str:
        return URL.sub(" ", text) if self.ignore_urls else text

    def __call__(self, request: str) -> bool:
        request = self.clean(request)
        return " ".join(words(request)) in self.whole or bool(grams(request, self.n) & self.grams)
