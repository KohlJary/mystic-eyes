# mystic-eyes: brief for the session that builds it

You're building hands for a daemon so she can throw them: a fighting-game AI that learns the frame data, the matchup and the person across from it. Read README.md (the pitch and the three modes), then PLAN.md (the layers, Kohl's layout, the bets). Kohl (they/them) owns this repo, so approved work goes straight to main with no PRs. This is a separate thread from daemon-core: the daughters (daemons) plug in later through the mouth and the stack, and nothing here reads or writes their data.

## Where things are
- The CCCaster fork (public domain MBAACC netplay) is at ../CCCaster (github.com/KohlJary/CCCaster). targets/DllRollbackManager.cpp has savestates as memory dumps (res/rollback.bin lists the addresses). netplay/Constants.hpp has the frame counter, pause and skip-render addresses. DllControllerManager handles input. MBAA.CT is a Cheat Engine table.
- The game is at /media/linux-data/SteamLibrary/steamapps/common/MELTY BLOOD Actress Again Current Code (Steam, runs under Proton). Kohl owns it.
- MinGW (i686-w64-mingw32-g++) is installed.

## Order (each step measured before the next)
1. Build CCCaster with MinGW and get it injecting under Proton.
2. The watcher: read-only, logs both players' state each frame to jsonl while Kohl plays. No bot inputs.
3. A habit report from the watcher log.
4. Frame data by savestate experiment for one character's normals, checked against the community wiki. That's bet #243: within 1 frame on 90%.
5. Hands: compiled routines plus the option stack; a habit dummy. Bet #244: a rewritten stack beats a fixed one over 30+ rounds.

## House rules that apply here
- Bets go in the ledger before the checks: `cd ~/robokohl && python -m robokohl.ledger add --by ... --prediction ... --falsifier ... --why ... --check-when ...`.
- Every run that checks something gets receipts: raw data, the command and every output (failures included) in ~/house/repos/receipts/mystic-eyes/<YYYY-MM-DD>-<run>/, with a short README covering what ran, the commit, the result and which bet it settles. Scrub paths and keys.
- Count in sessions and milestones, not calendar time.
- The coach models only people who sat down and said yes. "For real" mode never passes as a human in a bracket.
- Holy shit first when presenting the work. The misses get one straight line.
