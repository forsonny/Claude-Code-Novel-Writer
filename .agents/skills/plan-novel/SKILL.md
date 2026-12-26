---
name: plan-novel
description: Create or substantially revise a novel premise, structure, chapter plan, character arcs, and required world foundations. Use for a new novel or major structural replan.
---

# Plan Novel

Use any premise, constraints, or priorities supplied with the invocation.

1. Resolve the repository root and inspect `planning/`, `characters/`, `worldbuilding/`, and `manuscript/chapters/`.
2. Treat substantial manuscript prose as canon unless the user explicitly requests a retcon.
3. For a new novel, check that you know the premise, genre and audience, point of view and tense, tone, approximate length, and any ending or content the user wants or rules out. Ask about the missing ones that would change the plan, in one short message. If the user wants you to choose, choose and record it as provisional.
4. Read `.agents/roles/plot-architect.md`.
5. If the harness exposes a named `plot-architect` specialist, delegate a bounded planning task to it. Otherwise perform that role directly.
6. Put character and world foundations in `characters/` and `worldbuilding/`. Facts established by drafted chapters belong in chapter records instead. Use `character-developer` and `worldbuilder` only for foundations that materially affect the plan.
7. Create causally connected chapter purposes, turning points, setups, payoffs, and character decisions.
8. Write or update `planning/novel-outline.json`. The shipped genre, length, and three-act split are placeholders, so replace them. Key `chapters` by number, and give each chapter:

   ```json
   "7": {
     "title": "",
     "pov": "",
     "purpose": "what is different by the end",
     "beats": ["what happens, and because of what"],
     "setups": [],
     "payoffs": [],
     "target_words": 3000
   }
   ```

9. Write or update `planning/style-guide.json` to match the user's choices; its shipped values are placeholders too. If the user has sample prose in the voice they want, save it as `planning/voice-sample.md` and set `"voice_sample": "planning/voice-sample.md"`.
10. Record unresolved creative choices as explicit questions or provisional decisions, not hidden assumptions.
11. Run `./sync-state.sh` when tracking needs initialization or reconciliation.
12. After a pacing review or replan, run `python3 automation/chapter_state.py reviewed pacing N`, where N is the last drafted chapter considered. Skip this when nothing is drafted.
13. Summarize the premise, structural shape, major arcs, chapter count, open decisions, and next recommended drafting action.
14. Run `python3 automation/chapter_state.py next`.
