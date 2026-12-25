"""Turn lab result files into knowledge/sfiii3/<character>-normals.json (wiki conventions, with provenance).

usage: python tools/lab_to_knowledge.py <lab-json> [<lab-json> ...]
Ken's file is hand-maintained (it carries graded results); this tool skips chara 11 unless --force.
"""
import json
import pathlib
import sys

NAMES = {1: "Alex", 2: "Ryu", 3: "Yun", 4: "Dudley", 5: "Necro", 6: "Hugo", 7: "Ibuki", 8: "Elena", 9: "Oro",
         10: "Yang", 11: "Ken", 12: "Sean", 13: "Urien", 14: "Akuma", 16: "Chun-Li", 17: "Makoto", 18: "Q",
         19: "Twelve", 20: "Remy"}
OUT = pathlib.Path(__file__).resolve().parent.parent / "knowledge" / "sfiii3"


def convert(path: str, force: bool = False) -> str | None:
    run = json.load(open(path))
    chara = run["chara"]
    if chara == 11 and not force:
        return None
    moves = {}
    for m in run["moves"]:
        if m.get("first_active") is None or m.get("total") is None:
            moves[m["move"]] = {"measured": False, "note": "no attack box seen on whiff, or no recovery found"}
            continue
        s = m["first_active"] - 1
        a = m["active"]
        entry = {"startup": s, "active": a, "recovery": m["total"] - s - a, "total": m["total"],
                 "box_frames": m["box_frames"], "adv_hit": m.get("adv_hit"),
                 "adv_block_lab": m.get("adv_block"), "close_contact_frame": m.get("contact")}
        for k in ("reach", "reach_close"):
            if k in m:
                entry[k] = m[k]
        moves[m["move"]] = entry
    name = NAMES.get(chara, f"chara-{chara}")
    doc = {
        "game": "sfiii3", "character": name, "chara_id": chara,
        "conventions": "as ken-normals.json: startup = frames before the first active frame; total = startup + active "
                       "+ recovery; standing normals measured on whiff are the FAR versions; advantage at the close gap. "
                       "reach (if present) = farthest attack-box edge from the character's x on whiff, game units.",
        "provenance": {
            "method": "games/sfiii3/lab.lua, savestate experiment, mirror match in a self-test instance",
            "run": pathlib.Path(path).name,
            "checked": "not graded: no reference data in hand (the method matched Ken's 12 normals exactly, bet #246)",
            "unverified": "everything here. adv_block_lab read +2 vs the wiki on most of Ken's moves; treat it as unverified. "
                          "Characters whose normals behave unusually (multi-part, cancels, stances) may read oddly.",
        },
        "moves": moves,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{name.lower()}-normals.json"
    out.write_text(json.dumps(doc, indent=1) + "\n")
    return str(out)


if __name__ == "__main__":
    force = "--force" in sys.argv
    for p in [a for a in sys.argv[1:] if a != "--force"]:
        r = convert(p, force)
        print(p, "->", r or "skipped")
