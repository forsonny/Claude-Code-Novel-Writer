"""Find physical details in the prose itself and spot the ones that disagree.

This covers details nobody wrote in a continuity record. It is deliberately
cautious: when it cannot tell whose eyes are meant, it says so or stays quiet.
"""

from __future__ import annotations

import re
from collections import Counter

from prose_scan import snippet

EYES = "blue|green|brown|hazel|gr[ea]y|amber|violet|golden|gold"
HAIR = "black|brown|blond|blonde|red|auburn|gr[ea]y|white|silver|golden|chestnut|copper|ginger"
ADJ = r"(?:(?:very |so |almost )?[a-z]+(?:,| and)? ){0,2}?"
UNITS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER = rf"\d{{1,3}}|(?:{'|'.join(TENS)})(?:[- ](?:{'|'.join(UNITS[:9])}))?|{'|'.join(reversed(UNITS))}"
PART = "hand|arm|wrist|shoulder|leg|knee|ankle|foot|cheek|eyebrow|ear"
HURT = r"scar|bandag|missing|limp|burn|broke|splint|stitch|wound|lame|prosthe|sprain|cut\b"
BE = r"(?:was|were|is|are|had been|looked|:)"

PATTERNS = {
    "eyes": [
        rf"\b(?P<v>(?:{EYES})(?:[- ](?:{EYES}))?)[- ](?:[a-z]+ )?eye(?:s|d)\b",
        rf"\beyes(?: {BE}|:) (?:a |an |the )?{ADJ}(?P<v>(?:{EYES})(?:[- ](?:{EYES}))?)\b",
    ],
    "hair": [
        rf"\b(?P<v>{HAIR})[- ](?:[a-z]+ )?hair(?:ed)?\b",
        rf"\bhair(?: {BE}|:) (?:a |an |the )?{ADJ}(?P<v>{HAIR})\b",
    ],
    "age": [rf"\b(?P<v>{NUMBER})[- ]years?[- ]old\b", rf"\bage(?:d|:)? (?P<v>{NUMBER})\b"],
    "handed": [r"\b(?P<v>left|right)[- ]handed\b"],
    "side": [rf"\b(?P<v>left|right) (?P<part>{PART})\b"],
}
COMPILED = {kind: [re.compile(p, re.I) for p in patterns] for kind, patterns in PATTERNS.items()}
NOT_NAMES = set(
    "the a an and but or if when then he she it they we you his her their my your our its this that these "
    "those there here what who why how where no yes not now one two mr mrs ms dr sir lady lord god monday tuesday wednesday thursday "
    "friday saturday sunday january february march april may june july august september october november december "
    "chapter all some every after before by for from in into of on once only so still to with as at i i'm i'd i'll i've oh well".split()
)


def number_value(text: str) -> int:
    text = text.lower()
    if text.isdigit():
        return int(text)
    total = 0
    for word in re.split(r"[- ]", text):
        total += UNITS.index(word) + 1 if word in UNITS else (TENS.index(word) + 2) * 10
    return total


def normal(kind: str, value: str) -> frozenset:
    if kind == "age":
        return frozenset([number_value(value)])
    value = value.lower().replace("gray", "grey").replace("blonde", "blond").replace("golden", "gold")
    return frozenset(re.split(r"[- ]", value))


def capital_names(texts: dict[int, str]) -> Counter:
    """Capitalized words that appear in the middle of a sentence."""
    found: Counter = Counter()
    for text in texts.values():
        found.update(
            re.sub(r"['’]s?$", "", word)
            for word in re.findall(r"(?<=[a-z,] )([A-Z][a-z][\w'’-]*)", text)
        )
    return Counter({w: c for w, c in found.items() if w.lower() not in NOT_NAMES})


def alias_map(known: list[str], texts: dict[int, str]) -> dict[str, str]:
    """Each usable word of a name -> the full name. Shared words, such as surnames, are left out."""
    owners: dict[str, set[str]] = {}
    for name in known:
        for word in re.findall(r"[^\W\d_][\w'’-]{2,}", name):
            if word[0].isupper() and word.lower() not in NOT_NAMES:
                owners.setdefault(word, set()).add(name)
    aliases = {word: next(iter(names)) for word, names in owners.items() if len(names) == 1}
    for word, count in capital_names(texts).items():
        if count >= 3 and word not in owners:
            aliases[word] = word
    return aliases


def names_in(text: str, aliases: dict[str, str]) -> list[str]:
    words = (re.sub(r"['’]s?$", "", w) for w in re.findall(r"[A-Z][\w'’-]*", text))
    return list(dict.fromkeys(aliases[w] for w in words if w in aliases))


HE = re.compile(r"\b(?:he|him|his)\b", re.I)
SHE = re.compile(r"\b(?:she|her|hers)\b", re.I)


def learn_pronouns(texts: dict[int, str], aliases: dict[str, str]) -> dict[str, str]:
    """Name -> 'he' or 'she', from sentences that name one person and use one kind of pronoun."""
    votes: dict[str, Counter] = {}
    for text in texts.values():
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            names = names_in(sentence, aliases)
            he, she = bool(HE.search(sentence)), bool(SHE.search(sentence))
            if len(names) == 1 and he != she:
                votes.setdefault(names[0], Counter())["he" if he else "she"] += 1
    return {
        name: count.most_common(1)[0][0]
        for name, count in votes.items()
        if count.most_common(1)[0][1] >= 3 and count.most_common(1)[0][1] >= 0.75 * sum(count.values())
    }


def fit_pronoun(names: list[str], context: str, genders: dict[str, str]) -> list[str]:
    used = re.findall(r"\b(he|his|him|she|her|hers)\b", context, re.I)
    if not used:
        return names
    wanted = "he" if used[-1].lower().startswith("hi") or used[-1].lower() == "he" else "she"
    return [name for name in names if genders.get(name, wanted) == wanted]


def owners_of(text: str, start: int, end: int, aliases: dict[str, str], narrator: str, genders: dict[str, str]) -> list[str]:
    """Who a detail belongs to. One name is certain, several mean unsure, none means unknown."""
    para = text.rfind("\n\n", 0, start) + 1
    before = text[para:start]
    sentences = re.split(r"(?<=[.!?])[\"”’']?\s+", before)
    here = sentences[-1]
    near = " ".join(here.split()[-4:])
    possessive = re.findall(r"\b([A-Z][\w-]*)['’]s?\b(?! (?:was|were|is|had))", near)
    if possessive and possessive[-1] in aliases:
        return [aliases[possessive[-1]]]
    if re.search(r"\b(?:my)\b", near, re.I):
        return [narrator] if narrator and before.count('"') % 2 == 0 and before.count("“") == before.count("”") else []
    if re.search(r"\byour\b", near, re.I):
        return []
    if re.match(r" of\b", text[end:]):
        return []  # "the red hair of a stranger"
    pronoun = re.search(r"\b(?:his|her|their|he|she)\b", here, re.I)
    if names := fit_pronoun(names_in(here, aliases), near, genders):
        return names
    if not pronoun:
        after = re.match(r"[^.!?\n]*", text[end:]).group()
        return names_in(after, aliases)[:1] if re.match(r"\s*[A-Z]", after) else []
    for sentence in reversed(sentences[:-1][-3:]):
        if names := fit_pronoun(names_in(sentence, aliases), here, genders):
            return names
    return []


def extract(text: str, chapter: int, aliases: dict[str, str], narrator: str = "", owner: str = "", genders: dict[str, str] | None = None) -> list[dict]:
    found = []
    for kind, patterns in COMPILED.items():
        for pattern in patterns:
            for hit in pattern.finditer(text):
                label = kind
                if kind == "side":
                    left = max(text.rfind(c, 0, hit.start()) for c in ".!?\n")
                    right = re.search(r"[.!?\n]|$", text[hit.end() :]).start() + hit.end()
                    if not re.search(HURT, text[left + 1 : right], re.I):
                        continue
                    label = f"injured {hit['part'].lower()}"
                people = [owner] if owner else owners_of(text, *hit.span(), aliases, narrator, genders or {})
                if people:
                    found.append(
                        {
                            "who": people, "kind": label, "chapter": chapter,
                            "value": normal(kind, hit["v"]), "said": hit["v"].lower(),
                            "quote": snippet(text, *hit.span(), 8),
                        }
                    )
    return found


def agree(kind: str, a: frozenset, b: frozenset) -> bool:
    if kind == "age":
        return abs(next(iter(a)) - next(iter(b))) <= 1  # birthdays happen
    return bool(a & b)


def place(chapter: int) -> str:
    return f"ch {chapter}" if chapter else "character file"


def index(details: list[dict]) -> dict[str, dict[str, list[dict]]]:
    """Name -> kind -> details, using only those with one clear owner."""
    out: dict[str, dict[str, list[dict]]] = {}
    for item in sorted(details, key=lambda d: d["chapter"]):
        if len(item["who"]) == 1:
            out.setdefault(item["who"][0], {}).setdefault(item["kind"], []).append(item)
    return dict(sorted(out.items()))


def describe(details: list[dict]) -> dict[str, str]:
    """One short line per person, such as 'eyes green (ch 2, 9); age 34 (ch 1)'."""
    lines = {}
    for name, kinds in index(details).items():
        parts = []
        for kind, items in kinds.items():
            where: dict[str, list[int]] = {}
            for item in items:
                where.setdefault(item["said"], []).append(item["chapter"])
            for said, chapters in where.items():
                shown = list(dict.fromkeys(map(place, chapters)))[:3]
                parts.append(f"{kind} {said} ({', '.join(shown)})")
        lines[name] = "; ".join(parts)
    return lines


def conflicts(details: list[dict], accepted: list[str], focus: int | None = None) -> list[str]:
    known = index(details)
    found = []

    def report(name: str, kind: str, old: dict, new: dict, unsure: bool = False) -> None:
        if focus is not None and focus not in (old["chapter"], new["chapter"]):
            return
        text = f"{name}, {kind}: {old['said']} in {place(old['chapter'])} (\"{old['quote']}\") but {new['said']} in {place(new['chapter'])} (\"{new['quote']}\")"
        found.append(text + (" [not sure who is meant]" if unsure else ""))

    for name, kinds in known.items():
        for kind, items in kinds.items():
            if f"{name}|{kind}".lower() in accepted:
                continue
            seen: list[frozenset] = [items[0]["value"]]
            for item in items[1:]:
                if not any(agree(kind, value, item["value"]) for value in seen):
                    report(name, kind, items[0], item)
                    seen.append(item["value"])
    for item in details:
        if len(item["who"]) < 2:
            continue
        histories = [known.get(name, {}).get(item["kind"]) for name in item["who"]]
        if all(histories) and not any(agree(item["kind"], h["value"], item["value"]) for hs in histories for h in hs):
            if not any(f"{name}|{item['kind']}".lower() in accepted for name in item["who"]):
                report(" or ".join(item["who"]), item["kind"], histories[0][0], item, True)
    return found


def one_apart(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) == len(b):
        differ = [i for i in range(len(a)) if a[i] != b[i]]
        return len(differ) == 1 or (
            len(differ) == 2 and differ[1] == differ[0] + 1 and a[differ[0]] == b[differ[1]] and a[differ[1]] == b[differ[0]]
        )
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def misspelled(texts: dict[int, str], known: list[str], accepted: list[str], focus: int | None = None) -> list[str]:
    """Rare names one letter away from a recorded name."""
    words = {w for name in known for w in re.findall(r"[A-Z][a-z][\w-]{2,}", name)}
    found = []
    for rare, count in capital_names(texts).items():
        if count > 2 or rare in words or f"{rare}|name".lower() in accepted:
            continue
        for name in sorted(words):
            if rare[0] == name[0] and one_apart(rare, name) and not rare.startswith(name) and not name.startswith(rare):
                chapters = [n for n, text in texts.items() if re.search(rf"\b{re.escape(rare)}\b", text)]
                if focus is None or focus in chapters:
                    found.append(f"name '{rare}' in ch {', '.join(map(str, chapters))} may be a misspelling of '{name}'")
                break
    return found
