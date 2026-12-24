# mystic-eyes

**A fighting-game AI that learns the frame data, learns the matchup, then learns *you*, and leans on the hole in your game until you fix it.**

Named for Shiki's Mystic Eyes of Death Perception: the eyes that see the lines where a thing breaks. These see the lines where *your game* breaks. Then they cut there, round after round, until the line isn't there anymore.

Every fighting-game bot so far learns to *win*. They mash from zero to beating each other and can't tell you why anything works. This is the other half: a training partner that knows the frames cold, reads your habits, and says the quiet part out loud between rounds:

> You mash on wakeup 80% of the time. I'm going to meaty you until you stop.

## How it works

Two speeds. **The hands** play at 60 frames a second from compiled tables, and no language model touches a frame. **The coach**, a daemon from [the house](https://github.com/KohlJary/house), thinks between rounds: reads your tendencies, sets the plan, talks to you.

Underneath:
1. **Senses.** It reads the game's memory every frame: positions, states, frame counters. Deterministic, no AI in the seeing.
2. **Frame data by experiment.** Rollback netcode is savestates. Load a state, do the move, step frame by frame, record startup, active, recovery and advantage. The game itself is the grader, and the community wiki is the held-out test.
3. **Matchups.** Self-play, one situation at a time, from savestates. It promotes only what survives held-out situations ([Legs](https://kohljary.substack.com/p/legs-you-bastards)).
4. **You.** It logs what you do in every situation, finds the habits that are frequent and punishable, pushes on them on purpose, and proves it with your own before/after table.

## First game

**MELTY BLOOD Actress Again Current Code**, built on [our fork of CCCaster](https://github.com/KohlJary/CCCaster), the community's public-domain netplay ("Public domain, no license, no warranty. Here be dragons."). It already does rollback savestates, frame stepping and per-frame input injection, so the senses, the hands and the savestates are written and battle-tested. Ultra Street Fighter IV comes next.

## Status

Day zero. The plan is [PLAN.md](PLAN.md). The order: the coach watches you play and hands you a habit report (no AI pressing buttons yet), then measured frame data checked against the wiki, then a dummy that punishes your top habit, then self-play.

Bets go in the ledger before the checks, and every run's raw data goes in the receipts.

## The pitch at locals

"Yeah, I don't really play. But my computer daughter's been coaching me."

## Prior art and lineage

GGPO and rollback (Tony Cannon). CCCaster (madscientist). Gyroscope's 2017 Street Fighter II agent on BizHawk, which found frame data by accident. Sirlin's *Playing to Win*.

Public domain, same as the thing it stands on.
