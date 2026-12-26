---
name: continuity-pass
description: Audit a chapter range or current manuscript for contradictions, timeline errors, knowledge leaks, rule violations, and unresolved continuity risks.
---

# Continuity Pass

Use any chapter range or priorities supplied with the invocation. If none is supplied, use the range named in the session reminder, or else the three most recent chapters.

1. Run `python3 automation/chapter_state.py continuity A-B`. If it says `RECORDS NEEDED`, write those first (see `AGENTS.md`) and run it again.
2. Read `.agents/roles/continuity-editor.md` and `planning/continuity-check.md`. Do not read whole chapters.
3. Judge each line under "Found by script", if any; run `accept NAME DETAIL` for intended changes. Then compare the facts: elapsed time and travel, who knows what and when, injuries and belongings, names, rules, and threads.
4. For each suspected problem, run `python3 automation/chapter_state.py find WORDS A-B` and read only what it shows, or the few lines around it. Confirm the problem in the prose before reporting it, because a record can be wrong. If the record is wrong, correct the record and run `finish N`.
5. Report confirmed findings with exact file references, grouped as critical contradiction, likely inconsistency, possible concern, and intentional or ambiguous. Say that the check used records plus a script that scans all prose for eyes, hair, age, injured side, handedness, and misspelled names. Other details nobody recorded were not checked.
6. Do not edit prose unless the user requested fixes. If they did, make the smallest changes, update the affected records, and run `finish N` for each.
7. If every chapter since the last recorded review was covered, run `python3 automation/chapter_state.py reviewed continuity N`, where N is the last chapter checked.

If the user asks for a **full** check, also read the chapters in range in full, and add any missing facts to their records.
