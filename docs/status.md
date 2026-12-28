# Status (2026-12-28, morning)

Main game: Third Strike (sfiii3nr1) in Fightcade's Flatpak FBNeo. Start it with `scripts/mystic` (the pad launcher)
or `3s-spar`. Earlier days are in git history and receipts/mystic-eyes/.

## Morning: the whole kit (Kohl: "of course ken is gonna underperform if he can only access half his kit")
- **The kit map** (tools/fastlab/kit.py, knowledge/sfiii3/kit.lua): every move a character has, found by trying
  every input and measured: startup, total, advantage, guard level (blocked standing and crouching), reach vs
  standing and crouching, damage, hits, meter. 579 moves over 18 characters, 2-3 minutes each. Unchecked: guard
  levels (Hugo's standing normals read as overheads); GameFAQs and SuperCombo block automated reads, so RoboKohl
  is emailing SuperCombo for access (Kohl's ask, Kohl cc'd). Remy, SA2/SA3 supers, Alex/Hugo super motions open.
- **#302 (attacks from the whole kit, static weights): no**, -4.2 vs the CPU. **#305, #309 (neutral learning):
  no**, -4.5 then -11.4 (z -2.72). Both are off by default; the learning needs a better design, not tuning.
- **#308 (Kohl: "our combo detection *might* be high"): 293 of 688 lab combos are true** (42.6%; I predicted
  60-75%). The test let the dummy try to jump, and 1-3 frame gaps got through. Fixed in both labs (fast lab
  404f42a, lab.lua 86f80ca); combos.lua filtered. combos-ext.json (3-hit chains) and the combo videos/book
  built from the old pairs are unaudited.

## Night: the stock CPU (Kohl: "what's the win rate against stock cpu now?")
- **Kohl's sets:** the bot took a set off Kohl for the first time. Kohl: "feels a *lot* better now, it's
  anti-airing, playing ranges better."
- **#294: hit.** Anti-airs from the fast lab (tools/fastlab/antiair.py: which anti-air catches this jump from
  here, and when), with the ground shoryu held to its measured reach. Hits taken during shoryu+crhp -56%, overall
  -7.6%, wins +1.2 against the regulars.
- **#293, #295: no.** Against the stock CPU the gains didn't carry over: 33.6%, then 31.4%. Separate runs meet
  different CPU characters, so CPU checks are now on/off by round inside the same fights.
- **The CPU audit:** every hit taken now logs the move that landed it (taken_by_). The CPU jumps ~16 times a
  round (the regulars ~6) and landed 3.4 jump-ins per round on a down-back guard, which air attacks hit.
- **#298: hit. Against the CPU: 39.3% vs 30.7% of rounds (+8.6, z 2.09)**, standing to block a jump it isn't
  anti-airing. Jump-ins landing -41%. v1 (#297) missed because it rarely fired. #299 (regulars): wins +0.5, jump-ins landing -45%, no cost.
- **#296 (crouch tech): no.** The throw tech window is frames 4-8 (fast lab). tech_guard works when it's picked,
  but throws are only ~0.7 of 13 hits per round from the CPU. Left on.
- **Tables for the cast:** jump-ins for 19 characters (presses after landing don't count; Makoto uses j.MK) and
  Ken's anti-air windows against each character's own jump (antiair.lua vs, factor aavs, not yet A/B'd).
- **Recovery lengths:** Ken's routines already match the lab's totals within a frame. The profiles use the
  totals for poke, sweep and anti-air.
- **Game-neutral:** reach, jumps and antiair run on any game (reference character and throw input per game).
  Vampire Savior has a reach table. The hands are still 3rd Strike only.

## Afternoon: where the hits come from (Kohl: "where else might we be missing something?")
- **#290 (bands from both kits, hits taken -5%): no**, -0.1%. The bands are now built per matchup from measured reach.
  For Ken vs Ken they land at 107/157/232, next to the old 105/165/230. Left on: same result, from data (3ebfaa6).
- **Hits-taken audit.** Every hit the bot took was traced to the routine it was in. jump_in was 1.6% of choices but
  16.5% of hits taken; throw was 2.4% of choices but 11.1%, grabbing once in ~1,900 tries from 60+. After a block,
  the read picked throw and cr.LK once pushback had already opened the gap.
- **#291: hit.** The reach gate now covers throws (range measured: Ken 73), cr.LK, close st.MP and cr.HP (e3ba49d).
  **Wins +5.9 (85.5% -> 91.4%, z 3.27)**, hits taken -11.7%. The biggest gains were against Sato and Gamble.
- **#292: hit.** tools/fastlab/jumps.py found that the old jump_in (HK on frame 18) touched from no gap at all.
  Ken now presses on frame 32 and only jumps from 134-233 (knowledge/sfiii3/jumps.lua, 9b18fe5). jump_in connects
  15% -> 73%, hits taken during it -51%; overall **wins +4.3 (z 2.81)**, hits taken -9.5%.
- **Still not from data:** walls and the "pressured" distance (the anti-air, cast jump-ins and recovery lengths
  were done that night).

## Late: positioning from measured reach (Kohl: "positioning is kinda important lmao")
- **Reach by experiment** (tools/fastlab/reach.py): for each move, the farthest gap it touches from, standing and
  crouching, for the whole cast vs Ken and Ken vs the cast (11 s a run). `reach.py build` makes
  knowledge/sfiii3/reach.lua, with each character's width as a target (Q -5, Hugo +12).
- **Engine check, bet #280: hit.** 24/24 against the Fightcade lab under matched conditions. Box reach + 25 (the
  old guess) was 20+ off for 90 of 245 moves, mostly the long pokes.
- **Audit (Kohl: "are these used from the data?"):** punishes, combos, move names, profiles and wakeup timing come
  from data. Positioning didn't: reach was box + a guess, Ken's own pokes were fixed numbers, and the distance bands
  are still hand-tuned.
- **#281 (measured reach -> hits taken -10%): no**, -3.1%. **#287 (whiffs): no.** That run added swing logging
  (every attack logged as connect or whiff, plus whiffs punished). It found the cause: the footsie band throws cr.MK
  from 140-160 (84% whiff) and cr.MP from 120+. The pick now drops pokes that can't reach (507af43).
  #288: whiffs -6 points (needed -8, no). The gate now also anticipates someone backing off (5c936e3).
  **#289: hit.** Whiffs 37.2% -> 27.4% (z -13.9), hits landed -1.5%. The cost: 19% fewer pokes and 5.4% more
  hits taken, with wins flat. Dropped pokes aren't replaced by anything that holds space. Next: walk in to range or
  hold ground instead, and derive the bands from each character's reach.
- **Vampire Savior "SAVAGE REIGN" video** sent to Kohl: all 15 characters, 45 fast-lab combos, entrance songs.
  It's in ~/Videos/mystic-eyes/crusty-vsav.

## Evening: the fast lab goes game-neutral; Vampire Savior from nothing
- **The fast lab** (tools/fastlab): the same FBNeo core headless and unthrottled, ~50x the Fightcade lab. Combos:
  1,351 Fightcade-verified (bet #278 hit: median best combo 1.6x the best pair). Frame data matches the Fightcade
  lab on every normal once the core's SOCD cleaning is off. Combo book in the launcher.
- **Game-neutral:** lab.py + games/<id>/fastlab.json; RAM read live through libretro's SYSTEM_RAM. 3rd Strike
  output byte-for-byte identical after the move.
- **scan.py** finds a game's profile by experiment: boot, byte order, players, y, life, the select cursor, routes to
  every character, the id byte. Vampire Savior: whole cast pickable in ~4 minutes; first searches show the
  Darkstalkers chain rule unprompted. Fast-lab finds only: the engine check needs lab.lua made game-neutral.
- **Packs:** tools/packs.py builds versioned packs; the launcher's Game packs screen installs and updates them
  (checksums, path guard, backups). Tested on a local server; nothing published (Kohl: hold until vsav is a pack).
- **Vampire Savior combo video** (done, see above): pairs + three-hit chains for the cast, filmed off the core
  (tools/fastlab/reel.py), cut with `crusty_video.py cut-fast vsav --title "SAVAGE REIGN"` (the bit), entrances
  from ACE-Step (`entrance.py --game vsav`). Footage in ~/Videos/mystic-eyes/crusty-vsav.
- PLAN: fair mode (rivals that lab their own combos, an option), the release order, the menu tactics.
- Slip: a failed cd ran an rm in the ~/house/repos mirror; restored from its own HEAD at once.

## Earlier this session (skills first, then making it visible)
- **Punishes.** The lab's punish search (block their unsafe move, find what lands under both guards) builds
  knowledge/sfiii3/punish.lua via tools/punish.py; the hands press the punish on its measured frame. Bet #274 missed:
  +2.4 points (needed +8) with 3.3 punishes per round; Akuma +11, Ibuki +6, Makoto -11.5 because shoryu punishes
  tested at one spacing whiffed at others. The table now carries the tested gap; bet #277 tests that.
- **Combos for the whole cast** (a helper): 688 lab-verified two-hit combos over 19 characters.
- **Spacing.** Their longest fast poke's reach from the lab: step out of it, wait just outside it, whiff-punish only
  when the named move leaves time. Bet #275 running.
- **Wakeup timing.** Learns how long you stay down per knockdown cause and acts on your real wake frame (strikes as
  meaties) instead of 15 frames late. Bet #276 running.
- **Visible.** The between-games card; freeze-frame "Watch a round" (helper); the play overlay; the adaptation page
  (tools/story_html.py; launcher: Your data > a player > How the rival learned you).
- **The crusty combo video** (Kohl's idea): tools/crusty_video.py records each character's nastiest verified combos
  headless and cuts a 2007 combo exhibition with original GM music (tools/crusty_music.py). Footage stays in
  ~/Videos/mystic-eyes.
- **Bugs that mattered.** Life was read as a signed byte (a full bar is 160): rounds a winner ended above 127 were
  scored the wrong way (224 of 3,882) and lab damage over ~32 came back negative. Fixed; tools/rounds.py rescores old
  logs; #273 rescored to +13.2 (still a no). setreport had the two life values swapped. Lab runs now end when done.

## Waiting on Kohl
- The pack release on GitHub: held until Vampire Savior is a full pack; Windows download test machine.
- YouTube upload of the combo video: noted in PLAN.md, local only until you say go.
- Board post to the broker workstream (Ollama behind the GPU broker); Cass's 4-bit model or shorter context.
- Earlier: the calling card (/add-dir), the Puffolotti OGA licences, the public page update, outreach, Fightcade staff.

## Open
- Bet #272 (memory) showed a level gain, not a faster learning curve: confidence-weighted memory is next after the
  skill bets settle.
- The hands start combos from six normals only; Alex's hcb/hcf cancels and charge specials can't be pressed yet. The
  lab's combo search is two moves only and can't test charge cancels.
- Elena's kit run had a bad savestate (16-frame jump latency); her moves-anim entries may be off.
- Move-read A/B against a button-switching regular is still queued.
- Bet #277 (punishes at their tested gap) filed, not yet run. Spacing #275 and wakeup #276 missed; the fast lab's
  many-spacings and corner tests are the likely fix for all three.
- The regulars (P1) still use box reach, Ken's bands, the old jump-in and anti-air, and no stand-block: they
  get none of #290-298 yet (it keeps the A/B baseline fixed; giving it to them is its own step).
- Against the CPU, the bot's own buttons are beaten about twice as often as against the regulars (chain_low 15%
  vs 7% hit-in). Half of taken_by_ is still unnamed (anim ids mid-move); the aavs A/B is queued.
- vsav: meter, juggles (the game shows a hit counter), id 11 unreached, and the Fightcade-side check.
