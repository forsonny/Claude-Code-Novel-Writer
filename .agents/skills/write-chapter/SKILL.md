---
name: write-chapter
description: Draft the next chapter or a specified chapter from the accepted outline while preserving manuscript continuity, character knowledge, and established voice.
---

# Write Chapter

Use any chapter number or constraints supplied with the invocation. Run commands from the repository root.

1. **Start.** Run `python3 automation/chapter_state.py start N` (leave out N for the next chapter), then read `planning/chapter-context.md`. It contains the writing guidance, style, outline, continuity facts, and previous chapter. Do not open other files unless something specific is missing; then search for that passage only.
   - `STOP`: the chapter already has prose. Use the `revise-chapter` skill, or ask the user.
   - `RECORDS NEEDED`: write those records first (see `AGENTS.md`), then run `start` again.
   - `NO OUTLINE BEAT`: propose one and get the user's agreement. If the user is not available, choose one, add it to `planning/novel-outline.json` as provisional, and say so.
2. **Draft.** Write the complete chapter to `manuscript/chapters/chapter-N.md`. Prose only, with no notes or word counts.
3. **Check once.** Review the draft as an editor, from the conversation, without opening the file again. Look for the habits listed in the context file, missing or summarized beats, characters knowing what they have not learned, scenes that change nothing, and drift in voice. Fix the most important problems with targeted edits, sent together.
4. **Record.** Write `planning/chapter-notes/chapter-N.md` in the record format from the context file. This is the only place to write down facts; scripts file them everywhere else.
5. **Finish.** Run `python3 automation/chapter_state.py finish N`. Add `complete` if the chapter is finished but below its word target, or `draft` if it is long enough but unfinished. Correct any error or `CHECK` line that is a real problem. If a `CONTRADICTION?` is intended, such as dyed hair, run `python3 automation/chapter_state.py accept NAME DETAIL`.
6. **Report** in a few lines: word count, departures from the outline, downstream concerns. Do not repeat the prose or the record. If a script printed `TELL THE USER`, pass that on; otherwise the user sees their reminders without your help.

Work in this session. Delegate to a `chapter-writer` specialist only when the user asks for several chapters in one session: run `start N` yourself, have it do steps 2 to 4 from `planning/chapter-context.md`, then run `finish N`.
