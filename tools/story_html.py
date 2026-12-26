"""The story as a page: how the rival adapted to one player, set by set (python tools/story_html.py --player kohl).

Four charts over the sets on file: the rival's share of rounds; what it read in you after a blocked string (its
counting at the end of each set); what it answered with there (its picks); and your jump rate against the line where
it starts treating you as a jumper. Under them, each set's plans and notebook (tools/story.py). Self-contained HTML,
written to local/stories/, which git ignores: it's that person's data, shown only with their yes.
"""
import argparse
import datetime
import html
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import story  # noqa: E402

OUT = story.OUT
READ_KEYS = [("attack", "press a button"), ("throw", "throw"), ("jump", "jump"), ("nothing", "wait"), ("back", "back off")]
PICK_NAME = {"chain_low": "low chain", "guard": "block", "grab": "command grab", "crmk": "poke", "throw": "throw",
             "shoryu": "uppercut", "walk_out": "step back", "bait_dp": "bait", "clmp": "frame trap", "crmp": "frame trap"}
JUMPY = 2.0                                  # spar_ken.lua H.JUMPY


def series_vars(n):
    return [f"var(--s{i + 1})" for i in range(n)]


def stacked(sets, rows, keys, labels, title, sub, chart_id):
    """100% stacked bars, one per set. rows[i] = {key: value}."""
    W, H, L, B, T = 760, 260, 44, 46, 12
    n = len(sets)
    bw = min(44, (W - L - 20) / n * 0.62)
    step = (W - L - 20) / n
    cols = series_vars(len(keys))
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="{chart_id}-t"><title id="{chart_id}-t">{html.escape(title)}</title>']
    for p in (0, 50, 100):
        y = T + (H - T - B) * (1 - p / 100)
        out.append(f'<line class="grid" x1="{L}" x2="{W - 10}" y1="{y:.1f}" y2="{y:.1f}"/><text class="ax" x="{L - 6}" y="{y + 4:.1f}" text-anchor="end">{p}%</text>')
    for i, r in enumerate(rows):
        tot = sum(r.get(k, 0) for k in keys)
        x = L + step * i + (step - bw) / 2
        y = H - B
        tip = [f"Set {i + 1}"]
        if tot <= 0:
            out.append(f'<text class="ax" x="{x + bw / 2:.1f}" y="{H - B - 6}" text-anchor="middle">—</text>')
        else:
            segs = [(k, r.get(k, 0) / tot) for k in keys if r.get(k, 0) > 0]
            for j, (k, share) in enumerate(segs):
                h = (H - T - B) * share
                top = j == len(segs) - 1
                c = cols[keys.index(k)]
                y -= h
                gap = 2 if not top else 0
                hh = max(h - gap, 0.5)
                if top:
                    out.append(f'<path fill="{c}" d="M{x:.1f},{y + hh:.1f} V{y + 4:.1f} Q{x:.1f},{y:.1f} {x + 4:.1f},{y:.1f} H{x + bw - 4:.1f} Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + 4:.1f} V{y + hh:.1f} Z"/>')
                else:
                    out.append(f'<rect fill="{c}" x="{x:.1f}" y="{y + gap:.1f}" width="{bw:.1f}" height="{hh:.1f}"/>')
                tip.append(f"{labels[keys.index(k)]}: {share * 100:.0f}%")
        t = html.escape(" · ".join(tip))
        out.append(f'<rect class="hit" x="{L + step * i:.1f}" y="{T}" width="{step:.1f}" height="{H - T - B}" data-tip="{t}"/>')
        out.append(f'<text class="ax" x="{L + step * i + step / 2:.1f}" y="{H - B + 16}" text-anchor="middle">{i + 1}</text>')
        out.append(f'<text class="ax small" x="{L + step * i + step / 2:.1f}" y="{H - B + 30}" text-anchor="middle">{html.escape(sets[i]["you"][:6])}</text>')
    out.append("</svg>")
    legend = "".join(f'<span class="key"><i style="background:{cols[j]}"></i>{html.escape(labels[j])}</span>' for j in range(len(keys)))
    return f'<section><h2>{html.escape(title)}</h2><p class="sub">{html.escape(sub)}</p><div class="legend">{legend}</div>{"".join(out)}</section>'


def line(sets, vals, title, sub, chart_id, ymax, ref=None, ref_label="", fmt="{:.0f}%", scale=1):
    W, H, L, B, T = 760, 220, 44, 46, 14
    n = len(sets)
    step = (W - L - 20) / max(n, 1)
    xs = [L + step * i + step / 2 for i in range(n)]
    Y = lambda v: T + (H - T - B) * (1 - v / ymax)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="{chart_id}-t"><title id="{chart_id}-t">{html.escape(title)}</title>']
    for p in (0, ymax / 2, ymax):
        out.append(f'<line class="grid" x1="{L}" x2="{W - 10}" y1="{Y(p):.1f}" y2="{Y(p):.1f}"/><text class="ax" x="{L - 6}" y="{Y(p) + 4:.1f}" text-anchor="end">{fmt.format(p * scale)}</text>')
    if ref is not None:
        out.append(f'<line class="ref" x1="{L}" x2="{W - 10}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}"/><text class="ax" x="{L + 6}" y="{Y(ref) - 6:.1f}">{html.escape(ref_label)}</text>')
    pts = [(x, Y(v)) for x, v in zip(xs, vals) if v is not None]
    if pts:
        out.append('<polyline class="ln" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
    for i, (x, v) in enumerate(zip(xs, vals)):
        if v is None:
            continue
        out.append(f'<circle class="dot" cx="{x:.1f}" cy="{Y(v):.1f}" r="4.5"/>')
        tip = html.escape(f"Set {i + 1} ({sets[i]['you']} vs {sets[i]['bot']}): {fmt.format(v * scale)}")
        out.append(f'<rect class="hit" x="{x - step / 2:.1f}" y="{T}" width="{step:.1f}" height="{H - T - B}" data-tip="{tip}"/>')
    for i, x in enumerate(xs):
        out.append(f'<text class="ax" x="{x:.1f}" y="{H - B + 16}" text-anchor="middle">{i + 1}</text>')
        out.append(f'<text class="ax small" x="{x:.1f}" y="{H - B + 30}" text-anchor="middle">{html.escape(sets[i]["you"][:6])}</text>')
    out.append("</svg>")
    return f'<section><h2>{html.escape(title)}</h2><p class="sub">{html.escape(sub)}</p>{"".join(out)}</section>'


CSS = """
:root{--bg:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e6e6e6;--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;
--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;--card:#f6f6f6}
@media (prefers-color-scheme: dark){:root{--bg:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#2e2e2e;--s1:#338ced;--s2:#e76624;
--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#0aac23;--s7:#9887ef;--s8:#eb6263;--card:#222222}}
body{background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:36px 0 2px}.sub{color:var(--ink2);margin:0 0 8px}
.hero{display:flex;gap:28px;margin:18px 0 6px}.hero div{font-size:13px;color:var(--ink2)}.hero b{display:block;font-size:30px;color:var(--ink)}
svg{width:100%;height:auto;overflow:visible}.grid{stroke:var(--grid);stroke-width:1}.ax{fill:var(--ink2);font-size:11px}.small{font-size:10px}
.ref{stroke:var(--ink2);stroke-dasharray:4 4}.ln{fill:none;stroke:var(--s1);stroke-width:2}.dot{fill:var(--s1);stroke:var(--bg);stroke-width:2}
.hit{fill:transparent}.hit:hover{fill:var(--ink);fill-opacity:.05}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--ink2);margin:4px 0}.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 8px;border-radius:6px;display:none;max-width:280px}
.set{background:var(--card);border-radius:10px;padding:12px 16px;margin:10px 0}.set h3{margin:0 0 4px;font-size:15px}.set ul{margin:4px 0;padding-left:18px}
details{margin-top:28px}table{border-collapse:collapse;font-size:12px;width:100%}td,th{padding:4px 6px;border-bottom:1px solid var(--grid);text-align:left}
"""
JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('mousemove',e=>{tip.textContent=el.dataset.tip;tip.style.display='block';
  tip.style.left=Math.min(e.clientX+14,innerWidth-300)+'px';tip.style.top=(e.clientY+14)+'px'});
 el.addEventListener('mouseleave',()=>tip.style.display='none')});
"""


def page(player, since):
    hist_path = story.PLAYERS / f"{player}.reasoner-history.json"
    hist = json.loads(hist_path.read_text()) if hist_path.exists() else {}
    sets = story.sets_for(player, since)
    if not sets:
        raise SystemExit(f"no sets on file for {player}")
    S = [a for _, _, a in sets]
    share, reads, picks, jumps = [], [], [], []
    you_r = bot_r = 0
    for a in S:
        it = sum(r["bot"] == "won" for r in a["rounds"])
        yo = sum(r["bot"] == "lost" for r in a["rounds"])
        you_r, bot_r = you_r + yo, bot_r + it
        share.append(it / (it + yo) if it + yo else None)
        lr = (a.get("last_read") or {}).get("after_block") or {}
        reads.append({k: lr.get(k, 0) for k, _ in READ_KEYS})
        tr = dict((a.get("tries") or {}).get("after_block") or {})
        picks.append(tr)
        jumps.append(a.get("jump_rate"))
    # picks: the 7 most used overall keep their own colour, in a fixed order; the rest fold into Other
    tot = {}
    for p in picks:
        for k, v in p.items():
            tot[k] = tot.get(k, 0) + v
    keep = [k for k, _ in sorted(tot.items(), key=lambda kv: -kv[1])[:7]]
    prow = []
    for p in picks:
        r = {k: p.get(k, 0) for k in keep}
        other = sum(v for k, v in p.items() if k not in keep)
        if other:
            r["other"] = other
        prow.append(r)
    pkeys = keep + (["other"] if any("other" in r for r in prow) else [])
    plabels = [PICK_NAME.get(k, k) if k != "other" else "other" for k in pkeys]
    meta = [{"you": a["you"], "bot": a["bot"]} for a in S]
    first, last = share[0], share[-1]
    parts = [f"<h1>How the rival learned {html.escape(player)}</h1>",
             f'<p class="sub">{len(S)} sets, {sets[0][0]:%b %d %H:%M} to {sets[-1][1]:%H:%M}. Hover any bar or point for the numbers.</p>',
             f'<div class="hero"><div><b>{len(S)}</b>sets</div><div><b>{you_r}</b>rounds you took</div><div><b>{bot_r}</b>rounds it took</div>'
             f'<div><b>{(first or 0) * 100:.0f}% → {(last or 0) * 100:.0f}%</b>its share, first set to last</div></div>',
             line(meta, share, "Its share of the rounds, set by set", "Above the dashed line, it took more rounds than you did. The label under each set is your character.",
                  "share", 1.0, ref=0.5, ref_label="even", fmt="{:.0f}%", scale=100),
             stacked(meta, reads, [k for k, _ in READ_KEYS], [l for _, l in READ_KEYS],
                     "What it read in you after a blocked string", "Its count at the end of each set of what you did next. This is the habit its picks answer.", "reads"),
             stacked(meta, prow, pkeys, plabels, "What it answered with",
                     "What it actually picked after your blocked strings, each set. As the read sharpens, the answer narrows.", "picks"),
             line(meta, jumps, "How much you jump", f"Your jumps against its count of neutral time. Above {JUMPY:g}, it plays you as a jumper: more guarding, more anti-airs.",
                  "jumps", float(math.ceil(max([j for j in jumps if j] + [JUMPY * 1.5]))), ref=JUMPY, ref_label="jumper line", fmt="{:.1f}")]
    parts.append("<h2>Set by set</h2>")
    for k, (t0, t1, a) in enumerate(sets, 1):
        rw = sum(r["bot"] == "lost" for r in a["rounds"])
        rl = sum(r["bot"] == "won" for r in a["rounds"])
        li = [f"after a blocked string it read you as: {html.escape(story.habits(a['first_read']))} at the start, {html.escape(story.habits(a['last_read']))} by the end"]
        for i, ln, n, m in story.plans(a["path"]):
            li.append(f"plan {i}: “{html.escape(ln)}”" + (f" ({n} exchanges, mean {m:+.2f})" if n else " (no exchanges scored)"))
        nb = story.notebook_for(hist, t0, t1)
        nbh = ("<p class='sub'>its notebook:</p><ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in nb) + "</ul>") if nb else ""
        parts.append(f'<div class="set"><h3>Set {k} · {t0:%H:%M} · you {html.escape(a["you"])}, it {html.escape(a["bot"])} · rounds you {rw}, it {rl}</h3>'
                     f'<ul>{"".join(f"<li>{x}</li>" for x in li)}</ul>{nbh}</div>')
    rows = "".join(f"<tr><td>{i + 1}</td><td>{html.escape(m['you'])}</td><td>{html.escape(m['bot'])}</td><td>{'' if s is None else f'{s * 100:.0f}%'}</td>"
                   f"<td>{'' if j is None else f'{j:.2f}'}</td></tr>" for i, (m, s, j) in enumerate(zip(meta, share, jumps)))
    parts.append(f"<details><summary>Table view</summary><table><tr><th>set</th><th>you</th><th>it</th><th>its round share</th><th>jump rate</th></tr>{rows}</table></details>")
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(player)}: how the rival learned you</title><style>{CSS}</style></head><body>{''.join(parts)}<div id='tip'></div><script>{JS}</script></body></html>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", required=True)
    ap.add_argument("--since")
    ap.add_argument("--out")
    a = ap.parse_args()
    since = datetime.datetime.strptime(a.since, "%Y-%m-%d %H:%M") if a.since else None
    out = pathlib.Path(a.out) if a.out else OUT / f"{a.player}-story.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(a.player, since))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
