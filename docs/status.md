# Status (2026-12-24, night)

**Main game is now Third Strike** (sfiii3nr1) in Fightcade's Flathub build (com.fightcade.Fightcade; the old
tarball install stutters under system Wine). MBAACC/CCCaster work is parked (fork branch `mystic-3.1`).

**For Kohl, Christmas morning:** `3s-spar` starts 3S offline with a Ken sparring partner on P2. Coin/start as P1
and pick your character; the partner joins as Ken on its own. Endless round: timer held, life refilled after each
exchange. Your play is logged by the watcher. Knobs: `MYSTIC_LEVEL=0.3 3s-spar` (easier) up to 1.0,
`MYSTIC_REACTION=20` (slower eyes), `MYSTIC_SPAR_ROUNDS=1` (real rounds). Tested only against a scripted P1 so far:
first contact with a human is the real test, so tell Daedalus what it does badly.

**Done today:** watcher, habit report and anti-air drill for 3S; the frame-data lab. Bet #246 hit: Ken's 12 normals
exact vs the Super Combo Wiki (plus 3/3 command normals). Game knowledge lives in `knowledge/sfiii3/`.
Receipts: receipts/mystic-eyes/2026-12-24-*.

**Open:**
- Block advantage reads +2 vs the wiki on most moves (hit advantage exact; f.MK matches). Two lab tests agree with
  each other. A third source (fbneo-training-mode's frame-advantage display) would settle it.
- Specials measured but ungraded: needs the wiki's specials section pasted (the site blocks automated fetches).
- `3s-drill` and online `3s-watch` are still untested in the emulator; the habit report's block counts need a
  labeled session.
- CLAUDE.md's "Where things are" still describes the MBAACC setup.
- Reminders: the CPU governor is still `performance` (`sudo cpupower frequency-set -g powersave` to revert);
  i3 config line 96 passes picom a flag current picom rejects; the old Fightcade install's fcade.sh was edited
  (original saved as fcade.sh.orig).
