# The demo cast: an IKEMEN GO build that shows the framework

A small free build of IKEMEN GO (MIT) with an original, redistributable cast covering the archetypes the framework
has to handle: shoto, grappler, zoner, rushdown, charge, and one odd mechanic (parry, stance or install). Free
first: art already under CC0/CC-BY goes in without asking; we ask creators only for the gaps. Every yes gets kept
in writing beside the credits, and every creator is credited in the build and the guide.

## What exists (research, 2026-12-26; licences to re-check on each page before use)
- **Engine and menus**: IKEMEN GO v1.0.0 has a Linux build; its default screenpack art is CC-BY 3.0 (credit its
  seven artists). Kung Fu Man and the Elecbyte stages are non-commercial only: fine for a free demo, but they'd
  tie the whole build to NC, so avoid them in the cast.
- **No ready-made open cast**: no openly licensed original MUGEN grappler, zoner or charge character turned up.
- **Puffolotti's CC0 fighter sprite sets** (OpenGameArt), drawn for MUGEN, hundreds to thousands of frames each:
  Verlaine Byron, Ava Lee, Tasen Defender, Komato Berserker, the alien ninja set, Ukall, Maeja, the Mustermann 2
  karate template. Licence and frame coverage (hitstun, block, KO) seen only in search snippets: check each page.
- **Anarchic Brawl** (codeberg, CC0 code and media, its own engine): art could be adapted.
- **Asks worth making**: Harpy Fighter (dzyntara, itch.io, 200+ frames named in numpad notation, no licence
  stated), Genre Crash (wiretg, an IKEMEN game with four original characters, no licence stated), and the original-
  character creators the MUGEN community names (Sean Altly's Snow, Thirteen and Specialist, among others).
- Avoid: art with unclear origin (one CC0-tagged set was bought on Fiverr), and anything ripped or edited from a
  commercial game.

## A first cut (to check against the pages)
| Archetype | Art base |
|---|---|
| Shoto | Mustermann 2 karate template or Verlaine Byron |
| Grappler | Komato Berserker (the big body) |
| Rushdown | the alien ninja set or Ava Lee |
| Zoner | Tasen Defender |
| Charge | Ukall or Maeja |
| Odd mechanic | Harpy Fighter if its author says yes, else a Puffolotti body |

The code (states, commands, hitboxes) is ours, written for the archetype; the art is theirs, credited.

## Where to talk to people (Kohl's to send)
1. The IKEMEN GO Discord (linked from ikemen-engine.github.io): engine people and original-cast developers.
2. Mugen Free For All (mugenguild.com): the original-character creators; asking with credit is the norm there.
3. Puffolotti on OpenGameArt: no permission needed under CC0, but a thank-you, and maybe they'd like to fill a gap.

## Whole IKEMEN games as second targets (2026-12-26)
Free IKEMEN games with original casts run natively on Linux on IKEMEN's own v0.99.0 release (the version they were
built on; v1.0.0 breaks their scripts). Local only, for building and testing the adapter and the scanner; showing
or shipping anything from them waits on their developers.
- **Zan Evolution Butouden** (zanzanryu, itch.io; pay what you want): 20 original characters. Boots (long intro).
- **Genre Crash** (wiretg, itch.io; demo 0.2): 4 original characters, 5 stages; boots to its menu. Its readme
  already says: "You're also free to use these characters in your own versions of Ikemen Go (or MUGEN 1.1), but
  please don't distribute them as your own." A credited demo seems in that spirit; ask before shipping anything.
- Skipped: CG Fighter 2 (built on someone else's IP).
The scanner test these make possible: find each game's state blind, then grade every address against the engine's
own values (the source is open, so the answer key is too).
