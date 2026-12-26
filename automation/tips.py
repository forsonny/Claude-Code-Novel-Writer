"""Token-saving reminders for the user, worked out by script.

In Claude Code a hook shows them directly, so the agent never has to write them.
Elsewhere, finish prints one line for the agent to pass on.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

FIRST_SIZE_TIP = 80_000  # tokens in the conversation
NEXT_SIZE_TIP = 50_000  # remind again after this much more growth
SAVE_FIRST = "First ask to save anything you decided only in chat."


def next_step(progress: dict, tracking: dict, outline: dict, flags: dict[str, str]) -> str:
    """The single most useful next action."""
    gaps = progress.get("records_needed") or []
    if gaps:
        listed = ", ".join(map(str, gaps[:8])) + (" and more" if len(gaps) > 8 else "")
        return f'ask to "write the missing continuity records" (chapter{'s' if len(gaps) > 1 else ''} {listed}). Continuity checks can then skip rereading the book.'
    if flags.get("continuity"):
        span = re.search(r"\d+-\d+", flags["continuity"])
        return f"run /continuity-pass {span.group() if span else ''}".rstrip() + ". It reads short records, and early mistakes are cheaper to fix."
    if flags.get("pacing"):
        return "ask for a pacing review before writing on. Changing the outline costs far less than rewriting chapters."
    chapters = outline.get("chapters") or {}
    if not chapters:
        return "run /plan-novel. A clear plan avoids rewrites, which are the biggest waste of tokens."
    current = progress.get("current_chapter", 1)
    if progress.get("chapter_status") == "not_started" and current > len(chapters):
        return "run /finalize-manuscript. All planned chapters are written."
    if progress.get("chapter_status") != "not_started":
        return f"finish chapter {current} with /revise-chapter {current}, or say that it is complete as it is."
    return f"run /write-chapter {current}. Add any special wishes to that message, to avoid a rewrite."


def after_work(done: str, step: str, chapter: bool, revisions: int = 0) -> str:
    fresh = "run /clear" if in_claude_code() else "start a fresh session"
    fresh = f"ask to save anything decided only in chat, {fresh}"
    text = done
    if chapter:
        text += " Want changes? List them all in one message now, while the chapter is still loaded."
        if revisions >= 3:
            text += f" (It has had {revisions} rounds of revision so far.)"
        text += f" If not, {fresh}, then {step}"
    else:
        text += f" Now {fresh}, then {step}"
    return text


def in_claude_code() -> bool:
    return os.environ.get("CLAUDECODE") == "1"


def deliver(text: str, pending: Path) -> None:
    """Leave the tip for the Claude Code hook, or hand it to the agent."""
    if in_claude_code():
        pending.write_text(text + "\n", encoding="utf-8")
    else:
        print(f"TELL THE USER: {text}")


def conversation_size(transcript: Path) -> int:
    """Tokens sent with the latest step, from the end of the transcript. 0 if unknown."""
    try:
        with transcript.open("rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - 400_000))
            lines = handle.read().decode("utf-8", errors="ignore").splitlines()
    except OSError:
        return 0
    for line in reversed(lines):
        try:
            entry = json.loads(line)
            if entry.get("isSidechain"):
                continue
            usage = entry["message"]["usage"]
            return sum(
                int(usage.get(key) or 0)
                for key in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return 0


def size_tip(event: dict) -> str:
    size = conversation_size(Path(str(event.get("transcript_path") or "")))
    session = re.sub(r"[^\w-]", "", str(event.get("session_id") or "unknown"))
    memo = Path(tempfile.gettempdir()) / f"novel-writer-{session}-size-tip"
    try:
        last = int(memo.read_text())
    except (OSError, ValueError):
        last = 0
    if last and size < last:  # the conversation was compacted
        memo.unlink(missing_ok=True)
        last = 0
    if size < (last + NEXT_SIZE_TIP if last else FIRST_SIZE_TIP):
        return ""
    memo.write_text(str(size))
    return (
        f"This conversation is now about {round(size, -3):,} tokens, and it is sent again at every step. "
        f"{SAVE_FIRST} Then run /clear if you are between tasks, or /compact in the middle of one."
    )


def show(text: str) -> None:
    if text:
        print(json.dumps({"systemMessage": "Token tip: " + text.strip()}, ensure_ascii=False))
