---
name: finalize-manuscript
description: Review a substantially complete manuscript for structural gaps, continuity problems, unresolved promises, chapter order, and revision priorities before final polish.
---

# Finalize Manuscript

Use any priorities supplied with the invocation.

1. Run `python3 automation/chapter_state.py report`. It lists missing, duplicate, and unfinished chapters, open threads, missing records, and overused phrases.
2. Write any missing records first (see `AGENTS.md`).
3. Read `.agents/roles/continuity-editor.md` and `.agents/roles/smart-planner.md`. Review continuity, structure, and pacing together, so the manuscript is read once. Read `planning/continuity.md` first, then the chapters.
4. Work in batches of about five chapters. After each batch, save findings and the last chapter covered to `planning/final-review.md`. If that file already covers part of the current manuscript, continue from there.
5. Use the `character-developer` role when arc resolution or knowledge state is uncertain.
6. Check that every open thread in the report is resolved or deliberately left open.
7. Produce a prioritized revision plan before making broad edits.
8. If the user requested edits, apply them in bounded passes and recheck affected continuity.
9. Separate blocking issues, important revisions, optional polish, and material that appears complete.
10. When both reviews are finished, record them with `python3 automation/chapter_state.py reviewed continuity N` and `reviewed pacing N`, where N is the last chapter.
11. Do not declare the manuscript publication-ready solely because automated checks pass.
