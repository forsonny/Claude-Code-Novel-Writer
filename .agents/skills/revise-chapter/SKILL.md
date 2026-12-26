---
name: revise-chapter
description: Substantively revise a specified chapter for structure, prose, character, pacing, or continuity while preserving its intended story function and established voice.
---

# Revise Chapter

Use the chapter number and revision goal supplied with the invocation.

1. Run `python3 automation/chapter_state.py start N --revise`, then read `planning/chapter-context.md`. It includes the current text, and a copy of the chapter is saved in `backups/chapters/`. If it says `RECORDS NEEDED`, write those first (see `AGENTS.md`).
2. Identify whether the change is structural, prose-level, character-level, continuity-related, or a combination. Read the following chapter only if the change could affect it.
3. Make targeted edits. Preserve good existing material, and do not rewrite the whole chapter merely to normalize style.
4. Update `planning/chapter-notes/chapter-N.md` wherever facts changed.
5. Run `python3 automation/chapter_state.py finish N`.
6. If facts changed and later chapters exist, search `planning/continuity.md` for the names involved and report which chapters are affected.
7. Report briefly: what changed, its story effects, and where the previous version is saved.
