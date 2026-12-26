# Notes for the next writeup

Beats for the next update of first-contact.html (the public page changes only on Kohl's go). Numbers are from
receipts; keep the misses in, one line each.

## The fast lab (2026-12-26): the turning point
Kohl's question: "we have the frame data: do we actually need to run the tests in 3s?" Then: "Like, that's how
minecraft seed hunters work right?" Then: "we verify in engine." And: "this fast lab might have just unlocked our
super Saiyan."

- Before: every experiment ran inside the emulator the bot plays on, under Wine, on a virtual display, about one
  combo test a second. The full combo search was most of a day; most of the interesting questions were too slow to
  ask.
- The move: the same emulator core loaded as a library, no display, no frame limit, driven frame by frame from Python.
  Not a re-creation of the game (where seed-hunting tools re-implement world generation): the game's own code, just
  unthrottled. The fast lab searches; the real engine verifies only what it finds.
- How it reads the game without the emulator's debugger: RAM found inside the savestate by watching the frame counter
  tick once a frame; the game ROM found in the core's own memory by a fingerprint the real engine wrote. The super
  meter was found the same way, by experiment: do a special, see which byte rose; fill a bar, see which byte stepped.
- Agreement (Ken): every combo window identical frame for frame between the two engines; damage identical except
  supers (2-3 points apart). 113 of 114 verdicts on the older pair search.
- The check earned its keep: Ken's frame data came back identical on startup, active frames and reach, but every
  recovery and advantage number was one frame off. A probe of four input sequences found it: the library build of the
  emulator turns up+down (and a straight down-to-up flip) into a neutral frame (SOCD cleaning), the Fightcade build
  doesn't. One setting later, every normal matches on every measure. The same check turned up a bug in the slow lab
  instead (a blocked shoryu read +30).
- What it opens: frame data for the whole cast in minutes, pushback and hitstun, every spacing, corner vs midscreen,
  juggles, execution difficulty for sensei's lessons, and other Fightcade games behind a fingerprint and a menu route.

## The combo search grows up (same day)
- Two-move combos (688, from the lab) to chains, crouching dummies, supers and EX moves. Ken's first test:
  cr.MK xx shoryu xx super, 57 on a croucher, where the old best was 42.
- Honest framing for 3S players: these are solid, real-match combos, not exhibition material. The jaw-droppers
  (juggles, install supers, corner routes) are what the fast lab makes reachable next.

## Misses to keep in
- Bet #274 (punish table) +2.4 points, needed +8. Shoryu punishes measured at one spacing whiffed at others.
- Bet #275 (spacing) +0.9 points, 2.6% fewer hits taken (needed 10%). Bet #276 (wakeup timing) -0.7 points.
- Both labs threw away every super for a while: they gave up waiting after 40 frames, and the super flash comes first.
- The life bar was read as a signed byte from the start: 224 of 3,882 logged rounds were scored for the wrong side.

## The crusty combo video
KARNOV'S REVENGE COMBO EXHIBITION (the wrong game title is the bit), 320x240, Comic Sans, a spinning logo, every
character's NOW ENTERING card with a signature sting and an original entrance theme (ACE-Step through the house GPU
broker). Footage stays local; a YouTube upload is a later decision.
