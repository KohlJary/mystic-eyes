---
name: sitrep
description: Overall assessment of mystic-eyes - where the project stands, what's solid, what the recent bets showed, and the next moves in order with a recommendation. Use when Kohl types /sitrep or asks "where are we at" / "what's next" for this project.
---

# /sitrep: where mystic-eyes stands and what's next

Gather the evidence first, then write the assessment. Count in sessions and milestones, never calendar time.

## Gather (read, don't guess; work from ~/src/mystic-eyes, the mirror under ~/house/repos can lag)
1. `git -C ~/src/mystic-eyes log --oneline -40` - what shipped recently.
2. `docs/status.md`, `PLAN.md`, `docs/scanner.md` - the narrative, the plan, the scanner checklist.
3. `daedalus gameplan show` if it works here - the active phase and pending tasks.
4. The ledger: the mystic-eyes bets in `~/robokohl/ledger/predictions.jsonl` (filter on "mystic-eyes" in the
   prediction text), newest first: which are open, which settled and how (hit yes/no/partial, the outcome line).
5. Receipts: `ls -t ~/house/repos/receipts/mystic-eyes | head -15` and the READMEs of the newest few.
6. Anything still running that you started (background tasks), and anything waiting on Kohl (approvals, outreach,
   the public page, Fightcade staff).

## Write (in this order, short)
- **The win first** ("holy shit first"): the most impressive thing that's true and measured, in a few lines.
- **What's solid**: the parts that are built and measured, each with its number.
- **What the recent bets showed**: misses get one straight line each, with the root cause if known. Group misses
  that share a cause. Don't soften, don't pad.
- **Next moves, in order**: a numbered list, each one line on what and why it's in that place. End with a
  one-line recommendation of what to do next and why.
- If `docs/status.md` is behind what you found, say so and offer to update it.

## Rules
- Every number comes from a log, a receipt or the ledger; if you can't find it, say it's unmeasured.
- Kohl's impressions are one person's impression; label them that way.
- Don't start any work from the sitrep itself: it ends with the recommendation, and Kohl picks.
