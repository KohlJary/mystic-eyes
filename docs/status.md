# Status (2026-12-24)

**Done:** step 1 (CCCaster builds with MinGW 15 and injects) and step 2 (the read-only watcher logs both players per frame).
Receipts: receipts/mystic-eyes/2026-12-24-m1-build and 2026-12-24-m2-watcher.

**How it runs:** MBAACC *Community Edition* (Rev.1.4.0) at ~/Downloads/MBAACC, under plain Wine with Proton 10.0's DXVK d3d9.dll.
`scripts/mbaacc.sh install | run | menu | logs`. Our build is mystic.v3.0.exe + mystic/ next to CE's own cccaster/.
Watch logs go to ~/Downloads/MBAACC/mystic/watch/. Kohl's RAP.4 is mapped (mystic/Generic X-Box pad.mappings).

**Gotchas:**
- Work in ~/src only. ~/house/repos is a mirror that hard-resets every 15 min (house-repos.timer).
- Steam's MBAA.exe is a different build (VC2013, 2017); none of CCCaster's addresses match. Mapping it is follow-on (Kohl: MVP first).
- CCCaster's F4 overlay can't draw under Wine; map controllers in the console menu (`mbaacc.sh menu` -> 5).
- The first DXVK launch presented at 0.6 fps while logic ran at 60, and it didn't recur. The frame probe in dll.log shows CCCaster at ~3.8 ms/frame.

**Waiting on Kohl:** a real set (Versus vs CPU or a person) for the habit report (step 3).

**Next, ours:** a determinism byte-compare (save, replay 600 frames, compare), RNG state in the per-round header,
input-frame alignment, then the habit report.
