# Status (2026-12-25)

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

**Since Christmas morning:** Kohl's first live session (Kohl 81 hits, bot 33: it only blocked what it saw start);
pressure guarding; a within-match read and habit dummies. Bet #249 hit: read on 58% vs off 28.5% of rounds pooled
over three scripted dummies, held-out turtle 63% vs 24% (receipts 2026-12-25-*). The writeup Kohl shared publicly
is the artifact "Mystic Eyes: first contact". docs/adapter-spec.md drafts the drop-in contract; PLAN.md has the north
star (one rival carried from game to game, "MIDI for fight mans AI"). Roster lab done: all 19 characters (normals, reach, generic special inputs) in knowledge/sfiii3/, and a sparring
profile per character (knowledge/sfiii3/profiles.lua, MYSTIC_SPAR_P2=<chara> to spar as them). Bet #250 hit, unevenly:
profiles took Alex from 24% to 47% of rounds, Hugo flat (15% to 17%). tools/audit_delay.lua proves on Kohl's session
that the brain's outputs never depend on the last 15 frames (and catches simulated cheats); receipt 2026-12-25-delay-audit.
The public page has the roster, the audit and the comparison section (sourced).

**Later Christmas:** the overlay (what the bot is picking, and its read on you) is live in `3s-spar`. Every decision
is logged with its reason, odds and the read; `tools/playbyplay.py` writes a session as a play-by-play (full, or
`--summary`) with a log-line link on every claim (receipt 2026-12-25-playbyplay-demo). Bet #251 (the switcher dummy,
which changes habits when punished) was falsified on coverage: the read follows a switch in a median 6 exchanges, but
only 64% of switches-to-mash flipped before the dummy switched again (needed 75%); read on still won 17/32 vs 12/32.
Sizzle-reel pipeline: `scripts/record-take.sh` records offscreen on its own Xvfb; `tools/reel.py` cuts a narrated reel
(Piper voice in ~/.cache/mystic-eyes/tts) from the log, frame-synced. First cut sent to Kohl; it stays out of the repo
(game footage). Outreach to Woolie / Boon is Kohl's to send.

**Open:**
- Read-driven Dragon Punches: 4 of 5 got hit in one real-time take, but over a longer turbo run they score about
  even (19 won, 22 lost, 27 washes against the masher). Small sample first time; not a timing bug as far as we know.
- An Xvfb on :78 (pid 448774) predates my work and isn't mine; my recorder now picks a free display.
- Next: corner/midscreen in the read's situation key (sensei's first drill; PLAN.md "Sensei's grade is the rival's read").
- Hugo needs more than a profile; Remy's charge fireball and Chun-Li's half-circle weren't caught by the generic inputs.
- The read's after-block situation still files blockstun pushback as "backed off". The read hasn't met a person yet.
- Block advantage reads +2 vs the wiki on most moves (hit advantage exact; f.MK matches). Two lab tests agree with
  each other. A third source (fbneo-training-mode's frame-advantage display) would settle it.
- Specials measured but ungraded: needs the wiki's specials section pasted (the site blocks automated fetches).
- `3s-drill` and online `3s-watch` are still untested in the emulator; the habit report's block counts need a
  labeled session.
- CLAUDE.md's "Where things are" still describes the MBAACC setup.
- Reminders: the CPU governor is still `performance` (`sudo cpupower frequency-set -g powersave` to revert);
  i3 config line 96 passes picom a flag current picom rejects; the old Fightcade install's fcade.sh was edited
  (original saved as fcade.sh.orig).
