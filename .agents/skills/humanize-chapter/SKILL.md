---
name: humanize-chapter
description: Edit a drafted chapter to remove AI-sounding habits such as staged closers, forced triads, stock words, and mechanical rhythm, without changing story, canon, or the novel's voice.
---

# Humanize Chapter

This is the thorough pass. `write-chapter` and `revise-chapter` use only `quick-guide.md`, to save tokens.

Use the chapter number supplied with the invocation, or the most recently drafted chapter. If the user asks for a review only, report passages and leave files untouched.

1. Read `.agents/vendor/humanizer/SKILL.md`, `quick-guide.md` in this folder, and the fiction rules below. Where they differ, the fiction rules win.
2. Read `planning/style-guide.json`, the voice sample it names if any, and the whole chapter. The voice sample, or else chapters the user wrote or approved, is the "writer's sample" that Humanizer refers to.
3. Run `python3 automation/chapter_state.py snapshot N`.
4. Make targeted edits to the affected passages. Do not rewrite the file, and leave passages that work alone.
5. Reread the result once. Restore anything that lost voice, tension, or meaning, and check that no edit introduced a new pattern.
6. Compare with the snapshot: events, clues, facts, names, and who knows what must be unchanged.
7. Run `python3 automation/chapter_state.py finish N`. If the chapter's record was already missing or out of date, bring it up to date first.
8. Report the main habits found and changed. Do not claim the text will pass an AI detector.

## Fiction rules

- **Dialogue is editable.** Humanizer protects direct quotations because they are someone's real words. Lines spoken by characters are not. Fix lines that sound like a chatbot, state feelings outright, or make everyone talk alike. Keep each character's dialect, slang, evasions, and verbal habits. Do leave letters, songs, prophecies, or documents that are quoted in more than one place.
- **Add no facts.** Ignore the permission to add a known detail. New detail must be small, sensory, and consistent with canon. Anything larger is a revision, so raise it instead.
- **Deliberate style stays.** Fragments, repetition, passive voice, dashes, and withheld information are normal tools in fiction. Change them when they are a reflex, not because they appear.
- **Ambiguity stays.** Do not clarify a clue, an unreliable narrator, or a mystery.
- **Clean does not mean flat.** Do not strip imagery, humor, or odd detail for the sake of plainness.
