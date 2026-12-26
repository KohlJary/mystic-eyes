# The game scanner: everything "learn a new game" has to do

The goal: point it at a game it has never seen, and it comes back with a playable pack (an adapter, a move table,
frame data, combos, character profiles) without anyone typing knowledge in. One command runs every stage in order;
each stage checks its own result before the next one starts. Headless by default (private display, private wine
prefix, parallel where it can be); **watch mode** runs the same stages on a visible window with the current task on
screen ("lab: Ibuki j.HK, run 3 of 5") and a progress page in the launcher.

Status: **built** (works on 3S, measured), **partial** (exists, not general or not passing yet), **not started**.

## 1. Get to a fight
| Stage | What it does | Status |
|---|---|---|
| Boot | Start the game, wait out boot and attract screens | built (menuscan's wait edge) |
| Menu map | Savestate best-first search over inputs; screen signatures tell screens apart; a local vision model labels them | partial: dev scans reach character select and the fight in 3S and Genesis TMNT; bets #258 and #260 missed |
| Route | The shortest input route from cold boot to "round in progress", replayed and judged | partial: replayer built, scored route run pending |
| Pause / options | Find the pause menu, training mode if any, and the settings that matter (timer, difficulty) | not started |

## 2. Find the game's state (the adapter)
Today the 3S addresses come from community tables. The scanner should find them by controlled experiments from a
savestate, the way people use Cheat Engine: change one thing on purpose, see which memory moves with it.
| Value | Experiment | Status |
|---|---|---|
| Frame counter | the value that ticks once per frame | not started |
| Positions (x, y) | walk right / left, jump: values that track | not started |
| Facing | cross over: the value that flips | not started |
| Life | take a hit: the value that drops by the damage | not started |
| Timer, round state, in-match flag | let the timer run; finish a round | partial (in-match judge found by hand for 3S) |
| Character id | select different characters | not started |
| Animation id | press each button: the value that changes per move and repeats per move | not started (3S: known address; ids proven stable, 95%) |
| Attacking, airborne, down, crouching | press, jump, get knocked down, crouch | not started |
| Hitboxes | optional, for reach and frame data | not started (3S: community mapping) |
| Inputs | which emulator buttons are which game buttons | partial (3S mapping by hand) |
Each found value gets a self-check (does it behave over a scripted test?) before the rest of the scan uses it.

## 3. The cast
| Stage | Status |
|---|---|
| Roster: every selectable character and its id | partial (3S list by hand) |
| Select each character for P1 and P2 automatically | built for 3S (spar's select) |

## 4. The lab, per character (parallel)
| Stage | Status |
|---|---|
| Jump latency, walk speed | built |
| Normals: startup, active, recovery, advantage, reach | built (Ken exact against the wiki, bet #246) |
| Command normals (forward / back + each button) | built (kit mode) |
| Jump normals | built (kit mode; neutral jump only) |
| Throws (forward, back) | built (kit mode) |
| Specials: discover motions by trying the standard inputs, keep the ones that make a new animation | built (generic motions) |
| Supers, EX, meter | not started |
| Game mechanics outside the generic model (parry, guard cancel, tag) | not started (needs a mechanics entry per game) |
| Combos: links and cancels by experiment | built for Ken (rerun pending after the search fix) |

## 5. Knowledge out
| Stage | Status |
|---|---|
| Move table: animation id to move and its traits (tools/moveids.py) | built (bet #261: 100% of named right, 71% named; rebuilt with the kit roster) |
| Character profiles for the brain (tools/profiles.py) | built |
| Check against community data where it exists | partial (Ken's normals) |
| Write the pack: pack.json, knowledge/, the adapter | partial (3S by hand) |

## 6. Make it automatic and watchable
| Piece | Status |
|---|---|
| One command that runs every stage in order, resumes where it stopped, and reports per stage | not started |
| Stop each run as soon as its job says done (no waiting out the time cap) | to do next (headless.sh) |
| Parallel runs, isolated from each other and from the player's game | built (private wine prefix per slot) |
| Watch mode: visible window, current task on screen, a progress page in the launcher | not started |
| Receipts per stage (what ran, what it found, what it checked) | partial (per bet, by hand) |

## Order of work
1. Finish 3S end to end: the scored menu route, supers and meter, the combo rerun, the pack written by the tools.
2. The state finder (section 2) on 3S, checked against the known addresses: the step that makes a second game cheap.
3. The one-command runner with watch mode.
4. A second 2D game, cold: the real test.
