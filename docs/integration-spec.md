# Mystic Eyes integration specification

> **Licence:** this specification is dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Implement it, copy it, fork it, no permission needed. The code that implements it is MIT (see [LICENSE](../LICENSE)).

**Draft 0.2. For fighting-game developers who want to build it in, and for people writing adapters for games
that already shipped.**

A game gives Mystic Eyes a handful of callbacks, the way it gives GGPO save, load and advance. In return it gets a
frame-data lab, an opponent that plays like a person and explains itself, habit reports, and a player profile the
player owns and can carry into the next game that integrates it. **If your game has rollback netcode, you already
have the hard part.**

This document supersedes the callback sketch in [adapter-spec.md](adapter-spec.md), which stays as the record of how
the 3rd Strike and Melty Blood adapters map onto it.

---

## 1. Status, scope and conventions

**Status.** A draft of the contract the code already uses, written down so a second implementation can be checked
against it. Today the core runs as Lua inside FBNeo (3rd Strike) and partly as a DLL inside CCCaster (Melty Blood).
There is no C library yet. Each section below says what is **built** (running and tested against the 3S adapter),
**partial**, or **specified only**.

**In scope:** the interface between a game and the core, the data formats that cross it (moves, intents, situations,
profiles), the rules the core enforces, and the tests that define "it works".

**Out of scope:** the core's internals (how the read weighs options, how the lab searches), the mouth's language
model, and any UI. Those can change without breaking an integration.

**Conventions.** MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119. Frames are the game's simulation ticks.
"Visible" means a person watching the screen could know it.

---

## 2. Design principles

1. **Small enough to implement in a weekend.** MIDI and GGPO spread because they asked very little. Every callback
   here is something a fighting game already computes.
2. **The opponent plays fair by construction, not by promise.** The part that chooses inputs gets only what is on
   screen, a human reaction time late. The core enforces this, and a conformance test fails any build that leaks.
3. **Habits are situations, not buttons.** "Mashes after a blocked string" means the same thing in every game. That
   shared vocabulary is what lets a player's profile, and their rival, move between games.
4. **Measured and published data are the same shape.** The lab writes the same move format a studio would export,
   so a game can skip the lab and the lab can audit a published file.
5. **The player owns their profile.** Profiles exist only for people who opted in, live where the player can see
   them, and are deleted on request.

---

## 3. Architecture

```
            game (yours)                         Mystic Eyes core
  ┌──────────────────────────────┐     ┌──────────────────────────────────────────┐
  │ simulation, rollback, input  │◀───▶│ adapter boundary: the callbacks (§5)      │
  └──────────────────────────────┘     ├──────────────────────────────────────────┤
                                       │ watcher   per-frame log, habit reports    │  level 1
                                       │ lab       frame data by experiment        │  level 2
                                       │ eyes      visible facts, delayed (§8)     │
                                       │ hands     routines + the read → inputs    │  level 3
                                       │ profile   portable, owned by the player   │  level 4
                                       └──────────────────────────────────────────┘
```

The **hands** are compiled routines (a punish, an anti-air, a pressure string), each played the same way every
time, so a player can learn to see them. Above them, the **read** tallies what the opponent does in each situation
and shifts the choice toward whatever beats the habit. Nothing that thinks in words runs inside a frame: a language
model, if present, rewrites the option list between exchanges and talks between rounds.

---

## 4. Integration levels

Adopt one level at a time. Each needs the callbacks of the levels before it.

| Level | You get | You provide | Status |
|---|---|---|---|
| 1. Watch | per-frame logs, habit reports, coaching notes after a set | `frame`, `in_match`, `get_visible`, `get_internal`, `get_input` | built (3S) |
| 2. Lab | frame data measured by experiment, a regression test for balance patches, combos found from first principles | level 1 + `save_state`, `load_state`, `free_state`, `set_input`, `advance_frame`, a move list (§6.1) | built (3S) |
| 3. Hands | an opponent on any player slot that plays like a person | level 2 + an intents map (§6.2) | built (3S) |
| 4. Profiles | the player's profile, readable and writable across games and sessions | level 3 + the situation detectors (§6.3) and somewhere to store a file (§6.4) | partial |

A game in development can replace most of level 2 by publishing its move data (§6.1), and the lab spot-checks it.

---

## 5. The game interface

### 5.1 Types

```c
#define ME_SPEC_VERSION 0x0002   /* 0.2 */

/* Every struct starts with its own size, set by whoever fills it, so either side can tell which fields exist. */

typedef struct me_visible {      /* what a person can see on screen; the ONLY thing the hands receive */
  uint32_t size;                 /* sizeof(me_visible) as the game compiled it */
  int32_t  x, y;                 /* world units, origin at the character's feet; y > 0 is airborne */
  int8_t   facing;               /* +1 faces right (toward +x), -1 faces left */
  uint32_t anim;                 /* a VISUAL id: animations that look the same on screen MUST share one id (§8.2) */
  uint8_t  airborne, knocked_down, crouching;
  uint8_t  attacking;            /* visibly in an attack animation, windup included */
  uint8_t  blocking;             /* visibly in a block animation or blockstun */
  int32_t  life, life_max;
  int32_t  meter, meter_max;     /* -1 if the game has none */
  uint32_t character;            /* the game's character id */
} me_visible;

typedef struct me_projectile {   /* a visible projectile or other independent attack object */
  int32_t  x, y;
  int8_t   facing;
  int8_t   owner;                /* player index */
  uint32_t anim;                 /* visual id, as above */
} me_projectile;

typedef struct me_world {        /* the rest of the screen; the hands receive it delayed, like me_visible */
  uint32_t size;
  int32_t  wall_left, wall_right;   /* the stage's walls or corners, world units; INT32_MIN/MAX if none */
  int32_t  timer;                /* round timer in frames, -1 if none */
  uint16_t round, rounds_to_win;
  uint16_t projectile_count;     /* entries filled in projectiles[] */
  me_projectile projectiles[16];
} me_world;

typedef struct me_internal {     /* watcher, lab and coach only; the hands MUST NOT receive this */
  uint32_t size;
  uint8_t  attack_box_active;    /* an attack hitbox exists this frame */
  uint32_t hits_taken;           /* monotonic: rises each time this player is hit */
  uint32_t blocks;               /* monotonic: rises each time this player blocks a hit */
  uint8_t  hitstop;              /* frames of hit freeze remaining */
  uint8_t  actionable;           /* could start any move this frame */
  uint8_t  being_thrown;
  uint32_t mechanic_flags;       /* game-specific states (parry, guard crush, tag), named in the move list */
} me_internal;

typedef struct me_input {        /* absolute directions, so logs match what the player held */
  uint32_t size;
  uint8_t  up, down, left, right;
  uint32_t buttons;              /* bitmask in the order the move list names */
} me_input;
```

### 5.2 Callbacks

```c
typedef struct me_game_callbacks {
  uint32_t size;                 /* sizeof(me_game_callbacks) as the game compiled it */
  uint32_t abi_version;          /* ME_SPEC_VERSION the game was built against */
  /* level 1: watch */
  uint32_t (*frame)(void *ctx);                                   /* monotonic within a match */
  int      (*in_match)(void *ctx);                                /* nonzero while a round is live */
  void     (*get_visible)(void *ctx, int player, me_visible *out);
  void     (*get_world)(void *ctx, me_world *out);
  void     (*get_internal)(void *ctx, int player, me_internal *out);
  void     (*get_input)(void *ctx, int player, me_input *out);    /* what the player held this frame */
  /* level 2: lab, the same shape as GGPO */
  int      (*save_state)(void *ctx, void **buf, size_t *len);
  int      (*load_state)(void *ctx, const void *buf, size_t len);
  void     (*free_state)(void *ctx, void *buf);
  void     (*set_input)(void *ctx, int player, const me_input *in);  /* applies to the next advance */
  void     (*advance_frame)(void *ctx);                           /* one tick; rendering not required */
} me_game_callbacks;
```

### 5.3 Requirements on the game

- `advance_frame` after `load_state` with the same inputs MUST produce the same `me_visible`, `me_world` and
  `me_internal` values, frame for frame (determinism, §10). Rollback games already guarantee this.
- `save_state`/`load_state` MUST be callable on any frame of a live round, and SHOULD cost under a millisecond:
  the lab calls them thousands of times per move.
- All callbacks are called from the simulation thread, between frames. The core never calls them during a frame.
- The core MUST NOT need rendering, audio or wall-clock time. A lab run SHOULD be able to step frames as fast as
  the simulation allows.
- **ABI baseline.** 0.2 is the first ABI baseline: nothing was built against 0.1's layout, so 0.2 reorders freely
  (`get_world` sits with the other level-1 getters). From 0.2 on, structs and the callback table are append-only.
- **Struct versions.** The caller sets `size` before a `get_*` call to the size it compiled; the game fills at most
  that many bytes and writes back the size it filled. Fields past the smaller of the two are absent. New fields are
  only ever appended, so a 0.2 core and a 0.3 game (or the reverse) agree on everything they share.
- **Buffer ownership.** A buffer the game returns (`save_state`) belongs to the game and is released only through
  `free_state`. A buffer the core returns (`char **` outputs) belongs to the core and is released only through
  `me_free`. Neither side frees the other's memory, so the two may use different allocators.
- Units: `x` and `y` are in the game's own world units. The move data's `scale_unit` (§6.1) tells the core how big
  a character is in those units, so distances compare across games.

### 5.4 What the core gives back

```c
me_session *me_start(const me_game_callbacks *cb, void *ctx, const me_config *cfg);
void me_watch_tick(me_session *s);                    /* level 1: once per frame */
void me_confirm(me_session *s, uint32_t frame);       /* netplay: frames up to here are final */
int  me_lab_measure(me_session *s, const char *moves_json, char **frame_data_json);   /* level 2 */
int  me_lab_combos(me_session *s, const char *moves_json, char **combos_json);        /* level 2 */
void me_hands_tick(me_session *s, int player);        /* level 3: before advance; sets that player's input */
int  me_profile_load(me_session *s, int player, const char *profile_json);           /* level 4 */
int  me_profile_save(me_session *s, int player, char **profile_json);                /* level 4 */
const char *me_explain(me_session *s, int player);    /* level 3: valid until the next tick; core-owned */
/* rollback (§7.1): the core's own state, for the game to keep beside its savestates */
size_t me_state_size(me_session *s);
int  me_state_save(me_session *s, void *buf, size_t len);
int  me_state_load(me_session *s, const void *buf, size_t len);
void me_free(me_session *s, void *p);                 /* releases any char ** the core returned */
void me_end(me_session *s);
```

`me_explain` returns one plain sentence ("your string ended; my read says you mash, so: Dragon Punch"). Games
SHOULD offer it in training mode. The reasons are part of the product, not debug output.

---

## 6. Data formats

All formats are JSON, UTF-8, with a top-level `"spec": "0.2"`. Unknown fields MUST be ignored, so formats can grow
without breaking readers.

### 6.1 Move data (published or measured)

One file per character. The lab writes this shape, and a studio can export it instead.

```json
{ "spec": "0.2", "game": "sfiii3", "character": "Ken", "scale_unit": 60, "source": "measured",
  "moves": [
    { "name": "cr.MK", "input": "2MK", "startup": 6, "active": 5, "recovery": 17,
      "adv_hit": -3, "adv_block": -2, "reach": 84, "reach_top": 14, "hits": 1,
      "flags": ["low", "cancel_special"], "invuln": null },
    { "name": "shoryu.LP", "input": "623LP", "startup": 2, "active": 8, "recovery": 26,
      "flags": ["invuln_start", "airborne", "knockdown"], "invuln": [1, 4] }
  ] }
```

The frame numbers are the lab's measurements of Ken. `scale_unit`, the flags and the invulnerability window are
illustrative: the lab doesn't measure invulnerability or flags yet. (The lab's block advantage reads 2 frames more
generous than the community wiki on most moves; hit advantage matches. That gap is open.)

| Field | Meaning |
|---|---|
| `startup` | frames before the first active frame (the community convention) |
| `active`, `recovery` | frames |
| `adv_hit`, `adv_block` | frame advantage when the first active frame connects |
| `reach`, `reach_top` | farthest and highest hitbox edge from the character's origin, world units |
| `input` | numpad notation: `2MK`, `623LP`, `[4]6LP` for charge, `41236HP` for half-circle |
| `flags` | from a fixed list: `low`, `overhead`, `throw`, `projectile`, `invuln_start`, `airborne`, `knockdown`, `cancel_special`, `cancel_super`, `armor`, `super`, `ex`, plus game-specific names declared in `"mechanics"` |
| `source` | `measured`, `published`, or `published+checked` (the lab agreed within 1 frame) |

**Built:** the lab measures startup, active, recovery, advantage and reach for every normal on all 19 3S
characters, and was exact against the community wiki on all 12 of Ken's normals. It finds specials by what they do
(a projectile reaches the opponent from range; a rush move travels and hits). **Partial:** charge and half-circle
motions aren't found by generic search yet; meter, supers and EX aren't measured.

### 6.2 Intents map

The hands choose among **intents**, game-neutral names for kinds of play. Each game maps them to its own moves. A
playstyle (a rival's, or an authored regular's) is written in intents only, so it carries to any game with a map.

```json
{ "spec": "0.2", "game": "sfiii3", "character": "Ken",
  "options": { "projectile": ["qcf+HP"], "poke": ["cr.MK", "st.MK"], "reversal_move": ["623LP"],
               "throw": ["throw"], "back_dash": ["44"] },
  "ranges": { "close": 85, "footsie": 140, "mid": 190, "far": 230 } }
```

**Vocabulary 0.1:** `projectile`, `projectile_cancel`, `poke`, `sweep`, `guard`, `back_off`, `back_dash`, `advance`,
`dash`, `throw`, `low_pressure`, `frame_trap`, `jump_approach`, `neutral_jump`, `reversal_move`, `reversal_bait`,
`anti_air`, `combo`. Scalars: `reversal_rate`, `anti_air_rate`, `range_pull`. Ranges: `close`, `footsie`, `mid`,
`far`.

An intent a character can't do (no projectile) is simply absent from the map, and the core MUST drop it rather than
substitute something else. **Built**, except `back_dash`, `anti_air` and `combo` as named intents (the brain has
the routines; the mapping is next).

### 6.3 Situations

A **situation** is a moment, visible on screen, when a player's next choice says something about them. Situations
are the profile's keys, so their definitions MUST be the same in every game. The core detects them from `me_visible`
and `me_world` alone. A game supplies nothing extra unless it has a mechanic the vocabulary names (§6.5).

| Situation | Starts when | The answer recorded | Status |
|---|---|---|---|
| `after_block` | the player's attack string ends while the opponent is guarding | `attack`, `jump`, `back`, `nothing` within 30 frames | built |
| `wakeup` | the player stands up from a knockdown | `attack`, `jump`, `nothing` within 25 frames | built |
| `jump_rate` | during neutral: both grounded, between close and far range | jumps per 10 seconds of neutral | built |
| `cornered` | the player's back is within one character width of a wall (`me_world`) | `attack`, `jump`, `back_dash`, `guard` | specified only |
| `under_pressure` | attacked within the last 40 frames at close range | `attack`, `throw`, `jump`, `guard` | partial (the hands use it; the profile doesn't record it) |
| `after_whiff` | the opponent's attack misses within reach | `punish`, `nothing` | specified only |
| `fireball_answer` | an opponent's projectile (`me_world`) is coming toward the player | `jump`, `guard`, `projectile`, `advance` | specified only |

Answer windows are in frames at 60 Hz. A game at another tick rate scales them.

### 6.4 Portable player profile

The profile is the player's, not the game's. It holds habits per situation and what worked against them, in the
shared vocabulary, so a profile written by one game is readable by the next.

```json
{ "spec": "0.2", "player": "kohl", "consent": { "given": "2026-12-25", "scope": "local" },
  "habits": {
    "after_block": { "attack": 14.2, "jump": 3.1, "back": 1.0, "nothing": 6.6 },
    "wakeup":      { "attack": 9.0, "jump": 0.7, "nothing": 2.3 },
    "jump_rate":   2.4 },
  "what_works": {
    "after_block": { "reversal_move": { "score": 3.4, "n": 8.1 }, "guard": { "score": -0.5, "n": 4.0 } } },
  "per_game": { "sfiii3": { "sets": 12, "characters": ["Ken"] } },
  "history": [ { "game": "sfiii3", "date": "2026-12-25", "bot_won": 7, "bot_lost": 3 } ] }
```

- Tallies are decayed counts. Between sessions every count is multiplied by a carry factor (0.7 today), so a habit
  has to keep showing up to stay believed, and a habit the player fixed stops steering the opponent.
- `what_works` is keyed by **intent**, never by a game's move name, so "a reversal beats their after-block mash"
  carries to a game where the reversal is a different move.
- A game MUST NOT create a profile without the player's yes, MUST show the player where it's stored, and MUST delete
  it on request. A profile MUST NOT contain inputs, logs or anything identifying beyond the name the player chose.
- Profiles are stored locally by default. Syncing them anywhere is the player's choice, made explicitly.

**Partial:** 3S writes profiles today (opt-in, local, deletable with `mystic forget`), and a bet comparing warm and cold profiles
came out partial: a small edge over whole sets, none to speak of in the first three rounds. Two gaps against this spec: profiles are Lua table files rather than this JSON, and
`what_works` is keyed by the 3S brain's option names, not intents. Both are mechanical to fix. Carrying a profile
into a second game is untested (the test is filed: habits carry across games).

### 6.5 Mechanics

Game systems beyond the shared core (parry, tag, air dash, guard crush, roman cancel) are declared once in the move
file, with how to detect them:

```json
"mechanics": { "parry": { "input": "6 tap", "visible": "anim in [0x...]", "internal": "mechanic_flags & 1" } }
```

The core learns what a mechanic does by effect (it stops a hit, it moves the character), the same way it classifies
specials. A mechanic only gets a situation in §6.3 once it means the same thing in more than one game.

---

## 7. The hands: what an integration must guarantee

- `me_hands_tick` is called before `advance_frame` for each player the core plays, and writes that player's input.
- The hands MUST receive only `me_visible` for both players and `me_world`, delayed by the reaction time (§8). They MUST NOT
  receive `me_internal`, the opponent's inputs, the game's RNG or memory. (The adapter reads memory, or the game's own
  structs, to fill `me_visible` and `me_world`; that's the eyes' job and stops at the boundary.)
- The hands' own body MAY be current (a person knows what their own character is doing). Only the opponent is
  delayed.
- Difficulty is expressed as reaction time and read strength, never as input reading.

### 7.1 Rollback

In a rollback game the simulation re-runs frames, and the hands are part of the simulation: their input on a
re-simulated frame must be the input they'd have given. So the core's state is part of the game's state.

- When the game saves a frame for rollback it MUST also call `me_state_save`, and `me_state_load` when it rolls
  back. The core's state holds everything that changes a decision: the routine in progress, the delayed perception
  queue, the read's tallies, the what-works scores, and the dice.
- Given the same core state and the same `me_visible`/`me_world` frames, `me_hands_tick` MUST produce the same input.
  The hands' dice are their own seeded generator, never the game's RNG or a clock.
- The profile (§6.4) changes only from confirmed frames: a tally that a rollback undoes is undone with it, and
  `me_profile_save` writes the state as of the last `me_confirm`.
- A remote opponent's hands, if any, run on one machine only (the one that owns that player slot) and travel as
  inputs, like a human's.

---

## 8. Perception and fairness

### 8.1 Reaction time

The reaction delay defaults to **15 frames** (250 ms at 60 Hz). FightingICE uses the same number for the same
reason, and research on human-delayed Melee agents found performance falls sharply with it.

The core enforces the boundary by construction: the hands run in a sandbox with no handle on the game, and the eyes
hand them a queue of past `me_visible` and `me_world` frames. **The delay audit** proves it from a recorded session: replay the
log through the hands, scramble everything the opponent did in the last 15 frames before each decision, and require
every output to come out identical. A control scrambles frames old enough to be seen and requires decisions to
change. A cheating build (one that claims 15 frames but sees sooner) MUST fail. **Built**: on a real 9,141-frame
session, 0 of 94 decisions changed with the last 15 frames scrambled, and all three simulated cheaters were caught.

### 8.2 Precision: what counts as visible

A delay alone isn't enough: exact numbers can carry more than a person can see. So the eyes coarsen what they pass on.

- **Positions** reach the hands rounded to a quantum, default 1/16 of a character width (`scale_unit / 16`). A person
  can judge spacing well, but not to the pixel.
- **Animation ids are visual.** Two animations that look the same on screen MUST share an id, so the id can't reveal
  what a person couldn't tell apart (a feint and the real move, before they diverge on screen). Where they diverge,
  the id changes on the first frame they look different.
- **Hidden values are never visible:** stun, guard meters, the game's RNG, frame counters and cooldowns, unless the
  game draws them on screen, in which case they're visible exactly as drawn (a bar's fill, not the integer behind it).
- **Life and meter** reach the hands as fractions of a bar, rounded to 1/64.
- Conformance (§10) includes a precision check: raw game states whose visible values quantize to the same numbers
  MUST produce the same decisions. (Crossing a rounding boundary may legitimately change a decision, so the test
  never perturbs across one.)

---

## 9. Online play, consent and conduct

1. **Hands play offline, or online only against people who chose to play a bot.** A game MUST label the opponent as
   a bot everywhere it appears: lobby, match, results. There is no hook to drive a player's own account.
2. **Never in ranked play or human tournaments.** A bot ladder or a waiting room ("play the bot while matchmaking
   keeps searching, drop out when a match is found") is fine and encouraged, as long as no human ranking points move.
   A bot never enters a bracket meant for people, labelled or not.
3. **Bot formats are a different thing, and welcome.** Sanctioned human-vs-AI exhibitions and AI-vs-AI competitions
   are a natural next step once the rules are trustworthy, and they're why fairness is specified as tests instead of
   promises. Such a format MUST be announced as one, keep its own results apart from human rankings, and admit only
   entrants that pass the level-3 conformance tests (§10) at the format's declared reaction time and precision. How
   those formats run is out of scope for this draft.
4. **Logs are rollback-safe.** In netplay only frames passed to `me_confirm` are written.
5. **Profiles only on a yes.** Online opponents MAY be logged for the player's own review and MUST NOT be profiled
   unless they opted in.
6. **Exhibitions are for fun.** No money matches.

---

## 10. Conformance

An implementation conforms at a level when it passes that level's tests. The tests ship with the core.

| Test | Level | Passes when |
|---|---|---|
| Determinism | 2 | save, advance 600 frames with recorded inputs, load, replay: every `me_visible`, `me_world` and `me_internal` field matches frame for frame |
| Known move | 2 | the lab measures one move whose data the developer states (a jab) exactly |
| Published audit | 2 | if the game publishes move data, the lab agrees within 1 frame on 90% of normals |
| Perception boundary | 3 | the hands' sandbox receives only `me_visible` and `me_world` fields, delayed and quantized |
| Delay audit | 3 | §8.1, on a recorded human session |
| Precision | 3 | §8.2: raw states that quantize to identical visible values produce identical decisions |
| Rollback | 3 | save core + game state, run 120 frames, load both, re-run: identical inputs from the hands |
| ABI sizes | 1 | a core built against an older `size` reads a newer game's structs, and the reverse, without error |
| Situation detectors | 4 | on a labelled recording, each §6.3 situation is detected within 2 frames of the label |
| Profile round trip | 4 | save, load, save gives identical JSON; `forget` leaves no file |

---

## 11. Community adapters (shipped games)

For emulated games, the emulator already provides save, load, advance and input, so levels 2 and 3 come free. The
per-game part is where the visible facts live in memory, contributed as a data file (format and the 3S example in
[adapter-spec.md](adapter-spec.md#community-adapters-a-memory-map-not-code)). Menus are learned by exploration:
the scanner maps a game's screens from cold boot with savestates, and a small local model labels them, so getting
from boot to a match needs no per-game code (being tested). Contributions never include ROMs or game files.

---

## 12. Reference implementation status

| Piece | 3rd Strike (FBNeo Lua) | Melty Blood (CCCaster) |
|---|---|---|
| Level 1 watch | built | built |
| Level 2 lab | built: normals for all 19 characters, specials by effect, combos (Ken) | savestates exist; lab not ported |
| Level 3 hands | built: the read, what-works learning, styles, the delay audit | not started |
| Level 4 profiles | partial: opt-in profiles carried between sets; not yet this JSON, not intent-keyed | not started |
| Menu scanning | in test | not started |

---

## 13. Open questions

- **3D games.** Distance needs a 2D projection (the line between the players) and sidestep becomes a situation
  answer. Not designed yet.
- **Tag and assist games.** One `me_visible` per character on screen, or per team? Leaning per character, with a
  team id.
- **Profile identity across games.** A name the player chooses is enough locally. Anything shared needs the player
  to hold the key, not a platform.
- **Situation vocabulary governance.** Adding a situation should need evidence that it means the same thing in at
  least two games. Who decides, and how versions are numbered, is open.
- **Bot competition formats.** §9 welcomes sanctioned human-vs-AI and AI-vs-AI formats and sets the entry bar
  (level-3 conformance at a declared reaction time and precision). Who sanctions them, how entrants are verified on
  the day, and what's at stake are open.
- **Remembering opponents, and what counts as personal data.** Players remember each other's habits without asking,
  and a fading local memory of how a handle plays ("mashes on wakeup") doesn't feel like personal data. But tied to
  a persistent account it arguably is: the GDPR covers anything about a person identifiable by an online identifier,
  pseudonymous data included, and behaviour linked to a handle is close to its definition of profiling. The reference
  implementation is a household system today (one player, their own machine), which the GDPR's household exemption
  plausibly covers; that exemption narrows fast once memories are shared, published, pooled across players or kept
  by a game company. Open: whether a memory of an opponent's habits needs their yes when it stays on one player's
  machine; what a game that pools memories server-side (a population prior, §6.4) owes the players in it; how other
  jurisdictions treat it. §9.5 stays as written until this is settled, and an integration that pools or ships
  memories should get its own legal review. The community's view is being asked for (README, "An open question").
  *A proposed answer (Kohl):* make it a privacy setting owned by the person being remembered, the way platforms
  already scope profiles to friends. **Remember me: nobody** (in-match reads only), **friends** (bots of people on my
  friends list may keep my habits), **anyone**, or **ask each time** (a prompt like a friend request: "X's sparring
  bot would like to remember how you play"). The platform enforces it with the friend graph it already has; the
  memory carries the setting it was made under, and changing the setting to nobody asks every holder's bot to forget.
  A hook for it (`me_opponent_memory_scope`) would join §5.2 in a later draft.
- **Language model hooks.** The option-list rewriter and the mouth sit above this interface. Whether their inputs
  (the profile, the match so far) need a standard shape is open.

---

## 14. Versioning

**0.2** (from review): struct sizes and buffer ownership (§5.3), `me_world` with walls and projectiles so `cornered`
and `fireball_answer` are detectable (§5.1), rollback semantics for the core's own state (§7.1), visibility precision
(§8.2), and a tournament policy that separates human brackets from sanctioned bot formats (§9).
Follow-up nits from the same review: 0.2 declared the ABI baseline (§5.3), the precision test compares states that
quantize identically instead of perturbing within a rounding (§8.2), and `me_world` named wherever the hands' input is.


`ME_SPEC_VERSION` is major.minor in one 16-bit value. A minor version only adds fields and callbacks, and readers
ignore what they don't know. A major version may break. Profiles written under any 0.x version MUST stay readable
by later 0.x cores, because they belong to players, not builds.
