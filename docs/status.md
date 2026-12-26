# Status (2026-12-26)

Main game: Third Strike (sfiii3nr1) in Fightcade's Flatpak FBNeo. Start it with `scripts/mystic` (the pad launcher:
Play, Player, Settings, Last set, Buttons, Your data) or `3s-spar`. The day-by-day notes for Dec 24-25 are in git
history and in receipts/mystic-eyes/2026-12-2[45]-*.

## What happened today
- **Stall fixed.** Parallel runs stalled on a shared wineserver: each headless run now gets its own wine prefix
  (`MYSTIC_WINE_SLOT`, copied once from Fightcade's) with the joystick drivers off. That was also the cause of Kohl's
  stick dropping during my runs. Four to five runs in parallel now finish clean, and none of them touch Kohl's game.
- **Launcher.** Pad and stick navigation (one confirm button, every other button is back; a Buttons screen), the
  player persists, settings and data at the root menu, the game floats in i3, the launcher returns after the game
  closes and shows the set report (tools/setreport.py: games, habits, what the bot did, your habits in its stack,
  across your sets).
- **Eyes.** Moves are named from animation ids (bet #261 missed on coverage: 71% named, 100% of the named right). The
  kit lab then measured command normals, jump normals and throws for all 19 characters: the table went from 325 to
  502 moves. Throws are their own answer in the read. The jump count was fixed (clean liftoffs only).
- **Replays.** A savestate per round plus both players' logged inputs replay exactly (tools/replay.py; tamper caught).
- **Reasoner** (tools/reasoner.py, a local model through Ollama beside the game; never in the hot loop). v0 rewrote
  global weights at round breaks: bet #262 missed (plan arm 48% vs adaptive 67%); #244 partial. v1 nudges per
  situation mid-round, multiple choice, self-graded: #263 missed closer (-5.1 points). v1.1 vetoes losers and holds
  nudges until they lose. v2 reasons from the measured counter table: bet #271 running.
- **Measure both** (Kohl): tools/readscore.py scores every exchange (did the read guess right, did the answer beat
  what they did), not only rounds. The read guesses right ~60%. The finding of the day: **the typed counter table is
  wrong in these hands** (bait_dp is the worst answer to a wakeup mash; fast lows beat shoryu vs a post-block mash),
  which is why #262-#264 missed.
- **Corners** (Kohl): the read and learning split by corner state; a `cornered` dummy. Bet #264 missed: the split read
  the corner correctly and fed it to the wrong counters.
- **Measured counters:** the counter table now learns itself per situation x their answer x option; the typed one is
  only a prior. Bet #266: +1.9 points on rounds (needed 5), higher exchange score, big win vs the wakeup dummy. It's
  the default now and saved in player profiles between sets.
- `/sitrep` is a project skill for the overall assessment; docs/scanner.md is the game scanner's checklist.
- Kohl, after a set: "definitely promising so far, felt better than any stock ai" (one person's impression).

## Waiting on Kohl
- A set with the new table and reasoner: it settles bet #270 (move coverage) and is the first person-scale test of the
  measured counters carried in a profile.
- The public page update (perception wording: "sees *you* 15 frames late"); outreach; Fightcade staff before any online
  sets; the Windows zip launch test before volunteers get it.

## Open
- The reasoner hasn't shown it adds anything over the arithmetic yet (#271 decides whether it stays on the path).
- bait_dp is broken in the hands (measured: worst wakeup answer); the measured table avoids it, but it needs a fix.
- Spacing: the bot's range bands scale with its reach, but it doesn't use the opponent's reach (the lab has it) and
  neutral exchanges aren't scored. Next after the reasoner bet.
- Commit bede079's message says bet #267; the bet is #270.
- headless.sh waits out its full time cap even when the job is done (lab batches take ~40% longer than they need).
- Block advantage reads +2 vs the wiki on most moves; charge moves (Chun-Li, Urien, Remy) not found by generic inputs.
- CLAUDE.md's "Where things are" still describes the MBAACC setup. Reminders: CPU governor still `performance`; i3
  line 96 passes picom a flag it rejects; the old Fightcade install's fcade.sh is edited (fcade.sh.orig saved).
- The Xvfb on :78 (pid 448774) isn't mine.

## Ready to show Fightcade (Kohl, Dec 26)
Message a mod only once these hold:
1. **Ironclad.** Fresh zip on clean Windows, playing in under 2 minutes unaided; an hour of sparring with no crash or
   stall; profiles save and reload; the delay audit passes on every human log.
2. **Tight wrapper.** Every setting in the launcher, plain-language errors, a readable overlay, a first-run card.
3. **3S mapped thoroughly.** All 19: normals, specials (charge moves missing), command and jump normals and throws
   (done today), combos per character, backdash, meter and supers.
4. **Scanning end to end.** Cold boot to a live round with no 3S-specific code (docs/scanner.md).
5. **Showcase what's built.** The profile filling in and the rival adapting across sets; sensei v0 in front of people.

## Later on Dec 26
- Shipped: the in-launcher guide and home manifesto; "Watch a round" (exact replays of your last set's rounds,
  in the game window); a plain-English "What happened" at the top of the set report; tools/story.py (what the
  reasoner thought of you, set by set, from its notebook history); licences (code MIT; spec, adapter contract
  and knowledge/ CC0); Alex's command grabs (lab finds half-circle and 360 specials; Power Bomb became his best
  wakeup option on its own).
- Fixed from Kohl's sets: the overlay's "plan: none" (qwen3 wrote "none" as its line; now said from its picks);
  Ibuki's hopping f.MK and f.HK counted as jumps (Kohl's jump counter reset, backup in local/players).
- Bet #272 (reasoner with memory develops faster): no. +5.1 in sets 5-8 but short of the round floor, and the same
  edge in sets 1-4: a level, not a curve. Stale X locks had starved the cornered dummy of displays; fixed.
- Waiting on Kohl: OpenGameArt licence check and a Puffolotti zip (automated reads refused); /add-dir for
  local/pages so the calling card can be published as a private page; outreach (IKEMEN Discord, MFFA, Puffolotti).
- Open: in the Alex-vs-turtle self-test, round 1 ran 238k frames before ending (timer?); look before trusting
  long self-tests with Alex. spar.lua's own jump_landed events still count hops (the brain and report don't).
