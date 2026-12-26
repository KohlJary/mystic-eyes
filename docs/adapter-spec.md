# The mystic-eyes adapter contract (draft v0)

> **Licence:** this specification is dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Implement it, copy it, fork it, no permission needed. The code that implements it is MIT (see [LICENSE](../LICENSE)).

> Superseded for integrators by [integration-spec.md](integration-spec.md) (draft 0.1). Kept as the record of how the 3S and Melty adapters map, and for the community memory-map format.

**Goal:** a fighting game hands mystic-eyes a handful of callbacks, the way it hands GGPO save, load and advance,
and gets back a frame-data lab, a sparring partner that plays like a person, and habit reports.
**If your game has rollback netcode, you already have the hard part.**

Status: a spec of what the code uses today (3S through FBNeo Lua, Melty through CCCaster). Nothing here is a C
library yet. Next step: make the 3S and Melty adapters two implementations of this contract, then port the core.

## Three levels, adopt one at a time

| Level | You get | You provide |
|---|---|---|
| 1. Watch | per-frame logs, habit reports, sensei's post-set notes | `frame`, `in_match`, `get_visible`, `get_internal`, `get_input` |
| 2. Lab | frame data measured by experiment (and a regression test for it) | level 1 + `save_state`, `load_state`, `advance_frame`, `set_input`, `attack_box_active`, move list |
| 3. Hands | a sparring partner on any player slot | level 2 (it reuses `set_input`; offline only) |

## Callbacks (C sketch)

```c
typedef struct me_visible {        /* what a person can see on screen. The ONLY thing the hands get. */
  int32_t  x, y;                   /* world units; y > 0 is airborne */
  int8_t   facing;                 /* +1 faces right, -1 faces left */
  uint32_t anim;                   /* current animation id (any stable id per animation) */
  uint8_t  airborne, knocked_down, crouching;
  uint8_t  attacking;              /* visibly in an attack animation, windup included */
  int32_t  life, life_max;
  uint32_t character;
} me_visible;

typedef struct me_internal {       /* coach and lab only; the hands never see this */
  uint8_t  attack_box_active;      /* an attack hitbox exists this frame */
  uint8_t  blocking;               /* in blockstun or block animation */
  uint32_t hits_taken;             /* monotonic counter: rises when this player is hit */
  uint8_t  hitstop;                /* frames of hit freeze remaining */
  uint8_t  actionable;             /* could start any move this frame */
  uint8_t  being_thrown, parried;  /* optional: parry is 3S-specific, others leave it 0 */
} me_internal;

typedef struct me_input {          /* absolute directions, so the log matches what the player held */
  uint8_t  up, down, left, right;
  uint16_t buttons;                /* bitmask, game-defined order, named in the move list */
} me_input;

typedef struct me_game_callbacks {
  /* level 1 */
  uint32_t (*frame)(void *ctx);                                   /* monotonic frame counter */
  int      (*in_match)(void *ctx);                                /* a round is live */
  void     (*get_visible)(void *ctx, int player, me_visible *out);
  void     (*get_internal)(void *ctx, int player, me_internal *out);
  void     (*get_input)(void *ctx, int player, me_input *out);    /* what the player held this frame */
  /* level 2, the same shape as GGPO's save/load/advance */
  int      (*save_state)(void *ctx, void **buf, size_t *len);
  int      (*load_state)(void *ctx, const void *buf, size_t len);
  void     (*free_state)(void *ctx, void *buf);
  void     (*set_input)(void *ctx, int player, const me_input *in);  /* applies to the next advance */
  void     (*advance_frame)(void *ctx);                           /* deterministic; no render needed */
} me_game_callbacks;
```

## What the library gives back

```c
me_session *me_start(const me_game_callbacks *cb, void *ctx, const me_config *cfg);
void me_watch_tick(me_session *s);                     /* once per frame: logs (level 1) */
void me_confirm(me_session *s, uint32_t frame);        /* netplay: frames up to here are final (rollback-safe logs) */
int  me_lab_measure(me_session *s, const char *move_list_json, char **frame_data_json);  /* level 2 */
void me_hands_tick(me_session *s, int player);         /* level 3: before advance, sets that player's input */
void me_end(me_session *s);
```

- **Move list** (JSON): each move's name and input (`{"name":"cr.MK","dir":"2","button":"MK"}`, motions as
  direction sequences, `{"name":"shoryu.LP","motion":["6","2","3"],"button":"LP"}`). A studio can also pass its
  own frame data here, and the lab checks it against measurement instead of measuring blind.
- **Frame data out** (JSON): startup, active, recovery, total, advantage on hit and block, in the community
  convention (startup = frames before the first active frame), plus how each number was measured.

## State is per team, not per character
A player can field more than one character (MvC2: a point character and two assists, swapping mid-combo; tag games;
IKEMEN's simul and tag modes). An adapter reports each side as a team: an ordered list of characters, which one is on
point, and per character what one-character games report (position, life, animation, attacking, airborne, down), plus
whether it's on screen as an assist. Single-character games report a team of one. The read and the counters key on the
side; move names key on the character that made the move.

## The standard move struct: published, not labbed

The lab is for games that won't tell you their numbers (older titles, emulated arcade boards). A game in active
development already has every number in its own data, so the cheapest adapter is the developer exporting it once in
one shared shape. Level 2 then becomes "provide the struct; the lab spot-checks it" instead of hours of measurement,
and the struct is what makes one character's knowledge comparable across games.

```c
typedef struct {
  const char *name;            /* community notation: "cr.MK", "shoryu.LP" */
  const char *input;           /* numpad notation: "2MK", "623LP", "[4]6LP" (charge) */
  int16_t startup, active, recovery;  /* frames; startup = frames before the first active frame */
  int16_t adv_hit, adv_block;  /* frames, at the move's first active frame */
  int16_t reach;               /* farthest hitbox edge from the character's origin, game units */
  int16_t reach_top;           /* highest hitbox edge (anti-air coverage) */
  uint16_t hits;               /* number of hits */
  uint32_t flags;              /* ME_LOW, ME_OVERHEAD, ME_THROW, ME_PROJECTILE, ME_INVULN_START, ME_AIRBORNE,
                                  ME_CANCEL_SPECIAL, ME_CANCEL_SUPER, ME_KNOCKDOWN ... */
  int16_t invuln_from, invuln_to;  /* frames, 0/0 if none */
  int16_t scale_unit;          /* game units per character width, so reach compares across games */
} me_move;
```

The same struct as JSON is what `knowledge/<game>/` holds today (from the lab) and what `me_lab_measure` returns,
so published and measured data are interchangeable, and a published file can be audited against measurement.

## Community adapters: a memory map, not code

For emulated titles the emulator already provides save, load, advance and input (levels 2-3 for free). The only
per-game part is where the visible facts live in RAM, so a contribution is a data file:

```json
{ "game": "sfiii3nr1", "emulator": "fbneo", "frame": "0x02007F00:u32",
  "in_match": "0x020154A7:u8 == 2",
  "players": { "base": ["0x02068C6C", "0x02069104"],
    "x": "+0x64:s16", "y": "+0x68:s16", "facing": "+0x0A:s8 == 1", "anim": "+0x202:u16",
    "crouching": "+0x20E:u8 == 0x20", "down": "+0x20E:u8 == 0x26", "life": "+0x9F:u8",
    "chara": "+0x3C0:u16", "attacking": "+0x428:u8 != 0", "attack_box": "+0x2C8:ptr" } }
```

A contributed map is accepted when it passes the conformance tests below, plus the delay audit
(tools/audit_delay.lua) on a recorded session. Contributions never include ROMs or game files.
Scope: offline and training mode, plus **online sets where every participant agreed**: the watcher logging a set
(read-only), or the hands playing someone who knows it's a bot. A consenting opponent may also be profiled; anyone
else is logged, never profiled. **Caveat emptor:** the platform can't see that consent. Emulated netplay
(Fightcade, CCCaster) is low-risk; a modern title's anti-cheat may flag any memory reader regardless, and that risk
is on whoever attaches it. The tooling states this before it attaches. Modern games should prefer the published
move struct and callbacks. Never: ranked play, tournaments, or opponents who don't know.

## Rules that ship with it (enforced, not documented)

1. **The hands see only `me_visible`, delayed** by a reaction time (default 15 frames). Their module gets no
   handle to the game, `me_internal` or inputs. A conformance test fails a build that leaks.
2. **Hands play offline only.** No hook exists to drive a player in netplay. It never passes as a human in a bracket.
3. **Profiles only for players who opt in.** Logs may keep everything; habit models are built only for players
   on the consent list. Netplay opponents are logged, never profiled.
4. **Logs are rollback-safe:** in netplay, only frames passed to `me_confirm` are written.

## Conformance tests (what "it works" means for an adapter)

- **Determinism:** save, advance 600 frames with recorded inputs, load, replay, and every `me_visible` and
  `me_internal` field matches frame for frame. The lab depends on this; rollback games pass it already.
- **Perception boundary:** the hands sandbox receives only `me_visible` fields.
- **Known move:** the lab measures one move whose frame data the developer states (e.g. a jab), exactly.

## How the two existing adapters map

| Callback | 3S (FBNeo Lua) | Melty (CCCaster DLL) |
|---|---|---|
| `frame` | 0x02007F00 | netplay/Constants.hpp frame counter |
| `save/load_state` | `savestate.create/save/load` | DllRollbackManager memory dumps (res/rollback.bin) |
| `advance_frame` | `emu.frameadvance` | CCCaster's frame step |
| `set_input` / `get_input` | `joypad.set` / `joypad.get` | DllControllerManager |
| `get_visible` | player struct: x +0x64, y +0x68, facing +0x0A, anim +0x202, posture +0x20E, life +0x9F, character +0x3C0, attacking +0x428 | MBAA.CT player struct |
| `attack_box_active` | box pointer +0x2C8 | hitbox table (CT) |
| `hits_taken`, `blocking`, `hitstop` | +0x33E, +0x3D3, +0x45 | CT equivalents |

A studio's adapter is simpler than either: it reads its own structs instead of an emulator's memory.
