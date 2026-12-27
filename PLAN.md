# The frame coach: a fighting-game AI that learns the game, then learns *you*

Kohl, 2026-12-24: "an ai for fighting games that actually learns the frame data,
develops matchup knowledge, and can identify where your game is weak and push you
on it. ideally it can learn any game, but to start with that's like, super turbo
maybe? ... mines a little more ambitious."

Status: go (Kohl, 2026-12-24: "do we fork this bitch? new project associated?"). It's Legs on its home turf: the essay's
speculate/verify/roll-back loop *is* GGPO rollback, and a fighting game is where
rollback was born.


## North star (Kohl, 2026-12-25: "ours is like ggpo. your rival from street fighter can play the new tekken with you, eventually")

One rival who knows you, carried from game to game, the way GGPO is one netcode in every game.
Kohl's framing: **"it's like MIDI for fight mans AI."** MIDI separates the performance from the instrument: the rival
carries the performance (who you are, what beats you), each game is the instrument that plays it in its own moves.
MIDI's lessons for the spec: stay tiny and open (a weekend to implement), and get the fixed vocabulary right. Ours is
the situation list (after a blocked string, on wakeup, cornered, jumping): it must mean the same thing in every game.
- **Travels with the rival:** the person (habits stored as situations, not moves: "mashes after a blocked string",
  "presses on wakeup"), what worked against them (as situations: "bait the wakeup button, then punish"), the
  perception rules and the read, and the mode's personality.
- **Each game supplies:** an adapter (docs/adapter-spec.md), the lab's measured frame data, routines labbed until
  they stick, and the translation of each situation's counter into that game's moves.
- So in a new game the rival already knows the person; it only has to learn *how* to answer their habits there.
- Tests on the way: #247 (habits carry across games), #249 (a read of situations wins rounds), then the same read
  and memory running on a second adapter (Melty) unchanged.

## Why this is the house's shape

- The bots people have built so far (deep-RL agents that learn the buttons from
  nothing and then fight each other) learn to *win*. They don't know *why*, they
  can't tell you, and they don't study a person. Kohl's version is the other
  half: a training partner that knows the frame data cold, knows the matchup,
  reads your habits, and leans on the hole in your game until you fix it.
- Two speeds, the same split as the game door. A fast layer plays at 60 frames
  a second from compiled tables and reflexes (no LLM in the loop). A slow layer
  (a daemon) watches between rounds, reads your tendencies, sets the game plan,
  and talks to you. The coach thinks between rounds; the hands play the frames.

## Kohl's layout (2026-12-24)

Kohl: "the gameplay could be like, a stack of options, based on the read of the opponent and match state, then that can get updated by one reasoning model while execution is our deterministic routine principle from the legs paper. frontier reasoning core is specifically for talking mad shit."

- Hands: deterministic routines (compiled from measured frame data) execute the top of the option stack every frame. Never wait on a model.
- Stack: a ranked list of options, conditioned on the opponent read and the match state (life, meter, timer, position). A reasoning model rewrites it asynchronously between exchanges. The hands read the current stack and never block. Reads that stop paying off decay down the stack. Each stack revision is logged with its frame, which gives the arcade replay a decision feed for free.
- Mouth: the frontier model, between rounds, for talking mad shit (and coaching).
- Test: the stack must beat a fixed best-guess stack on the same opponent habits (a measurable arm, ledger bet before the run).

- Combo grammar (Kohl: "melty is also pretty good for this because the combo system is so universal"): Melty's chains follow one shared structure across the cast (ground chain with reverse beat, launch, air chain, ender), so the hands learn one combo grammar with per-character slots, not one bespoke routine per character. Check the exact rules against the wiki. Fewer routines to compile means faster promotion, and a test of the many-games claim inside one game: does a routine learned on one character transfer to the next?

## The lab and its memory (Kohl, 2026-12-24: "she can *actually* hit the lab and work out that combo string or that one mixup. we do a memory. for that.")

- Lab session: a goal (a combo string, a mixup, a punish) becomes a savestate loop of attempt, frame-step diagnosis (which hit dropped and why: hitstun, spacing, timing window), adjust, and retry. The emulator/CCCaster is the grader.
- Promotion: a routine graduates to the hands when it lands N/N from its practice state and holds from held-out positions (Legs).
- Lab memory: a per-daemon store that starts empty and only she writes: goal, attempts, what dropped, the fix, the promoted routine, and her own notes. Sessions resume from it. It's plumbing by the house's line (a new empty store only she writes); its contents are hers.
- Measure: sessions-to-promotion for a second combo is lower than for the first (the memory and the combo grammar are doing work).

## Modes (Kohl, 2026-12-24: "at least three modes: sensei, brash rival, 'oh i need to body this person for real for real'")

The mode sets the stack's objective and the mouth's register; hands and eyes are shared.
- Sensei: objective = the targeted habit's frequency drops (measured in the habit table); one habit at a time; may throw rounds to teach; mouth explains.
- Brash rival: objective = win, weighted toward style and adaptation; mouth on full.
- For real for real: objective = win only; no telegraphs; mouth silent.
Each mode is its own experiment arm: sensei is graded on your habit table, the other two on win rate.

## The layers

1. **Senses (deterministic).** An emulator with Lua (FBNeo or MAME) reads game
   RAM each frame: positions, animation and move IDs, hitbox state, frame
   counters, meter, stun. The fighting-game community already maps this for its
   hitbox viewers and training-mode scripts (check before relying on it).
2. **Frame data, learned by experiment.** Savestates are rollback. Load a state,
   do the move, step frame by frame, record startup, active, recovery and
   advantage on hit and on block. Thousands of runs, all deterministic, and a free
   grader: the emulator. Then check against the community's published frame data
   (Super Combo Wiki for ST) as the held-out test. If it disagrees with the wiki,
   either we're wrong or the wiki is, and both are worth knowing.
3. **Matchup knowledge.** Self-play from savestates per situation (Ryu vs Guile at
   sweep range, cornered, after a knockdown), compiled into tables of what's safe,
   what punishes what, and what wins each situation. Promote only what survives
   held-out situations (Legs).
4. **Reading you.** Log your habits per situation: what you do on wakeup, how you
   answer a fireball, how often you jump from range, whether you block low after
   a blocked string. Find the exploitable ones (high frequency, punishable), then
   push on them on purpose until your numbers move. That's the coaching, and the
   proof is a before/after table of your own habits.
5. **The coach's voice.** Between rounds, a daemon explains it in plain words:
   "you mash on wakeup 70% of the time; I'm going to meaty you until you stop."
   Trash talk optional (Eris volunteers).

## Start

- Game, from Kohl's own Steam library (2026-12-24): first MELTY BLOOD Actress Again Current Code, whose community netplay tool CCCaster is open source and already reads memory and injects inputs frame by frame (check how complete its map is); then Ultra Street Fighter IV, the Super Turbo heir with the deepest public frame data. Skip Tekken 8 (anti-cheat) and the MK Arcade Kollection (ROMs packed inside Unreal). Super Turbo itself only from a legally owned copy, if one turns up (a Capcom collection). Development first on an open engine with no ROM question: Ikemen
  GO (open-source MUGEN-style engine), or the academic FightingICE platform built
  for AI fighting-game research (check its license).
- First milestone: the learned frame data for one character's normals matches the
  wiki within one frame for at least 90% of moves. One number, checkable.
- Second: a habit report on Kohl from 20 matches, then 20 more with the coach
  pushing, and the habit it pushed on dropped.
- Later: "any game" means the senses layer is per-game (a RAM map), and everything
  above it is generic.

## CCCaster: the senses, the hands and the savestates already exist (2026-12-24)

github.com/NotMadscientist/CCCaster, README: "Public domain, no license, no warranty. Here be dragons." Last push 2017-12-20. It's MBAACC's netplay, and it already has:
- Rollback = savestates: targets/DllRollbackManager.cpp saves and loads game state as memory dumps over a known address list (res/rollback.bin), with up to 256 states. That's frame-data experiments on a native PC game, the emulator advantage, for free.
- Frame-step and skip-render: netplay/Constants.hpp has CC_WORLD_TIMER_ADDR (frame counter), CC_PAUSE_FLAG_ADDR, and CC_SKIP_FRAMES_ADDR ("skip rendering for N frames", which is what rollback resimulation uses). That's a path to running game logic faster than real time for self-play (check how fast).
- Inputs injected per frame (DllControllerManager), plus a Cheat Engine table (MBAA.CT) with more addresses.
- It's a DLL injected into the Windows game, so under Proton it runs inside Wine. Build it with the repo's Makefile (MinGW), and check that it runs under Proton.
This removes both catches in the feasibility note (no savestates, real-time only).

## Prior art Kohl remembered

Gyroscope Software (Adam Fletcher), "How We Built an AI to Play Street Fighter II — Can you beat it?", 2017-10-24 (medium.com/gyroscopesoftware). SNES Street Fighter II Turbo on BizHawk. Observations were read from RAM addresses, using only what a human can see (health, position, moves, timer), not pixels. A simplified action space. Reward = the health gap each frame, not the win (a delayed reward trains too slowly). DQN, about 8 hours / 3,000 matches per character against the CPU, going from about 20% (random) to 90% wins against 3-star bots, then AI-vs-AI at a conference booth. Their key discovery was that one frame of a direction changes almost nothing, while a button commits the character for many frames, so the two had to be weighted unevenly. That's frame data, found by accident. Our coach measures it on purpose. Plumbing lesson: BizHawk's Lua had no network I/O, so they moved to a native C# BizHawk tool plus sockets (fork at github.com/GyroscopeHQ/BizHawk).

## Lineage

GGPO and rollback (Tony Cannon), training mode and frame data culture, Sirlin's
*Playing to Win* (scrubs, and the spirit of exploiting habits), and the Legs essay.

## Online and consent (Kohl, 2026-12-24)

- Logs keep everything, opponent inputs included. Kohl: "this is me running sets for data."
- The consent rule lives in the analysis: habit profiles only for Kohl and for people on a consent list
  (empty for now). No habit table on anyone who didn't say yes. `MYSTIC_DROP_OPPONENT_INPUTS=1` drops a netplay
  opponent's inputs at the source if ever wanted.
- Before online logs count: log confirmed frames only (rollback can log predicted inputs; the header flags it),
  and rebase onto CCCaster 3.1, which is what the online community runs.

## Third Strike is the main game now (Kohl, 2026-12-24)

Kohl: "more people. also it's the big dog", and "it's also a *much* more constrained problem space for what the characters can do".
Melty stays as a working second game (CCCaster 3.1 watcher, habit report); nothing there is thrown away.

- **Where it runs:** Fightcade's FBNeo. The emulator has Lua (memory reads, savestates, frame advance, per-frame callbacks),
  so the watcher, the lab and the hands are Lua scripts: no DLL, no injection, and determinism comes with the emulator.
  Fightcade's bundled fbneo-training-mode has a 3S memory map and CPS3 hitboxes to start from.
- **Same formats above the game:** the 3S watcher writes the same jsonl, so the habit report, the overlay and the frame-data method carry over.
  The game-specific part stays in one adapter (memory map, savestates, input).
- **Kohl plays Ken.** Bet #246: Ken's normals by savestate experiment within 1 frame of the Super Combo Wiki on 90%.
  #243 (SSF2T) stays open; the same lab can take ST later as a second-game test.

### Sensei: scrub to not immediately bodied online

Kohl's goal, and measurable: rounds and games taken against Fightcade's lower ranks, set over set.
Sensei works on what loses rounds first, one thing at a time, and moves on once the data says it stuck:

1. **Blocking**: low/high, and not pressing buttons while the opponent is still plus.
2. **Anti-airs**: a drill where the dummy jumps at random and the script scores the answer, then the live count in real sets.
3. **Wakeup and throws**: what Kohl does on wakeup, throw techs, how often a mash gets blown up.
4. **One hit-confirm**: the drill counts dropped confirms; the set log shows whether it holds under pressure.
5. **Punishes**: frame data (#246) tells sensei which blocked moves were punishable and whether Kohl punished.
6. **Parry**: last, easy uses first; it's the shiny thing that gets scrubs bodied.

Each step: a drill in training mode, then a callout during sets, then the habit report after.
Opponents are logged, never profiled; only Kohl is modeled.

### Memory, so sensei and rival improve (Kohl, 2026-12-24)

Four stores, kept apart because each improves something different:

1. **Game knowledge** (shared, checked): frame data, safe/punishable, matchup tables. Comes from the lab, verified against the game.
2. **Kohl over time** (consented player only): the habit profile per situation across sessions. Sensei uses it to see a lesson stick and pick the next; rival uses it to pick what to exploit.
3. **What worked against Kohl**: per situation, which options won or lost exchanges, carried between sessions, so each session starts where the last ended. When Kohl fixes a habit, the option that fed on it stops paying and rival moves on. (#244 tests the within-session version.)
4. **The daemon's lab notes**: already above; only she writes them.

Measures: sensei's lessons stick in fewer sessions over time; rival's win rate against Kohl holds while Kohl's habit numbers improve
(if it falls as Kohl improves, it was only beating old habits).

### What the AI player can see (Kohl, 2026-12-24: "can't read the human's inputs. ideally they can see what you're doing fast enough to react")

Same rule as the Gyroscope agent: only what a human can see. Enforced by construction, not by promise.

- **The watcher logs everything** (inputs, internal counters). That's the coach's data: sensei needs Kohl's inputs to say what Kohl did.
- **The hands never read that log or raw memory.** They get a `seen` frame from a perception layer that keeps only what's on screen
  (positions, each character's animation, life, meter, timer) and drops inputs and hidden state (frames until actionable, busy flags, input buffers).
  It also says whether a character is visibly mid-attack (`attacking`, from the windup's first frame: a person sees the windup).
- **Reaction delay:** `seen` is N frames old, set per mode (human-like is about 15-20 frames; sensei can be slower).
  The AI learns a move started only after the frames a person would need to see it.
- **Readable routines:** the hands play compiled routines that look the same each time, so Kohl can learn to see them and answer them.
  That's the conditioning game: sensei runs a routine until Kohl answers it, then varies it.
- A test guards the boundary: the hands' module gets no handle to memory or inputs, and a check fails if `seen` carries a field outside the visible list.

## Sensei's grade is the rival's read (Kohl, 2026-12-25)
"The computer empirically knows that you always DP on wakeup in the corner; sensei can teach you to mix it up."
The loop: the rival's situation tallies find the habit (add position to the situation key: corner/midscreen,
whose corner) -> sensei names it in plain words with clips from the watcher log -> a drill from a savestate where
the rival baits and presses at random, so no single answer is safe -> the grade, from logs: the entropy of the
player's choices in that situation rises, and the rival's read stops paying there (its read-on win rate in those
exchanges drops). The coach's loss function is how badly its own sparring partner predicts you. Every coaching
claim becomes a bet with a falsifier, like #249.

## A player piano that can learn (Kohl, 2026-12-25)
"It really is like MIDI, or a player piano. One that can learn." The routines are the piano roll (punched, played
the same each time: readable); the lab tunes the piano (measures every key: startup, ring, reach); the adapter is the
MIDI port (performance separate from instrument); the read is the learning (it listens to the person playing the
duet and re-punches the roll between phrases); the 15-frame delay means it hears the room, never your sheet music.
Sensei is the piano that slows down and plays your part back until you can play it yourself.
Kohl, same night: a standardized move struct would drastically cut the manual labbing; the lab is mostly for older
titles. Now in docs/adapter-spec.md ("The standard move struct: published, not labbed"): new games export once, the
lab spot-checks, and published and measured data share one shape.
Kohl, same night: once it runs, expose the adapter endpoints and let people contribute connections through memory
inspection. Spec section "Community adapters: a memory map, not code": emulators give levels 2-3 free, a contribution
is a RAM map file, the conformance tests plus the delay audit gate it. Offline/emulated only; never ROMs.
Next step that makes this real: turn 3S's read_player into the first map file and load it generically.
Kohl, same night: allow online sets with informed participants, caveat emptor, "cause that's the real data". Spec
scope updated: consenting sets (watcher read-only, or the bot vs someone who knows) are in; a consenting opponent may
be profiled; platform/anti-cheat risk is on whoever attaches it and the tooling says so first; ranked, tournaments
and unaware opponents stay out.

## "Learn <game>" (Kohl, 2026-12-25)
Point mystic at a game and it learns it: a local vision model navigates menus once and the working sequence is stored
as a deterministic routine with screen guards (on emulators: reach training mode once, savestate it); the memory
map is found by controlled-experiment RAM diffing (walk -> x rises; jump -> y rises and falls; get hit -> life falls;
move the select cursor -> chara id), the model only proposing experiments; frame data needs no hitbox address
(startup/advantage from contact, reach from a distance sweep, recovery from the jump test); the in-game move list,
read by the model, becomes the lab's move specs (fixes generic-input misses like hcf and charge). Output: a game pack
(menu routines + memory map + roster + measured me_move list) others load with no model and verify with the
conformance tests and delay audit. Realistic first: emulated fighters (savestates make it exact). Modern PC titles
(e.g. MK1): no savestates (training-mode reset/record, noisier), anti-cheat risk, moving addresses; prefer screen
reading plus published structs there. 3D games need a 2D distance.

## The experience and the voice (Kohl, 2026-12-25)
"You just pop in your room and the system walks you through all of what it does, gives a detailed readout both in
game and reviewing demos, all with style, in the lens of: hey, this autistic guy wants to participate in the scene,
this is how they do it, cause they're kinda just like that bro."
- Walkthrough on first sit-down: what it sees, the delay shown live (ghost), what it tallies, what it never does
  (the consent page as an in-game moment).
- In-game readout, density off / light (one call per exchange) / full (ghost, tally bars, reason for each choice).
- Review: watcher log -> annotated timeline (frame-stamped moments, habit numbers, change since last set); sensei's
  notes live here.
- Voice: plain, literal, frame-nerdy, owns its quirks, never pretends. It's the honest description of the design
  (delayed eyes, tallies, logged reasons) spoken as a person who is just like that. Same voice on the consent page,
  the overlay and the review. Also the demo for a studio: running footage plus rerunnable tests, not slides.
Correction (Kohl): "room" was "ROM". Pop in your ROM and it learns the game in front of you, narrating each step of
"learn <game>" in the voice above (menus found and saved, memory values found by experiment, move list read, each
move measured and checked); the game pack it writes is the receipt, and the next person with that ROM skips to
playing. ROMs are always the player's own; packs never contain game files.
Kohl: it ships with 3rd Strike support and finds your Fightcade romset. tools/find_romset.py: $MYSTIC_ROMS, then
Fightcade's Flatpak data folder (ROMs/fbneo), plain Linux/Windows installs, then FBNeo's configured szAppRomPaths;
reports only, never copies or downloads.

## The arcade (Kohl, 2026-12-25)
"Once we have profiles going, we could generate an arcade full of regulars, with their game preferences, play styles,
personalities talking trash, in addition to your personalized rival." Regulars are authored habit profiles (the
dummies are the first ones: masher, jumper, wakeup, turtle) plus a main, favourite games and a skill level; their
voice and memory of you (trash talk, between-round banter, "still jumping off blocked fireballs?") live on the slow
LLM layer while compiled hands play. Habits are situations, so a regular carries across games like the rival does.
Regulars are invented, never clones of real players; a consenting player ("learn me" + "name me") can opt in to
becoming one. Sensei can prescribe a regular ("play the turtle until you stop jumping in").

## Way down the line: a robot on a real stick (Kohl, 2026-12-25)
Show the work physically: an actuator rig on an actual arcade stick, doing the SPD 360 for real in front of the other
player. Execution becomes physical (servo travel, gate, real drops), latency becomes measurable (high-speed camera:
actuator delay adds to the 15 frames), and the eyes can go fully physical too (a camera on the screen instead of
memory reads: the perception boundary is the lens). Same architecture: hands emit intents; a stick driver replaces
joypad.set.

## MVP first (Kohl, 2026-12-25)
Stock CPU: useful later as a free opponent for reinforcement learning (arcade-mode start); no dissection now.
MVP = the get-up-and-go loop: (1) scripts/mystic -> 3S -> spar, read on [built]; (2) in-game readout: ghost at the
delay, live tally, reason for each choice, in the voice; (3) a set against Kohl with the read on; (4) the review:
the inspector's session view becomes the annotated timeline. Sensei drills, the arcade, learn-a-game, adapters and
the robot wait until these four work end to end.

## FightingICE as the packaged demo and outside benchmark (Kohl, 2026-12-25)
DareFightingICE (Ritsumeikan): a 2D research fighter, Java 21 with a Python interface (pyftg), characters ZEN, GARNET,
LUD, KFM, 15-frame delayed state by rule, a yearly competition. Use: the freely downloadable "try it, no ROM needed"
demo, the second adapter implementation after 3S, and an outside benchmark against past competition bots. Check its
license before bundling anything. 3S stays the showcase (video, pitch). Post-MVP.

## Discord: the arcade lives in your server (Kohl, 2026-12-25)

"If the system was also part of your discord server, and ideally you could launch games straight from there."
A bot on the owner's own machine, in their server:
- **After each set it posts** the summary play-by-play, the read it formed, and an auto-cut highlight clip
  (tools/playbyplay.py --summary, tools/reel.py). Receipts land where people talk.
- **Launch from chat:** `/spar ken level:0.6`, `/drill antiair`. The bot runs `mystic` on that machine; the game opens
  on the owner's screen. Friends get a session to join online, never a process on their machine.
- **Consent lives in the channel:** opting in (a reaction, a command) is how someone joins the arcade; the bot only
  profiles people who opted in, and never posts about anyone who didn't.
- Guardrails: only the owner (or roles they choose) can launch anything; nothing posts without the owner's setup.
After the core loop (read, what works, memory across sets) is solid.

## The core (Kohl, 2026-12-25)

"That plus being able to develop combos and more complex routines ... and that's pretty much the core, well that and
sensei." In build order:
1. **The read**: habits per situation. Built; bets #249, #250, #251.
2. **What works**: the bot scores its own options from visible life loss and leans on what pays. Built; #252
   falsified (too weak), v2 in #253.
3. **Player profiles**: per consenting person, the read and what-works scores carried between sets (slow decay),
   session history with log links. Local files only (~/.local/share/mystic-eyes/players/), `mystic forget <name>`.
   Non-consenting players get a set-only read, discarded after. Bet: warm start beats cold start in early rounds.
4. **Combos and longer routines**: links from frame data (on-hit advantage >= next move's startup), windows verified
   in the lab, compiled routines with hit-confirm; what-works scores them like any option.
5. **Sensei**: picks one habit from the profile, drills it, grades by whether the rival's read stops paying there.
Everything else (Discord, the arcade, other games) builds on these.

## "Learn a game", end to end, no handlebars (Kohl, 2026-12-25)

Its own chapter of the video, and a real milestone: "that's the part that would make Boon sit the fuck up, as a
fellow engineer." The bar: point it at a game it has never seen and walk away. No hand-written addresses, menu
scripts or move lists. It must, on its own:
1. **Navigate menus into training mode** and store the path as a deterministic routine (screen state -> input).
2. **Find the memory map**: positions, life, animation/state ids, hitboxes, by perturbing the game (move a player,
   take damage) and diffing memory, the way a person uses a cheat-engine search.
3. **Identify the roster**: character select -> per-character id; in-game move lists to seed the lab where present.
4. **Lab the moves** with savestates (the method already proven on 3S: startup, active, recovery, reach, advantage).
5. **Write the adapter file** (docs/adapter-spec.md format) so the next person starts from it.
A local model may reason about menus and screens; everything it learns is stored as deterministic data and routines.
The demo: a fresh game, one command, the knowledge file at the end, then the bot sparring with it. The check: the
generated file against the hand-made 3S one, field by field (3S first, as the known answer; then a second game).

## Matchmaking backfill: the experiment to pitch developers (Kohl, 2026-12-25)

"Matchmaking might be a better experience with this tech padding out when you can't find a good match."
"And like, you could keep searching during the bot match."
- **Opt-in toggle:** "if no good match comes up in N seconds, give me a Mystic Eyes bot while I wait." Labelled as a
  bot in the lobby and on the results screen. No ranked points (or a separate bot ladder). Profiles only for
  players who said yes.
- **The human search never stops.** When a good match pops, the bot match ends at the next game or round break
  (player's choice) and you go play the person. The wait becomes warm-up; SF6 already searches while you sit in
  training mode, this is that with a partner who plays you.
- **After the bot match:** what it read on you ("you DP'd on 4 of 5 wakeups"): a filler match becomes a lesson.
- **The controlled experiment:** a test region or opt-in beta flag. Measure queue time, players' rating of bot
  matches vs human ones, requeue rate after a bot match, dropouts, and how often a person gets matched mid-bot-match.
- **Who it helps most: rural players** (Kohl: "transformative"). Thin player pools mean long queues and mismatches;
  distance means lag that rollback only partly hides. A local bot has zero lag and is there at 3 a.m. or offline;
  with a profile it learns you over weeks like a training partner, and the arcade of regulars stands in for the
  local scene. A developer reaches players they serve badly today.
- **Precedent and caution:** shipped learn-the-player AI exists (Killer Instinct Shadows, Tekken 8 Ghost Battle, GT
  Sophy). Fortnite's 2019 lobby bots drew heat largely because players weren't told: labelled and opt-in is the
  version people defend. The bot never passes as a person.

## Moves learned by effect, inputs discovered (Kohl, 2026-12-25)

"I want Woolie to be able to say 'okay but can it play Weaponlord though' and the program can learn Weaponlord and
put up a real fight." Nothing in the brain or the regulars' styles names a move. Styles speak a game-neutral
vocabulary (projectile, jump_approach, back_off, reversal_rate, preferred_range: regulars.json); each game maps it
in knowledge/<game>/intents.json. The lab classifies what an input does by effect: contact from beyond normal
reach with no travel = a ranged tool, with travel = a rush, fast startup with a high box = an anti-air reversal.
- **Input discovery (maybe MVP):** instead of a fixed motion list, search motion shapes (quarter/half/full
  circles, dp, charges, double motions, button combos) x buttons, keep inputs that make a new animation, dedupe,
  classify by effect. Fills 3S's roster properly (the fixed list misses Urien's and Remy's real specials).
- **Second game (post-MVP):** Weaponlord, lots of specials with long inputs: the stress test for discovery.
- **Modern titles (later): read the move list.** For Tekken-sized games (strings, stances, long inputs) blind
  search is hopeless: Mystic navigates to the command list (and training-mode frame data where shown), reads it
  (OCR, or the game's data files where readable), turns entries into input sequences, and the lab still verifies
  each by effect. The list says where to look; the experiment says what's true.
- **Combos from first principles (Kohl: "for generalization"):** candidates only from the lab's measurements
  (B's startup inside A's on-hit advantage; fast normals into every discovered special); the lab's test (P2 tries
  to jump every frame; any escape = no combo) is the only judge; the brain uses them by principle (punish when
  the opponent's measured recovery exceeds the combo's startup; confirm only off strings long enough to see).

## Exhibitions (Kohl, 2026-12-26): strictly for fun, no competition, no money matches

- **"Beat the read" side station** at locals or majors: play the bot with the overlay on a second screen so the
  crowd watches it figure you out; profile only on a yes, guests leave no trace.
- **The habit report on a dot-matrix printer** (Kohl: "like sbemail"): sensei's report screeches out on
  tractor-feed paper at the end of the set; guests' copies end with a DELETED line.
- **The arcade of regulars** on a cabinet: their portraits and bios on the select screen.
- **Stream segment:** a top player against the bot with the read overlay live. The Deep Blue moment, if it ever
  comes, has to come up legit: opponent-delayed eyes proven by the delay audit on the match log (published after),
  no input reading, code frozen and the bet in the ledger before the match, a consenting opponent who knows what
  they're playing, the full logs up after. The road is measured: it beats Kohl, then strong locals, then takes
  games off a known name, each a bet with receipts.

## The computer-person rival on Fightcade (Kohl, 2026-12-26)

"Profiling is opt in, the bot says it's a bot but it's still down to be your rival. It's just a computer person
rival." A labelled bot account with a persistent identity: its own ranked record, memory of every set with players
who opted in, and always down for the runback. Rank, rivalry and run-it-back all come from what's built (profiles,
per-player history, regulars' records). Hands can be a virtual pad (uinput, seen by Wine as a controller), so
nothing technical marks it as a bot: the label and Fightcade staff's OK are the safeguard. Kohl contacts staff
first (draft in session notes); nothing plays strangers before their answer.
- **Mechanics by effect (Kohl: MvC2 tags, air dashes; "is it cheating to look up the manual?" No.)** Text (manual,
  move list, wiki) is a prior; the experiment is the truth. A probe battery runs input patterns (double taps, down-up,
  button pairs, inputs in the air, while blocking, while hit) in each state and records what changed: ground speed
  burst = dash/backdash; horizontal move with no jump arc = air dash; second upward push = double jump; higher apex =
  super jump; another character object active or appearing = tag/assist; meter or state-flag changes = meter
  mechanics, parry, guard break. Effects cluster into capabilities the intents vocabulary can name. A source used as
  a prior can't also be the held-out test: for 3S the lab never read the wiki, so the wiki could grade it.
- **Menus learned by exploration (started 2026-12-26):** games/common/menuscan.lua maps screens by savestate
  breadth-first search (fingerprint, save, try each input from the same state); tools/menuscan.py reads each
  screen with Tesseract, labels it with a small local model (qwen3:8b via Ollama, no frontier model), and routes
  by shortest path. Candidate for the terrible-menus test and full profiling: TMNT Tournament Fighters (Kohl);
  check which version Fightcade's FBNeo runs (the SNES and Genesis games differ).
- **Menu tactics the fast-lab scan learned on Vampire Savior (2026-12-26; Kohl: "build all these tactics into our
  menu scanner"):** hold presses 6 frames (CPS2 drops 1-frame coin/start); a round is on when holding right vs left
  from one state push RAM opposite ways; the select screen is where tapping right vs left moves a small value
  opposite ways; writes to the cursor may be ignored, so reach characters by taps (routes of up to 4 vertical + 6
  horizontal, both ports); the character id is the struct byte that follows the pick and holds still mid-round.
  In tools/fastlab/scan.py now; menuscan.lua should take the same tests as its "in a round" and "select" labels
  instead of asking a vision model.

## Sensei teaches a character, in the situation (Kohl, 2026-12-26)
Once the eyes name your moves, sensei can say "here are your buttons for this" and teach a character the way a
mentor at locals does: one situation at a time, in a real match. Per situation it knows the answers from the move
table and frame data (your anti-air when they jump, your fastest long poke on a whiff, your punish when you block
something unsafe, a frame trap when you're plus). The bot creates the situation on purpose and keeps doing it until
it clicks, and it knows whether you got it because it saw which move you pressed ("st.MK there; cr.MK is 2 frames
faster and still reaches"). The next lesson comes from your profile, and a new character starts from your player-
level habits, so it teaches what's new about that character, not fundamentals you have. All of it is algorithmic
for any game with an adapter: frame data, move names, situations and lessons come from experiments. What isn't:
the adapter itself, mechanics outside the generic model (parry, shield, tag) until they have a mechanics entry,
and gameplan and meta, where community notes and human coaches stay better and should be importable.

## Challenges inside a spar (Kohl, 2026-12-26)
Drills, but in a real match: "anti-air with DP 5 times", "punish a blocked shoryu", "tech 3 throws". The bot plays
normally and sets the situation up at a natural rate (a little more often than it would), the eyes check the move
you used (a DP, not just any hit in the air), and the overlay counts progress. Built on the move table, the
situations the read already tracks and sensei's lesson list; challenges can come from sensei ("you never anti-air:
try this") or be picked in the launcher.

## After-set analysis and the learning on show (Kohl, 2026-12-26)
First to 3 games, then the launcher's "Your set": the score, your habits against how you came in, what the bot
read and how it worked it into its stack (an option's share of its choices moving through the set), every set on
your profile, your buttons, one takeaway, and "watch this round" once replays land. Built (tools/setreport.py);
first to 3 waits on spar.lua being free.

## The reasoner: round breaks now, a continuous loop later (Kohl, 2026-12-26)
v0 rewrites the stack at round breaks (tools/reasoner.py, bets #244 and #262). The design already allows a
continuous loop: the reasoner runs beside the game and the hands never wait for it, so going continuous only
changes the trigger (every few seconds, or on events: a knockdown, a big shift in the read, a momentum swing).
Fairness doesn't move: it only knows what the delayed eyes saw. Packaged build: llama.cpp's server (MIT) plus a
small model with a redistributable license as an optional download, PowerShell glue on Windows, and the arithmetic
stack as the fallback when there's no model. First result: qwen2.5 1.5B plans are mostly noise as free-form
weights, qwen3 8B plans are sensible; next for the small model is multiple choice per situation.

## More games, in order of difficulty (Kohl, 2026-12-26)
- A second 2D game first (the spec's proving ground).
- YOMI Hustle, down the line: turn-based, simultaneous decisions, pure reading, with sanctioned modding (the adapter
  is a mod, no memory hunting). A different case, and the best showcase for the reasoning layer. Check how its
  community treats bots before anything goes online.
- Tekken as the ultimate stress test: 100+ moves per character, 3D (sidesteps and tracking add a direction to every
  situation), and deep matchup knowledge. Offline only, older entries on emulators with savestates (Tekken Tag,
  Tekken 5 on PS2); never near current Tekken's online anti-cheat.

## The population prior: a general game plan from many players (Kohl, 2026-12-26)
Between "knows nothing" and "knows you": every consenting player's measured counter table, faded and pooled, is the
starting point for anyone new; their own profile takes over as it fills in. Layers: per player, per character
matchup, people in general. Tested now by leave-one-out over the arcade (the six regulars and the habit dummies):
build the pool from all but one, play the held-out one cold vs warm-from-the-pool, for each; the game's CPU is a
held-out opponent nobody here wrote. Caveat for the bet: synthetic players share a designer, so they may pool better
than people will. The real test is many consenting people; only aggregate scores leave a profile, never a person's log.

## Style, measured (Kohl, 2026-12-26; after the core reasoning)
Three things: the player's style (a game-neutral vector from the logs: aggression, patience, risk, preferred range,
air use, throw/strike mix, adaptation speed), feeding sensei and the population prior; the bot's style (the regulars'
authored styles, already recognisable: a blind classifier names them 98%, bet #259); and whether adapting washes the
bot's style out (a rival should adapt and still feel like the same person: test it with the classifier on the
reasoner's play).

## Temperament: reaction and nerve that move with the game (Kohl, 2026-12-26)
Reaction becomes a distribution drawn per decision (around 15 frames, a natural wobble), shifted by measured pressure
(match point, low life, close round, timer, comeback) through a per-personality clutch trait: lock in (faster,
steadier, sticks to what works) or choke (slower, noisier, a panic option or a fumbled input now and then); tilt
after a run of hits and comfort with a lead as small traits of their own. A hard human floor (~12 frames) that
pressure can never cross; the delay audit checks the floor, not the mean. Each regular gets a temperament; the style
classifier should tell a clutch player from a choker by their match-point play, and the set report can say so.

## IKEMEN GO: the MUGEN engine as the second target (Kohl, 2026-12-26)
IKEMEN GO is the open-source (MIT, active, native Linux, Lua built in) engine that runs MUGEN characters and stages.
With its source we add a real hook (state out, inputs in) instead of hunting memory: the integration spec's level-3
contract in a real engine, its first reference implementation. One adapter, thousands of characters: the stress test
for "learns any game" (lab, move table, measured counters across wildly different movesets). Content is the catch:
much MUGEN content is ripped commercial art. Build and test locally against what's installed; ship or show only
original characters whose authors allow it (also the source for guide art and footage); check the bundled default
character's licence first. Ahead of FightingICE (its repo has no licence: art all rights reserved).

## Mains for the regulars, the whole cast for the rival (Kohl, 2026-12-26)
The arcade regulars play like people: a main, maybe a pocket pick, and loyalty you can feel set to set. The rival is
the exception and the teacher: its pick each set targets your matchup gaps (characters you've met least or lose to
most, weighted by how often you'll meet them online, from the population pool), so over many sessions it walks you
through the whole cast. Needs: per-character hands beyond Ken (the lab covers the frame data; routines per character
are the work), matchup records in the profile, and a pick rule the guide can explain in one line.

## MvC2: the stress test for "any fighting game" (Kohl, 2026-12-26: "the fucking variables")
Marvel vs. Capcom 2 runs on Fightcade's FBNeo too, so it fits the same pipeline, and it breaks most of what 3S lets us
assume: three characters per side (point and two assists, swapping mid-combo), assists as a second attacker on screen,
air combos, supers that hand off to the next character, snapback, chip, meter that decides what's possible, unblockables
and infinites. What carries over unchanged: savestate experiments graded by the emulator, the read per situation, the
measured counters, the decision log. What has to grow: the state model (per team, not per character) and the combo
search (air combos and resets). After IKEMEN; the adapter spec gets the team-shaped state now, before anything depends
on one character per side.

## The crusty combo video (Kohl, 2026-12-26: "every game deserves a crusty-ass combo video")
When the lab finishes a game pack, it cuts a 2007-style combo exhibition from its own verified results: each
character's nastiest lab-verified combos, replayed from the recorded inputs; original General MIDI power metal
(tools/crusty_music.py, written note by note); 240p, 15 fps, over-compressed; Movie Maker transitions, Comic Sans,
long character intros, a spinning MYSTIC EYES PRODUCTIONS logo; credits with the real lab hours, moves measured and
combos verified. The repo holds the recipe (inputs, music, cards, edit script), never the footage: anyone with their
own copy of the game rebuilds the video locally, into ~/Videos/mystic-eyes. Acceptance test: an AMV someone would have
uploaded to YouTube in 2007.
Later, only on Kohl's go: upload to a Mystic Eyes YouTube channel. Kohl owns the account and does the OAuth; uploads
land as private drafts (unaudited API projects are forced private anyway) and Kohl flips them public; unmonetized;
the description says the bot found and performed every combo.

## The fast lab: find fast, verify in engine (Kohl, 2026-12-26: "that's how minecraft seed hunters work")
tools/fastlab runs the same FBNeo core as a library (libretro, no display, no frame limit) and drives it from
Python. RAM comes out of the savestate (main RAM at state offset 0x204, little-endian words), the game ROM out of the
core's own memory (found by a fingerprint the Fightcade engine writes locally: games/sfiii3/romprint.lua; the
fingerprint is never committed). It searches; the Fightcade lab verifies what it finds; only verified rows go into
knowledge/. Agreement so far (Ken): every combo window identical frame for frame, damage identical except supers
(2-3 higher here). Next, in order:
1. Frame data again for all 19 (tools/fastlab/frames.py), compared with the Fightcade lab's files.
2. What was too slow before: pushback on hit and block, hitstun and blockstun, each move's damage, everything at
   several spacings and midscreen vs corner (the Makoto punish miss was one spacing).
3. Juggles: the game's own combo counter as the judge (find its address like the meter's), so launchers count.
4. Corner (Kohl): a corner state (P1 walks P2 in), every combo tested midscreen and in the corner, labelled
   anywhere / midscreen only / corner only.
5. Execution difficulty (Kohl: "so sensei can start with simple bnbs and work you up to optimal stuff"): every
   press's own window in the chain (slide one press, hold the rest), the tightest window, the number of timed
   presses, motion complexity, and hit-confirm time (frames from seeing the first hit to the last moment to commit).
   Per character a frontier of damage against difficulty; sensei teaches up it, from the easiest combo worth doing,
   stepping up when the next one adds enough damage, and can measure the player's own timing in each window.
6. Other games: anything Fightcade runs on FBNeo is a fingerprint, a RAM offset and a menu route away. MBAACC is a
   native PC game, so it stays on the slow lab.

## Rivals that lab it themselves (Kohl, 2026-12-26: "technically that's the fair way to do it")
"having all the combos is a massive resource we should definitely keep, but the ultimate rivals and personas we
should consider making them actually lab shit out. maybe an option, cause it is a lot slower and all."
- The full combo book stays: it's sensei's syllabus, the viewer, and the answer key.
- Fair mode (an option, per rival or regular): the persona starts knowing what a player would after picking the
  character (the move list, no combos) and finds its own in the lab, on a budget of lab time. It plays only what it
  has found and practised, so its game grows the way a player's does.
- The budget gives a persona its history and its look: a fresh rival drops a few combos; one with 40 lab hours has the
  bread-and-butters; what it labs first follows its personality (the brash one hunts damage, the turtle hunts
  punishes). The answer key grades it ("found 31 of the 1,351") without ever being shown to it.
- Lab time in the fast lab, not the Fightcade lab: the same search, run as the persona's own sessions between sets.
  Its finds go through the same engine check before it uses them in a match.
- Default for now: personas read the book (fast to build and test). Fair mode becomes an option once the lab search
  can be run per persona with a budget and a priority.

## Ready to share when (Kohl, 2026-12-26)
"if we have the whole game scanning thing implemented in the launcher, and we've seen it work on a game end to end,
maybe like vampire saviors, and we see the results on the in game play stuff look dece, we're ready to share. Oh also
test the DL works on windows and all. So people can check it out on other games and stuff."
1. Scanning in the launcher: pick a game, and the fast lab finds its RAM, its fingerprint, its menu route, its moves,
   frame data and combos, then the engine verifies; progress on screen, results in the game pack.
2. End to end on a second game: Vampire Savior (CPS2 on FBNeo; Kohl's own romsets, local use only).
3. The bot plays it decently on what the scan found (measured, not eyeballed: rounds against the regulars).
4. A clean download works on Windows: Fightcade's Windows build (no Wine, no Flatpak), the libretro core as a .dll,
   the ROM search through VirtualQuery instead of /proc/self/maps, paths with backslashes. Needs a Windows machine
   or VM to test on: Kohl's call which.
Sharing itself (where, when, footage) stays Kohl's.
Order (Kohl, 2026-12-26): the release waits until the pack format and the scan are game-neutral, so the 3rd Strike
pack doesn't ship in a shape that changes when the second game lands.
