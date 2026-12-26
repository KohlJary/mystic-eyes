"""The combo book: every combo the lab proved, per character, as one offline page (the launcher opens it).

    python tools/combo_book.py            writes local/combo-book.html (and prints the path)

Data: knowledge/sfiii3/combos-ext.json (chains, supers and EX moves, crouching dummy: verified in the Fightcade
lab). Each row: the moves, the damage, the timing window of the last press, and what it needs (a crouching opponent,
meter, which super art). "Easiest for its damage": no other combo of that character does at least as much damage
with a wider window. Timing labels come from the window alone; the full difficulty score (every press's window,
motions, hit-confirm time) is still to come.
"""
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "local" / "combo-book.html"
SUPERNAME = {"qcf2+P": "super (qcf qcf+P)", "qcf2+K": "super (qcf qcf+K)", "qcb2+P": "super (qcb qcb+P)",
             "qcb2+K": "super (qcb qcb+K)"}


def names():
    out = {}
    for line in (REPO / "knowledge" / "sfiii3" / "profiles.lua").read_text().splitlines():
        m = re.match(r"\s*\[(\d+)\] = .*--\s*([A-Za-z\-\. ]+?)\s*\(", line)
        if m:
            out[int(m.group(1))] = m.group(2)
    return out


def pretty(moves):
    s = ""
    for i, m in enumerate(moves):
        label = SUPERNAME.get(m, m.replace("ex.", "EX "))
        if i:
            s += ", " if m[:3] in ("st.", "cr.") else " xx "
        s += label
    return s


def timing(w):
    return "easy" if w >= 10 else "medium" if w >= 5 else "tight" if w >= 3 else "hard"


def rows_by_chara():
    d = json.load(open(REPO / "knowledge" / "sfiii3" / "combos-ext.json"))["rows"]
    by = {}
    for r in d:
        key = (tuple(r["moves"]), r["p2"], r.get("sa"))
        by.setdefault(r["chara"], {})
        old = by[r["chara"]].get(key)
        if not old or r["dmg"] > old["dmg"]:
            by[r["chara"]][key] = r
    stand = {}                                 # pairs the lab verified against a standing dummy (combos.lua)
    for line in (REPO / "knowledge" / "sfiii3" / "combos.lua").read_text().splitlines():
        m = re.match(r"\s*\[(\d+)\] =", line)
        if m:
            stand[int(m.group(1))] = set(re.findall(r'a = "([^"]+)", b = "([^"]+)"', line))
    out = {}
    for c, rs in by.items():
        rs = sorted(rs.values(), key=lambda r: (-r["dmg"], -r["window"]))
        for r in rs:
            r["frontier"] = not any(o is not r and o["dmg"] >= r["dmg"] and o["window"] >= r["window"]
                                    and (o["dmg"], o["window"]) != (r["dmg"], r["window"]) for o in rs)
            needs = []
            if r["p2"] == "crouch":
                needs.append("nothing (damage is on a croucher)" if (r["moves"][0], r["moves"][-1]) in stand.get(c, set())
                             and r["n"] == 2 else "crouching opponent")
            if r["meter"]:
                if any(m in SUPERNAME for m in r["moves"]): needs.append(f"super art {r['sa']}, 1 stock")
                elif any(m.startswith("ex.") for m in r["moves"]): needs.append("meter (EX)")
            r["needs"] = ", ".join(needs) or "nothing"
            r["needs"] = r["needs"].replace("nothing (damage is on a croucher), ", "")
            r["text"] = pretty(r["moves"])
        out[c] = rs
    return out


CSS = """
:root{--bg:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e6e6e6;--s1:#257de0;--s2:#f47230;--card:#f6f6f6}
@media (prefers-color-scheme: dark){:root{--bg:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#2e2e2e;--s1:#338ced;
--s2:#e76624;--card:#222222}}
body{background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,sans-serif;margin:0;padding:24px;max-width:1040px}
h1{font-size:26px;margin:0 0 4px}.sub{color:var(--ink2);margin:0 0 18px}
.picks{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 18px}
.picks button,.sort button{background:var(--card);color:var(--ink);border:1px solid var(--grid);border-radius:6px;
padding:5px 10px;font:inherit;cursor:pointer}
.picks button[aria-pressed=true],.sort button[aria-pressed=true]{border-color:var(--s1);box-shadow:inset 0 0 0 1px var(--s1)}
.card{background:var(--card);border-radius:10px;padding:16px;margin:0 0 16px}
.card h2{font-size:18px;margin:0 0 2px}.card p{margin:0 0 10px;color:var(--ink2)}
svg text{fill:var(--ink2);font-size:12px}.legend{display:flex;gap:16px;color:var(--ink2);font-size:13px;margin:6px 0 0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--ink2);font-weight:600;font-size:13px}td.n{text-align:right;font-variant-numeric:tabular-nums}
tr.f td:first-child{font-weight:600}.tag{color:var(--ink2);font-size:13px}
#tip{position:fixed;pointer-events:none;background:var(--bg);color:var(--ink);border:1px solid var(--grid);
border-radius:6px;padding:6px 8px;font-size:13px;display:none;max-width:320px;box-shadow:0 2px 8px #0003}
.sort{display:flex;gap:6px;margin:0 0 8px}
"""

JS = r"""
const D = JSON.parse(document.getElementById('data').textContent);
const NAMES = D.names, ROWS = D.rows;
let cur = D.order[0], sortKey = 'dmg';
const tip = document.getElementById('tip');
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function picks(){
  document.getElementById('picks').innerHTML = D.order.map(c =>
    `<button aria-pressed="${c==cur}" onclick="show(${c})">${esc(NAMES[c]||('#'+c))} <span class="tag">${ROWS[c].length}</span></button>`).join('');
}
function chart(rs){
  const W=640,H=240,L=44,B=34,T=12,R=12;
  const xmax=Math.max(16,...rs.map(r=>r.window)), ymax=Math.max(20,...rs.map(r=>r.dmg));
  const X=w=>L+(W-L-R)*w/xmax, Y=d=>H-B-(H-B-T)*d/ymax;
  let g='';
  for(let i=0;i<=4;i++){const v=Math.round(ymax*i/4);g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${v}</text>`;}
  for(let w=0;w<=xmax;w+=4){g+=`<text x="${X(w)}" y="${H-B+16}" text-anchor="middle">${w}</text>`;}
  g+=`<text x="${(L+W-R)/2}" y="${H-4}" text-anchor="middle">timing window (frames): wider is easier</text>`;
  g+=`<text x="12" y="${(T+H-B)/2}" transform="rotate(-90 12 ${(T+H-B)/2})" text-anchor="middle">damage</text>`;
  const fr=rs.filter(r=>r.frontier).sort((a,b)=>a.window-b.window);
  if(fr.length>1) g+=`<polyline fill="none" stroke="var(--s2)" stroke-width="2" points="${fr.map(r=>X(r.window)+','+Y(r.dmg)).join(' ')}"/>`;
  rs.forEach((r,i)=>{ const f=r.frontier;
    g+=`<circle cx="${X(r.window)}" cy="${Y(r.dmg)}" r="${f?6:4.5}" fill="var(${f?'--s2':'--s1'})" stroke="var(--card)" stroke-width="2"/>`;
    g+=`<circle cx="${X(r.window)}" cy="${Y(r.dmg)}" r="12" fill="transparent" data-i="${i}" class="hit"/>`; });
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="damage against timing window">${g}</svg>
  <div class="legend"><span><i style="background:var(--s1)"></i>a combo</span><span><i style="background:var(--s2)"></i>easiest for its damage</span></div>`;
}
function table(rs){
  const s=[...rs].sort(sortKey=='dmg'?(a,b)=>b.dmg-a.dmg||b.window-a.window:(a,b)=>b.window-a.window||b.dmg-a.dmg);
  return `<div class="sort">Sort: <button aria-pressed="${sortKey=='dmg'}" onclick="sortKey='dmg';show(cur)">most damage</button>
  <button aria-pressed="${sortKey=='easy'}" onclick="sortKey='easy';show(cur)">easiest</button></div>
  <table><thead><tr><th>combo</th><th style="text-align:right">damage</th><th style="text-align:right">window</th><th>timing</th><th>needs</th></tr></thead><tbody>${
  s.map(r=>`<tr class="${r.frontier?'f':''}"><td>${esc(r.text)}</td><td class="n">${r.dmg}</td><td class="n">${r.window}f</td><td>${r.timing}</td><td class="tag">${esc(r.needs)}</td></tr>`).join('')}</tbody></table>`;
}
function show(c){
  cur=c; picks(); const rs=ROWS[c];
  const best=rs[0], easy=rs.filter(r=>r.frontier).sort((a,b)=>b.window-a.window)[0];
  document.getElementById('main').innerHTML = `<div class="card"><h2>${esc(NAMES[c]||('#'+c))}</h2>
  <p>${rs.length} combos. Most damage: ${esc(best.text)} (${best.dmg}). Easiest worth learning: ${esc(easy.text)} (${easy.dmg}, ${easy.window}-frame window).</p>
  ${chart(rs)}</div><div class="card">${table(rs)}</div>`;
  document.querySelectorAll('.hit').forEach(el=>{
    el.addEventListener('mousemove',e=>{const r=rs[+el.dataset.i];tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+10)+'px';
      tip.innerHTML=`<b>${esc(r.text)}</b><br>${r.dmg} damage, ${r.window}-frame window (${r.timing})<br><span class="tag">needs ${esc(r.needs)}</span>`;});
    el.addEventListener('mouseleave',()=>tip.style.display='none');});
}
show(cur);
"""


def page():
    rows, nm = rows_by_chara(), names()
    order = sorted(rows, key=lambda c: nm.get(c, str(c)))
    data = {"names": {c: nm.get(c, f"#{c}") for c in order}, "order": order,
            "rows": {c: [{k: r[k] for k in ("text", "dmg", "window", "needs", "frontier")} | {"timing": timing(r["window"])}
                         for r in rows[c]] for c in order}}
    total = sum(len(v) for v in rows.values())
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Combo book: Third Strike</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head><body>
<h1>Combo book: Third Strike</h1>
<p class="sub">{total} combos for {len(rows)} characters, every one proved in the game: the dummy tried to jump out from
the first hit on and couldn't, and a super counts only when it spent its stock. Tested midscreen, close; corner combos,
juggles and charge specials aren't in yet. The window is how many frames the last press has to land in.</p>
<div class="picks" id="picks"></div><div id="main"></div><div id="tip"></div>
<script type="application/json" id="data">{json.dumps(data).replace("</", "<\\/")}</script>
<script>{JS}</script></body></html>"""


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page())
    print(OUT)
