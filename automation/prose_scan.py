"""Mechanical prose checks, so the agent does not spend tokens looking for them."""

from __future__ import annotations

import re
from collections import Counter

WORD = re.compile(r"[^\W\d_][\w'’]*")
COMMON = set(
    "a an the and or but if so as at by for from in into of off on onto out over to up with down "
    "is was were be been being are am had has have do did does not no i he she it they we you him her "
    "his hers its their them me my your our us that this these those there then than when while where "
    "who what which how all one would could should can will just like back said didn't wasn't couldn't it's".split()
)
STOCK = {
    "held breath": r"breath (?:\w+ )?(?:didn['’]t|hadn['’]t) (?:know|realized?)|h[eo]ld(?:ing)? (?:his|her|their|my) breath|breath caught",
    "clenched jaw": r"jaw (?:clenched|tightened|set)|clenched (?:his|her|their|my) jaw",
    "racing heart": r"heart (?:raced|pounded|hammered|skipped)",
    "unreadable look": r"unreadable|something (?:flickered|shifted) (?:in|behind|across)",
    "'something like'": r"something (?:like|close to|akin to) (?:a |an )?\w+",
    "'not X, but Y'": r"\bnot (?:just |only |because )?[\w' ]{2,30}[,.;] but\b|\bIt was(?:n['’]t| not) [^.]{2,60}\. It was\b",
    "stock word": r"\b(?:testament to|tapestr(?:y|ies)|delv(?:e|ed|ing)|intricate|palpable)\b",
}
STOCK_LIMIT = 3


def snippet(text: str, start: int, end: int, words: int = 6) -> str:
    before = re.search(r"(?:\S+\s+){0,%d}\S*$" % words, text[max(0, start - 40 * words) : start])
    after = re.match(r"\S*(?:\s+\S+){0,%d}" % words, text[end : end + 40 * words])
    return " ".join((before.group() + text[start:end] + after.group()).split())


def stock_habits(text: str) -> list[str]:
    found = []
    for name, pattern in STOCK.items():
        hits = list(re.finditer(pattern, text, flags=re.I))
        if len(hits) >= STOCK_LIMIT:
            found.append(f"{name}: {len(hits)} times, e.g. \"{snippet(text, *hits[0].span(), 4)}\"")
    return found


def phrases(text: str, size: int = 4) -> Counter:
    counts: Counter = Counter()
    for sentence in re.split(r"[.!?;:\n\"“”]+", text):
        words = WORD.findall(sentence)
        for i in range(len(words) - size + 1):
            gram = words[i : i + size]
            if any(word[0].isupper() for word in gram[1:]):
                continue  # names repeat for good reasons
            lower = [word.lower() for word in gram]
            if sum(word not in COMMON for word in lower) >= 2:
                counts[" ".join(lower)] += 1
    return counts


def overused(chapters: dict[int, str], focus: int | None = None, limit: int = 5) -> list[str]:
    """Phrases used at least 4 times in at least 3 chapters."""
    total: Counter = Counter()
    where: dict[str, list[int]] = {}
    for number, text in chapters.items():
        for phrase, count in phrases(text).items():
            total[phrase] += count
            where.setdefault(phrase, []).append(number)
    found: list[str] = []
    used: list[set[str]] = []
    for phrase, count in total.most_common():
        if count < 4 or len(found) == limit:
            break
        words = set(phrase.split())
        if len(where[phrase]) < 3 or (focus is not None and focus not in where[phrase]):
            continue
        if any(len(words & other) >= 3 for other in used):
            continue  # overlaps a phrase already listed
        used.append(words)
        found.append(f'"{phrase}": {count} times, chapters {", ".join(map(str, where[phrase]))}')
    return found
