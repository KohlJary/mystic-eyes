# Status (2026-12-26, evening)

Main game: Third Strike (sfiii3nr1) in Fightcade's Flatpak FBNeo. Start it with `scripts/mystic` (the pad launcher)
or `3s-spar`. Earlier days are in git history and receipts/mystic-eyes/.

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
- **Vampire Savior combo video** in progress: pairs + three-hit chains for the cast, filmed off the core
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
- vsav: meter, juggles (the game shows a hit counter), id 11 unreached, and the Fightcade-side check.
