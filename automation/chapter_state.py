#!/usr/bin/env python3
"""Chapter status, continuity records, reminders, and draft protection.

  chapter_state.py start [N] [--revise]        gather everything needed for a chapter into one file
  chapter_state.py finish N [complete|draft]   check the chapter's record, then update everything
  chapter_state.py continuity A-B              gather what a continuity check of A-B needs
  chapter_state.py find WORDS [A-B]            show short passages that mention something
  chapter_state.py report                      whole-book checklist: gaps, threads, repetition
  chapter_state.py accept NAME DETAIL          stop reporting an intended change, e.g. accept "Mara Voss" hair
  chapter_state.py next                        suggest the user's next step
  chapter_state.py tips on|off                 turn token-saving reminders on or off
  chapter_state.py reviewed continuity|pacing N   record a finished review through chapter N
  chapter_state.py mark N complete|draft|auto  override the word-count guess
  chapter_state.py snapshot N                  save a copy of chapter N before changing it
  chapter_state.py sync [--quiet]              rebuild tracking from the manuscript
  chapter_state.py guard                       Claude Code PreToolUse hook (JSON on stdin)
  chapter_state.py tip-hook session|stop       Claude Code hooks that show reminders
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path

import details
import prose_scan
import tips

ROOT = Path(__file__).resolve().parent.parent
CHAPTERS = ROOT / "manuscript" / "chapters"
PLANNING = ROOT / "planning"
NOTES = PLANNING / "chapter-notes"
TRACKING = PLANNING / "tracking.json"
LEDGER = PLANNING / "continuity.md"
CONTEXT = PLANNING / "chapter-context.md"
PENDING_TIP = PLANNING / "pending-tip.txt"
CHECK = PLANNING / "continuity-check.md"
SNAPSHOTS = ROOT / "backups" / "chapters"
CHAPTER_RE = re.compile(r"^chapter-(\d+)\.md$")

DEFAULT_TARGET = 3000
SUBSTANTIAL = 500
REVIEW_EVERY = {"continuity": 3, "pacing": 5}
FLAGS = {"continuity": "continuity-flag.txt", "pacing": "planning-flag.txt"}
RECENT = 4  # chapters whose records are shown in full to the writer
STATE_SHOWN = 8  # older STATE lines shown per character; the rest stay in continuity.md
SINGLE = ("WHEN", "WHERE", "SUMMARY", "END")
FACTS = ("STATE", "KNOWS", "CANON")
THREADS = ("OPEN", "CLOSE")
EDIT_SNAPSHOT_GAP = 600  # seconds; a run of small edits shares one snapshot


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_tracking() -> dict:
    """Unlike derived files, tracking.json holds decisions, so never discard a broken one."""
    if not TRACKING.exists():
        return {}
    try:
        data = json.loads(TRACKING.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return data
    except (OSError, ValueError) as exc:
        raise SystemExit(f"ERROR: fix planning/tracking.json first: {exc}")


def next_step() -> str:
    flags = {
        kind: (PLANNING / name).read_text(encoding="utf-8")
        for kind, name in FLAGS.items()
        if (PLANNING / name).exists()
    }
    return tips.next_step(
        load(PLANNING / "plot-progress.json"), load_tracking(), load(PLANNING / "novel-outline.json"), flags
    )


def suggest(done: str, chapter: bool = False, revisions: int = 0) -> None:
    if load_tracking().get("tips", True):
        tips.deliver(tips.after_work(done, next_step(), chapter, revisions), PENDING_TIP)


def tip_hook(kind: str) -> None:
    """A reminder must never get in the way, so any failure stays silent."""
    try:
        event = json.load(sys.stdin)
        if not load_tracking().get("tips", True):
            return
        if kind == "session":
            PENDING_TIP.unlink(missing_ok=True)
            if event.get("source") != "compact":
                sync(quiet=True)
                tips.show("next, " + next_step())
        elif PENDING_TIP.exists():
            text = PENDING_TIP.read_text(encoding="utf-8")
            PENDING_TIP.unlink()
            tips.show(text)
        else:
            tips.show(tips.size_tip(event))
    except (Exception, SystemExit):
        return


def positive_int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def target_words(number: int, outline: dict, style: dict) -> int:
    """Chapter's own target, then the style guide's, then the default."""
    chapters = outline.get("chapters")
    entry = None
    if isinstance(chapters, dict):
        entry = chapters.get(str(number)) or chapters.get(f"chapter_{number}")
    elif isinstance(chapters, list):
        for item in chapters:
            if isinstance(item, dict) and positive_int(item.get("number")) == number:
                entry = item
    own = positive_int(entry.get("target_words")) if isinstance(entry, dict) else None
    return own or positive_int(style.get("chapter_target_words")) or DEFAULT_TARGET


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def scan() -> list[dict]:
    outline = load(PLANNING / "novel-outline.json")
    style = load(PLANNING / "style-guide.json")
    marks = load_tracking().get("marks", {})
    rows = []
    for path in CHAPTERS.glob("chapter-*.md"):
        match = CHAPTER_RE.match(path.name)
        if not match:
            continue
        number = int(match.group(1))
        words = len(path.read_text(encoding="utf-8", errors="replace").split())
        target = target_words(number, outline, style)
        mark = marks.get(str(number))
        if mark == "complete":
            status = "complete"
        elif mark == "draft":
            status = "in_progress"
        elif words >= target:
            status = "complete"
        elif words >= SUBSTANTIAL:
            status = "in_progress"
        else:
            status = "minimal"
        rows.append(
            {
                "number": number,
                "path": path,
                "words": words,
                "target": target,
                "status": status,
                "status_source": "marked" if mark else "word_count",
            }
        )
    return sorted(rows, key=lambda row: row["number"])


class Record:
    """One chapter's continuity record: planning/chapter-notes/chapter-N.md."""

    def __init__(self, number: int, text: str):
        self.number = number
        self.text = "\n".join(
            line for line in text.splitlines() if line.strip() and not line.startswith("#")
        )
        self.single: dict[str, str] = {}
        self.facts: list[list[str]] = []  # [tag, subject, text]
        self.errors: list[str] = []
        last = None
        for raw in self.text.splitlines():
            line = re.sub(r"^\s*[-*]\s+", "", raw).strip()
            match = re.match(r"^([A-Z]{3,})(?:\s+([^:]+?))?\s*:\s*(.*)$", line)
            if not match:
                if last is None:
                    self.errors.append(f"not a record line: {line[:60]}")
                elif isinstance(last, str):
                    self.single[last] += " " + line
                else:
                    last[2] += " " + line
                continue
            tag, subject, body = match.group(1), (match.group(2) or "").strip(), match.group(3).strip()
            if tag in SINGLE:
                self.single[tag] = body
                last = tag
            elif tag in FACTS + THREADS:
                if not subject:
                    self.errors.append(f"{tag} needs a name before the colon: {line[:60]}")
                last = [tag, subject.lower() if tag in THREADS else subject, body]
                self.facts.append(last)
            else:
                self.errors.append(f"unknown tag {tag}: {line[:60]}")
        self.errors += [f"missing {tag}" for tag in SINGLE if not self.single.get(tag)]


def load_records() -> dict[int, Record]:
    records = {}
    for path in NOTES.glob("chapter-*.md"):
        match = CHAPTER_RE.match(path.name)
        if match:
            number = int(match.group(1))
            records[number] = Record(number, path.read_text(encoding="utf-8", errors="replace"))
    return dict(sorted(records.items()))


def stale_records(rows: list[dict], tracking: dict, records: dict[int, Record]) -> list[int]:
    noted = tracking.get("noted", {})
    return [
        row["number"]
        for row in rows
        if row["words"] >= SUBSTANTIAL
        and (
            row["number"] not in records
            or records[row["number"]].errors
            or noted.get(str(row["number"])) != digest(row["path"])
        )
    ]


def threads(records: dict[int, Record], before: int | None = None) -> dict[str, dict]:
    """Thread id -> where it opened, what it is, and where it closed."""
    found: dict[str, dict] = {}
    for number, record in records.items():
        if before is not None and number >= before:
            break
        for tag, key, body in record.facts:
            if tag == "OPEN":
                found.setdefault(key, {"opened": number, "text": body, "closed": None})
            elif tag == "CLOSE" and key in found:
                found[key].update(closed=number, how=body)
    return found


def entities(records: dict[int, Record]) -> dict[str, list[tuple[int, str, str]]]:
    found: dict[str, list[tuple[int, str, str]]] = {}
    for number, record in records.items():
        for tag, subject, body in record.facts:
            if tag in FACTS:
                found.setdefault(subject, []).append((number, tag, body))
    return dict(sorted(found.items()))


def thread_line(key: str, item: dict) -> str:
    end = f" -> closed ch {item['closed']}: {item['how']}" if item["closed"] else ""
    return f"- {key} (ch {item['opened']}): {item['text']}{end}"


def ledger(records: dict[int, Record], only: set[str] | None = None) -> str:
    """Everything recorded, grouped by timeline, subject, and thread."""
    out = ["## Timeline"]
    for number, record in records.items():
        s = record.single
        out.append(f"- {number} | {s.get('WHEN', '?')} | {s.get('WHERE', '?')} | {s.get('SUMMARY', '?')}")
    out.append("\n## Facts by subject")
    for subject, facts in entities(records).items():
        if only is None or subject in only:
            out.append(f"### {subject}")
            out += [f"- {number} {tag}: {body}" for number, tag, body in facts]
    out.append("\n## Threads")
    out += [thread_line(key, item) for key, item in threads(records).items()]
    return "\n".join(out) + "\n"


def write_ledger(records: dict[int, Record], rows: list[dict]) -> None:
    if records:
        found = details.describe(prose_details(rows, records)[0])
        seen = "\n".join(f"- {name}: {line}" for name, line in found.items())
        LEDGER.write_text(
            "# Continuity file\n\nGenerated from planning/chapter-notes/. Edit those, not this.\n\n"
            + ledger(records)
            + (f"\n## Physical details found in the prose by script\n{seen}\n" if seen else ""),
            encoding="utf-8",
        )


def record_problems(records: dict[int, Record]) -> list[str]:
    """Contradictions a script can spot without reading prose."""
    found = []
    known = threads(records)
    for number, record in records.items():
        for tag, key, _ in record.facts:
            if tag == "CLOSE" and (key not in known or known[key]["opened"] > number):
                found.append(f"chapter {number} closes thread '{key}' before it was opened")
    for subject, facts in entities(records).items():
        died = next((n for n, tag, body in facts if tag == "STATE" and re.match(r"(?:is |now )?(?:dead|dies|died|killed)\b", body, re.I)), None)
        later = [n for n, tag, _ in facts if died and n > died and tag in ("STATE", "KNOWS")]
        if later:
            found.append(f"{subject} is dead in chapter {died} but has new facts in chapter {later[0]}")
    return found


def chapter_texts(rows: list[dict]) -> dict[int, str]:
    return {row["number"]: row["path"].read_text(encoding="utf-8", errors="replace") for row in rows}


def prose_details(rows: list[dict], records: dict[int, Record]) -> tuple[list[dict], dict[int, str]]:
    """Physical details from the prose, the records, and the character files."""
    texts = chapter_texts(rows)
    style = load(PLANNING / "style-guide.json")
    planned_people = load(ROOT / "characters/character-knowledge.json")
    people = {
        subject for r in records.values() for tag, subject, _ in r.facts if tag in ("STATE", "KNOWS")
    } | {key for key in planned_people if key[:1].isupper()}
    aliases = details.alias_map(sorted(people), texts)
    pov = str(style.get("pov_character") or "")
    narrator = pov if pov[:1].isupper() and "first" in str(style.get("voice")) else ""
    found = []
    for name in people:
        if name in planned_people:
            found += details.extract("\n".join(outline_lines(planned_people[name])), 0, {}, owner=name)
    for path in (ROOT / "characters").glob("*.md"):
        body = path.read_text(encoding="utf-8", errors="replace").replace("*", "")
        owner = details.names_in(path.stem.replace("-", " ").replace("_", " ").title(), aliases)
        if len(owner) == 1:
            found += details.extract(body, 0, {}, owner=owner[0])
    for number, record in records.items():
        for tag, subject, body in record.facts:
            if tag == "STATE":
                found += details.extract(body, number, {}, owner=subject)
    genders = details.learn_pronouns(texts, aliases)
    for number, text in texts.items():
        found += details.extract(text, number, aliases, narrator, genders=genders)
    return found, texts


def prose_conflicts(rows: list[dict], records: dict[int, Record], focus: int | None = None) -> list[str]:
    found, texts = prose_details(rows, records)
    accepted = load_tracking().get("accepted", [])
    return details.conflicts(found, accepted, focus) + details.misspelled(texts, list(entities(records)), accepted, focus)


def find(args: list[str]) -> None:
    """Print short passages instead of making the agent open chapters."""
    first, last = 1, 10**9
    if len(args) > 1 and (match := re.fullmatch(r"(\d+)(?:-(\d+))?", args[-1])):
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        args = args[:-1]
    if not args:
        raise SystemExit(__doc__)
    pattern = re.compile(r"\s+".join(re.escape(word) for word in " ".join(args).split()), re.I)
    shown = total = 0
    for number, text in chapter_texts([r for r in scan() if first <= r["number"] <= last]).items():
        end = -1
        for hit in pattern.finditer(text):
            total += 1
            if hit.start() < end or shown == 20:
                continue
            line = text.count("\n", 0, hit.start()) + 1
            print(f"chapter-{number}.md:{line}: ...{prose_scan.snippet(text, *hit.span(), 30)}...")
            end = hit.end() + 150
            shown += 1
    print(f"{total} matches, {shown} passages shown." + (" Narrow it with more words or a range such as 4-9." if shown == 20 else ""))


def report() -> None:
    sync(quiet=True)
    rows, records = scan(), load_records()
    outline = load(PLANNING / "novel-outline.json").get("chapters")
    numbers = [row["number"] for row in rows]
    planned_numbers = [positive_int(str(k).replace("chapter_", "")) for k in outline] if isinstance(outline, dict) else []
    top = max(numbers + [n for n in planned_numbers if n], default=0)

    def show(title: str, items: list[str]) -> None:
        print(f"{title}: " + ("none" if not items else ""))
        for item in items:
            print(f"- {item}")

    print(f"{len(rows)} chapters, {sum(row['words'] for row in rows):,} words")
    show("Missing chapters", [str(n) for n in range(1, top + 1) if n not in numbers])
    show("Duplicate chapter numbers", [str(n) for n in sorted({n for n in numbers if numbers.count(n) > 1})])
    show("Unfinished chapters", [f"{r['number']}: {r['words']:,} of {r['target']:,} words" for r in rows if r["status"] != "complete"])
    show("Records needed", [str(n) for n in load(PLANNING / "plot-progress.json")["records_needed"]])
    show("Threads still open", [thread_line(k, v)[2:] for k, v in threads(records).items() if not v["closed"]])
    show("Possible contradictions", record_problems(records) + prose_conflicts(rows, records))
    texts = chapter_texts(rows)
    show("Overused phrases", prose_scan.overused(texts, limit=15))
    show("Habits by chapter", [f"{n}: {habit}" for n, text in texts.items() for habit in prose_scan.stock_habits(text)])


def name_words(text: str) -> set[str]:
    words = {word.lower() for word in re.findall(r"[^\W_][\w'’-]{2,}", text)}
    return {re.sub(r"['’]s$", "", word) for word in words} - {"the", "and", "year", "chapter"}


def capital_words(text: str) -> set[str]:
    return name_words(" ".join(re.findall(r"\b[^\W\d_a-z][\w'’-]{2,}", text)))


def is_mentioned(label: str, words: set[str]) -> bool:
    return bool((capital_words(label) or name_words(label)) & words)


def outline_lines(value, indent: str = "") -> list[str]:
    """Readable, compact lines for JSON data, leaving out empty values."""
    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            if item in ("", None) or item == [] or item == {}:
                continue
            if isinstance(item, (dict, list)):
                inner = outline_lines(item, indent + "  ")
                if inner:
                    lines += [f"{indent}{key}:"] + inner
            else:
                lines.append(f"{indent}{key}: {item}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                lines.append(f"{indent}- " + "; ".join(f"{k}: {v}" for k, v in item.items() if v))
            else:
                lines.append(f"{indent}- {item}")
    elif value:
        lines.append(f"{indent}{value}")
    return lines


def planned(data: dict, words: set[str], always: tuple[str, ...]) -> tuple[dict, list[str]]:
    """Entries of a planning file that this chapter mentions, and labels of the rest."""
    kept, skipped = {}, []
    for key, value in data.items():
        if not value or not outline_lines(value):
            continue
        if key in always:
            kept[key] = value
        elif isinstance(value, list):
            labels = [
                (item, str(item.get("name") or item) if isinstance(item, dict) else str(item))
                for item in value
            ]
            chosen = [item for item, label in labels if is_mentioned(label, words)]
            skipped += [label[:40] for _, label in labels if not is_mentioned(label, words)]
            if chosen:
                kept[key] = chosen
        elif is_mentioned(key.replace("_", " "), words):
            kept[key] = value
        else:
            skipped.append(key)
    return kept, skipped


def write_wrapped(path: Path, text: str) -> None:
    """Some file readers cut very long lines, so wrap those."""
    lines = []
    for line in text.splitlines():
        lines += textwrap.wrap(line, 1500, break_long_words=False) if len(line) > 1800 else [line]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_context(number: int, row: dict | None, rows: list[dict]) -> str:
    outline = load(PLANNING / "novel-outline.json")
    style = load(PLANNING / "style-guide.json")
    records = load_records()
    earlier = {n: r for n, r in records.items() if n < number}
    recent = list(earlier)[-RECENT:]

    def beat(n: int):
        chapters = outline.get("chapters")
        if isinstance(chapters, dict):
            return chapters.get(str(n)) or chapters.get(f"chapter_{n}")
        for item in chapters if isinstance(chapters, list) else []:
            if isinstance(item, dict) and positive_int(item.get("number")) == n:
                return item
        return None

    parts = [f"# Everything for chapter {number}"]

    def add(title: str, body) -> None:
        body = body if isinstance(body, str) else "\n".join(body)
        if body.strip():
            parts.append(f"## {title}\n{body.strip()}")

    for title, path in (
        ("How to write", ROOT / ".agents/roles/chapter-writer.md"),
        ("What to check afterwards", ROOT / ".agents/skills/humanize-chapter/quick-guide.md"),
        ("Record format", ROOT / "templates/chapter-notes.md"),
    ):
        if path.is_file():
            body = re.sub(r"^# .*\n", "", path.read_text(encoding="utf-8"))
            add(title, re.sub(r"^## ", "### ", body, flags=re.M))

    add("Style", outline_lines(style))
    sample = ROOT / str(style.get("voice_sample") or "")
    if sample.is_file():
        add("Voice sample", sample.read_text(encoding="utf-8", errors="replace"))
    this, after = beat(number), beat(number + 1)
    add("This chapter's outline", outline_lines(this) if this else "NO OUTLINE BEAT")
    if after:
        add("Next chapter's purpose", str(after.get("purpose") or after.get("title") or "") if isinstance(after, dict) else str(after))

    add("Story so far", [f"- {n}: {r.single.get('SUMMARY', '?')}" for n, r in earlier.items() if n not in recent])
    add("Recent chapters", "\n\n".join(f"### Chapter {n}\n{earlier[n].text}" for n in recent))
    add("Open threads", [thread_line(k, v) for k, v in threads(records, number).items() if not v["closed"]])

    subject = json.dumps(this or "", ensure_ascii=False)
    if recent:
        subject += earlier[recent[-1]].text
    words = name_words(subject)
    pov = str(style.get("pov_character") or "")
    left_out = []
    older = entities({n: r for n, r in earlier.items() if n not in recent})
    lines = []
    for name, facts in older.items():
        if not is_mentioned(name, words) and name != pov:
            left_out.append(name)
            continue
        states = [fact for fact in facts if fact[1] == "STATE"]
        hidden = states[:-STATE_SHOWN]
        lines.append(f"### {name}")
        lines += [f"- {n} {tag}: {body}" for n, tag, body in facts if (n, tag, body) not in hidden]
        if hidden:
            lines.append(f"- ({len(hidden)} older STATE lines in planning/continuity.md)")
    looks = details.describe(prose_details([r for r in rows if r["number"] < number], earlier)[0])
    add("Appearance and age so far (found by script, so check before relying on it)", [f"- {name}: {line}" for name, line in looks.items() if is_mentioned(name, words) or name == pov])
    add("Earlier facts about who and what is in this chapter", lines)

    people, skipped = planned(load(ROOT / "characters/character-knowledge.json"), words, ("protagonist", pov))
    world, skipped_world = planned(load(ROOT / "worldbuilding/world-state.json"), words, ("magic_rules",))
    add("Planned characters", outline_lines(people))
    add("Planned world", outline_lines(world))
    sheets = [
        path.relative_to(ROOT).as_posix()
        for folder in ("characters", "worldbuilding")
        for path in sorted((ROOT / folder).glob("*.md"))
        if name_words(re.sub(r"[-_]", " ", path.stem)) & words
    ]
    add("Also read", [f"- {name}" for name in sheets])
    left_out += skipped + skipped_world
    if left_out:
        add("Left out (search planning/continuity.md if one is needed)", ", ".join(dict.fromkeys(left_out)))
    add(
        "Later chapters already written (do not contradict)",
        [f"- {n}: {r.single.get('SUMMARY', '?')}" for n, r in records.items() if n > number],
    )

    for other in rows:
        if other["number"] == number - 1:
            add("Previous chapter, in full", other["path"].read_text(encoding="utf-8", errors="replace"))
    if row:
        add("Current text of this chapter", row["path"].read_text(encoding="utf-8", errors="replace"))
    return "\n\n".join(parts) + "\n"


def start(args: list[str]) -> None:
    revise = "--revise" in args
    given = [arg for arg in args if arg != "--revise"]
    number = positive_int(given[0]) if given else None
    if len(given) > 1 or (given and number is None):
        raise SystemExit(__doc__)
    sync(quiet=True)
    rows = scan()
    progress = load(PLANNING / "plot-progress.json")
    number = number or progress["current_chapter"]
    row = next((item for item in rows if item["number"] == number), None)
    if revise:
        snapshot(chapter_path(number))
        tracking = load_tracking()
        counts = tracking.setdefault("revisions", {})
        counts[str(number)] = counts.get(str(number), 0) + 1
        save(TRACKING, tracking)
    elif row and row["words"] >= SUBSTANTIAL:
        raise SystemExit(
            f"STOP: chapter {number} already has {row['words']:,} words. "
            f"To change it, use: start {number} --revise"
        )
    gaps = [n for n in progress["records_needed"] if n < number]
    if gaps:
        print("RECORDS NEEDED first for chapters: " + ", ".join(map(str, gaps)))
    text = build_context(number, row, rows)
    write_wrapped(CONTEXT, text)
    if "NO OUTLINE BEAT" in text:
        print(f"NO OUTLINE BEAT for chapter {number}.")
    print(f"Chapter {number}: read planning/chapter-context.md. It has everything, so open nothing else yet.")


def finish(number: int, mark: str | None) -> None:
    path = chapter_path(number)
    records = load_records()
    record = records.get(number)
    where = f"planning/chapter-notes/chapter-{number}.md"
    if record is None:
        raise SystemExit(f"ERROR: write {where} first (format: templates/chapter-notes.md).")
    if record.errors:
        raise SystemExit(f"ERROR in {where}:\n- " + "\n- ".join(record.errors))

    warnings = []
    known = threads(records, number)
    for tag, key, _ in record.facts:
        opened_here = any(t == "OPEN" and k == key for t, k, _ in record.facts)
        if tag == "CLOSE" and key not in known and not opened_here:
            warnings.append(f"CLOSE {key}: no earlier chapter opened that thread. Check the id.")
        if tag == "OPEN" and key in known:
            warnings.append(f"OPEN {key}: already opened in chapter {known[key]['opened']}.")
    names = set(entities({n: r for n, r in records.items() if n != number}))
    for name in entities({number: record}):
        if name in names:
            continue
        for other in sorted(names):
            a, b = name.lower(), other.lower()
            if a == b or set(a.split()) < set(b.split()) or set(b.split()) < set(a.split()) or difflib.SequenceMatcher(None, a, b).ratio() > 0.85:
                warnings.append(f"'{name}' looks like '{other}'. If they are the same, use one name.")
    if len(record.single["SUMMARY"].split()) > 60:
        warnings.append("SUMMARY is over 60 words; every later chapter reads it, so shorten it.")

    tracking = load_tracking()
    tracking.setdefault("noted", {})[str(number)] = digest(path)
    if mark:
        tracking.setdefault("marks", {})[str(number)] = mark
    save(TRACKING, tracking)
    subprocess.run(
        ["bash", str(ROOT / "automation/quality-check.sh"), path.relative_to(ROOT).as_posix()],
        cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
    )
    sync(quiet=True)

    status = load(PLANNING / "chapter-status.json")[f"chapter_{number}"]
    metrics = load(PLANNING / "quality-metrics.json").get("chapters", {}).get(f"chapter_{number}", {})
    rows = scan()
    texts = chapter_texts(rows)
    warnings += ["CONTRADICTION? " + item for item in prose_conflicts(rows, records, number)]
    warnings += prose_scan.stock_habits(texts[number])
    warnings += ["used a lot across the book: " + item for item in prose_scan.overused(texts, number)]
    print(f"Chapter {number}: {status['words']:,} of {status['target_words']:,} words, {status['status']}. Continuity file updated.")
    for item in warnings + metrics.get("warnings", []):
        print(f"- CHECK: {item}")
    for flag in FLAGS.values():
        if (PLANNING / flag).exists():
            print("- " + (PLANNING / flag).read_text(encoding="utf-8").strip())
    suggest(f"Chapter {number} is saved.", True, tracking.get("revisions", {}).get(str(number), 0))


def continuity(scope: str) -> None:
    match = re.fullmatch(r"(\d+)(?:-(\d+))?", scope)
    if not match:
        raise SystemExit(__doc__)
    first, last = int(match.group(1)), int(match.group(2) or match.group(1))
    sync(quiet=True)
    records = load_records()
    inside = {n: r for n, r in records.items() if first <= n <= last}
    if not inside:
        raise SystemExit(f"ERROR: no records for chapters {scope}.")
    blob = name_words(" ".join(r.text for r in inside.values()))
    subjects = {name for name in entities(records) if is_mentioned(name, blob)}
    text = f"# Continuity check: chapters {first}-{last}\n\n"
    gaps = [n for n in load(PLANNING / "plot-progress.json")["records_needed"] if n <= last]
    if gaps:
        text += "RECORDS NEEDED for chapters: " + ", ".join(map(str, gaps)) + "\n\n"
    problems = record_problems(records) + prose_conflicts(scan(), records)
    if problems:
        text += "## Found by script\n" + "\n".join(f"- {item}" for item in problems) + "\n\n"
    text += "## Chapters being checked\n" + "\n\n".join(f"### Chapter {n}\n{r.text}" for n, r in inside.items())
    text += "\n\n" + ledger(records, subjects)
    write_wrapped(CHECK, text)
    print("Read planning/continuity-check.md.")
    if gaps:
        print("RECORDS NEEDED for chapters: " + ", ".join(map(str, gaps)))


def update_flags(rows: list[dict], tracking: dict) -> None:
    done = [row["number"] for row in rows if row["status"] == "complete"]
    for kind, every in REVIEW_EVERY.items():
        last = tracking.get("reviewed", {}).get(kind, 0)
        waiting = [number for number in done if number > last]
        flag = PLANNING / FLAGS[kind]
        if len(waiting) >= every:
            flag.write_text(
                f"{kind.capitalize()} review due: chapters {waiting[0]}-{waiting[-1]}.\n",
                encoding="utf-8",
            )
        else:
            flag.unlink(missing_ok=True)


def sync(quiet: bool) -> None:
    CHAPTERS.mkdir(parents=True, exist_ok=True)
    PLANNING.mkdir(parents=True, exist_ok=True)
    rows = scan()
    tracking = load_tracking()
    done = [row["number"] for row in rows if row["status"] == "complete"]
    unfinished = [row for row in rows if row["status"] != "complete"]
    total = sum(row["words"] for row in rows)

    if unfinished:
        current, current_status = unfinished[0]["number"], unfinished[0]["status"]
    else:
        current, current_status = (rows[-1]["number"] + 1 if rows else 1), "not_started"

    save(
        PLANNING / "chapter-status.json",
        {
            f"chapter_{row['number']}": {
                "status": row["status"],
                "status_source": row["status_source"],
                "words": row["words"],
                "target_words": row["target"],
                "file_exists": True,
                "path": row["path"].relative_to(ROOT).as_posix(),
            }
            for row in rows
        },
    )

    outline = load(PLANNING / "novel-outline.json")
    progress = load(PLANNING / "plot-progress.json")
    records = load_records()
    stale = stale_records(rows, tracking, records)
    write_ledger(records, rows)
    progress.update(
        {
            # The outline is where these are edited, so it wins over the old copy.
            "novel_title": outline.get("title") or progress.get("novel_title") or "Untitled",
            "target_words": outline.get("target_word_count") or progress.get("target_words") or 90000,
            "current_chapter": current,
            "current_scene": 1,
            "total_words": total,
            "chapter_status": current_status,
            "chapters_completed": done,
            "records_needed": stale,
            "next_milestone": f"complete_chapter_{current}",
            "last_action": "state_synchronized",
            "last_sync_time": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
    )
    save(PLANNING / "plot-progress.json", progress)
    update_flags(rows, tracking)

    if not quiet:
        print("State synchronized from manuscript files.")
        print(f"Chapters found: {len(rows)}")
        print(f"Completed chapters: {len(done)}")
        print(f"Total words: {total}")
        print(f"Current chapter: {current}")
        if stale:
            print("Records missing or out of date: " + ", ".join(map(str, stale)))


def chapter_path(number: int) -> Path:
    for path in CHAPTERS.glob("chapter-*.md"):
        match = CHAPTER_RE.match(path.name)
        if match and int(match.group(1)) == number:
            return path
    raise SystemExit(f"ERROR: chapter {number} not found in manuscript/chapters/")


def snapshot(path: Path, min_gap: int = 0) -> Path | None:
    """Copy a chapter to backups/chapters/. Returns the new copy, or None if not needed."""
    folder = SNAPSHOTS / path.stem
    existing = sorted(folder.glob("*.md"))
    if existing:
        if digest(existing[-1]) == digest(path):
            return None
        if min_gap and time.time() - existing[-1].stat().st_mtime < min_gap:
            return None
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.md"
    shutil.copyfile(path, copy)
    return copy


def guard() -> None:
    """Save a copy before any chapter change; ask before a full overwrite."""
    try:
        event = json.load(sys.stdin)
        tool = event.get("tool_name", "")
        raw = event.get("tool_input", {}).get("file_path", "")
    except (ValueError, AttributeError):
        return
    if not raw:
        return
    path = Path(raw)
    if not path.is_absolute():
        path = Path(event.get("cwd") or ROOT) / path
    path = path.resolve()
    if path.parent != CHAPTERS.resolve() or not CHAPTER_RE.match(path.name) or not path.is_file():
        return

    problem = ""
    try:
        snapshot(path, 0 if tool == "Write" else EDIT_SNAPSHOT_GAP)
    except OSError as exc:
        problem = f" WARNING: no backup could be saved ({exc})."

    words = len(path.read_text(encoding="utf-8", errors="replace").split())
    if problem or (tool == "Write" and words >= SUBSTANTIAL):
        action = "replace all of" if tool == "Write" else "edit"
        saved = problem or f" The current version is saved in backups/chapters/{path.stem}/."
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "ask",
                        "permissionDecisionReason": f"This will {action} {path.name} ({words:,} words).{saved}",
                    }
                }
            )
        )


def main(argv: list[str]) -> None:
    command, args = (argv[0], argv[1:]) if argv else ("", [])

    if command == "sync" and args in ([], ["--quiet"]):
        sync(bool(args))
        return
    if command == "guard" and not args:
        guard()
        return
    if command == "start":
        start(args)
        return
    if command == "find":
        find(args)
        return
    if command == "report" and not args:
        report()
        return
    if command == "accept" and len(args) == 2:
        tracking = load_tracking()
        key = "|".join(args).lower()
        tracking["accepted"] = sorted({*tracking.get("accepted", []), key})
        save(TRACKING, tracking)
        print(f"Accepted: {args[0]}, {args[1]}.")
        return
    if command == "next" and not args:
        sync(quiet=True)
        suggest("This step is done.")
        return
    if command == "tips" and args in (["on"], ["off"]):
        save(TRACKING, {**load_tracking(), "tips": args == ["on"]})
        PENDING_TIP.unlink(missing_ok=True)
        print(f"Token tips are {args[0]}.")
        return
    if command == "tip-hook" and args in (["session"], ["stop"]):
        tip_hook(args[0])
        return
    if command == "continuity" and len(args) == 1:
        continuity(args[0])
        return

    number = positive_int(args[-1] if command == "reviewed" else args[0]) if args else None
    if number is None:
        raise SystemExit(__doc__)

    tracking = load_tracking()
    if command == "mark" and len(args) == 2 and args[1] in ("complete", "draft", "auto"):
        chapter_path(number)
        marks = tracking.setdefault("marks", {})
        if args[1] == "auto":
            marks.pop(str(number), None)
        else:
            marks[str(number)] = args[1]
        message = f"Chapter {number} marked {args[1]}."
    elif command == "reviewed" and len(args) == 2 and args[0] in REVIEW_EVERY:
        chapter_path(number)
        tracking.setdefault("reviewed", {})[args[0]] = number
        message = f"{args[0].capitalize()} review recorded through chapter {number}."
    elif command == "finish" and args[1:] in ([], ["complete"], ["draft"]):
        finish(number, args[1] if len(args) == 2 else None)
        return
    elif command == "snapshot" and len(args) == 1:
        copy = snapshot(chapter_path(number))
        print(f"Saved {copy.relative_to(ROOT)}" if copy else "Already saved; nothing changed since.")
        return
    else:
        raise SystemExit(__doc__)

    save(TRACKING, tracking)
    sync(quiet=True)
    print(message)
    if command == "reviewed":
        suggest("That review is recorded.")


if __name__ == "__main__":
    main(sys.argv[1:])
