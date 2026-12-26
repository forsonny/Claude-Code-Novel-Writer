# Multi-Agent Novel Writer v4.1

A long-form fiction workspace for Claude Code, OpenAI Codex, and Pi. Preserve the user's creative intent, established voice, and story continuity.

## Which source wins

1. The user's explicit instructions
2. Prose in `manuscript/chapters/`
3. The accepted outline and planning files
4. Continuity records, character files, and world files
5. Tracking, metrics, and other script output

## Rules

- Inspect existing work before replacing it. Treat drafted prose as canon unless the user authorizes a change.
- Make the smallest change that works. Leave intentional ambiguity and the user's stylistic choices alone.
- Do not invent completion, validation, or test results. Word counts and automated checks do not prove quality.
- Use normal permissions and project trust.

## Skills

Follow the matching file in `.agents/skills/<name>/SKILL.md`: `plan-novel`, `write-chapter`, `revise-chapter`, `humanize-chapter`, `continuity-pass`, `finalize-manuscript`. Invoke with `/name` in Claude Code and Pi, or `$name` in Codex.

## Continuity records

Each chapter has one short record of facts in `planning/chapter-notes/chapter-N.md` (format: `templates/chapter-notes.md`). Scripts build `planning/continuity.md` from them. Never edit that file or `planning/tracking.json` by hand.

Whoever writes a chapter also writes its record, because they already have it in mind. When `RECORDS NEEDED` appears for chapters not written in this session, give them to the `continuity-recorder` specialist, up to about five at a time, or do that role directly. Then run `python3 automation/chapter_state.py finish N` for each, in order.

## Saving tokens

- Start with `chapter_state.py start N` or `continuity A-B`, instead of opening planning files one by one.
- Use the scripts for anything mechanical: `find "brass key" 4-9` shows short passages instead of whole chapters, and `report` checks the whole book for gaps, open threads, and repeated phrases. Do not count, search, or compare by reading.
- Do not reopen a file already in the conversation.
- Edit passages instead of rewriting files. Do not paste prose back into the chat.
- Scripts work out reminders for the user. Pass on a `TELL THE USER` line once, and do not write such reminders yourself.
- Combine independent tool calls. Delegate only large work, because a specialist reads its material again.

## Specialists

Roles are defined in `.agents/roles/`: `plot-architect`, `chapter-writer`, `character-developer`, `worldbuilder`, `continuity-editor`, `continuity-recorder`, `smart-planner`, `error-recovery`. If the harness has no specialist by that name, read the role and do it directly. Give a specialist a bounded task and exact file scope.

## Maintaining this repository

Put technically correct edits ahead of fiction. Keep JSON valid, and run `./verify-system.sh` before finishing. All commands: `python3 automation/chapter_state.py`.
