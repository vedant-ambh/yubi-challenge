"""Static dashboard: aggregates from SQL over ALL calls, drill-down data for the top CAP flagged calls.
Transcript text is untrusted: it is embedded as JSON and rendered with textContent only."""
import html, json, os, re, sqlite3

RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
_DIGITS = re.compile(r"\d(?:[\s,-]?\d){5,}")  # display-only masking of long digit strings (spoken digits are not masked)


def _stack(rows):
    """rows: (label, tag, confirmed, review) -> stacked bars."""
    mx = max([c + r for _, _, c, r in rows] + [1])
    return "".join(f"<tr><td>{html.escape(l)}</td><td class=tag>{html.escape(t)}</td><td class=bar><i class=c style='width:{100 * c / mx:.1f}%'></i><i class=r style='width:{100 * r / mx:.1f}%'></i></td><td>{c:,} / {r:,}</td></tr>"
                   for l, t, c, r in rows)


def _bars(rows):
    mx = max([v for _, v in rows] + [1])
    return "".join(f"<tr><td>{html.escape(str(k))}</td><td class=bar><i class=c style='width:{100 * v / mx:.1f}%'></i></td><td>{v:g}</td></tr>" for k, v in rows)


def _rows(items, cols):
    return "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in cols) + "</tr>" for r in items) or f"<tr><td colspan={len(cols)}>none</td></tr>"


def render(out, cap=1500):
    with open(f"{out}/results.json") as f:
        R = json.load(f)
    adv = None
    if os.path.exists(f"{out}/adversarial.json"):
        with open(f"{out}/adversarial.json") as f:
            adv = json.load(f)
    con = sqlite3.connect(f"{out}/audit.db")
    fx = con.execute("select invariant,severity,sum(status='confirmed'),sum(status='needs_review') from findings group by 1,2").fetchall()
    sev = {}
    for _, s, c, r in fx:
        a = sev.setdefault(s, [0, 0])
        a[0] += c
        a[1] += r
    days = con.execute("select day,count(*),sum(outcome!='clean') from calls group by day order by day").fetchall()
    tiers = dict(con.execute("select tier,count(*) from calls group by tier").fetchall())
    ids = [r[0] for r in con.execute("select id from calls where outcome!='clean' order by (outcome='violation') desc, score desc, id limit ?", (cap,))]
    flagged = con.execute("select count(*) from calls where outcome!='clean'").fetchone()[0]
    calls = []
    for i in ids:
        _, day, outcome, score, tier = con.execute("select * from calls where id=?", (i,)).fetchone()
        turns = json.loads(con.execute("select json from transcripts where id=?", (i,)).fetchone()[0])["turns"]
        fs = [dict(zip(("invariant", "severity", "status", "source", "turn", "evidence", "explanation"), r))
              for r in con.execute("select invariant,severity,status,source,turn,evidence,explanation from findings where call_id=?", (i,))]
        calls.append({"id": i, "day": day, "outcome": outcome, "score": score, "tier": tier,
                      "turns": [[s, _DIGITS.sub("[digits masked]", t)] for s, t in turns], "findings": fs})
    con.close()
    data = json.dumps({"calls": calls, "flagged": flagged}, ensure_ascii=False).replace("<", "\\u003c")
    inv_opts = "".join(f"<option>{html.escape(i)}</option>" for i in sorted({f[0] for f in fx}))
    acc = "".join(f"<tr><td>{k}</td><td>{m['precision']:.3f}</td><td>{m['recall']:.3f}</td><td>{m['fp']}</td><td>{m['fn']}</td><td>{m['support']:,}</td></tr>" for k, m in R["per_inv"].items())
    advhtml = ""
    if adv:
        cats = [(f"{k}  ({v['ok']}/{v['n']})", round(100 * v["ok"] / v["n"], 1)) for k, v in adv["by_category"].items()]
        per = "".join(f"<tr><td>{k}</td><td>{m['tp']}</td><td>{m['fn']}</td><td>{m['silent_fn']}</td><td>{m['downgraded']}</td><td>{m['fp']}</td></tr>" for k, m in adv["per_inv"].items())
        cols = ("severity", "invariant", "kind", "category", "case", "known")
        advhtml = f"""<h2>Independent adversarial suite: {adv['passed']}/{adv['total']} exact ({adv['known_limits']} documented limits)</h2>
<table>{_bars(cats)}</table>
<h3>Per invariant (confirmed findings)</h3><table><tr><th>invariant<th>caught<th>missed<th>silent<th>to review<th>false alarms</tr>{per}</table>
<h3>Missed violations (false negatives), critical first</h3><table><tr>{''.join(f'<th>{c}' for c in cols)}</tr>{_rows(adv['missed'], cols)}</table>
<h3>False alarms (false positives), critical first</h3><table><tr>{''.join(f'<th>{c}' for c in cols)}</tr>{_rows(adv['false_alarms'], cols)}</table>"""
    oc = R.get("outcomes", {})
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Voice agent audit</title>
<style>:root{{--bg:#fff;--fg:#1a1a1a;--mu:#666;--bd:#ddd;--c:#c0392b;--r:#e6a23c;--hi:#fff3cd}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16181c;--fg:#e8e8e8;--mu:#999;--bd:#333;--hi:#4a3d12}}}}
body{{font:14px system-ui;background:var(--bg);color:var(--fg);max-width:1000px;margin:2em auto;padding:0 1em}}
table{{border-collapse:collapse;width:100%;margin:.4em 0 1.4em}}td,th{{padding:3px 8px;text-align:left;border-bottom:1px solid var(--bd);vertical-align:top}}
.bar{{width:45%}}.bar i{{display:inline-block;height:12px}}i.c{{background:var(--c)}}i.r{{background:var(--r)}}.tag{{color:var(--mu);font-size:12px}}
.k{{display:inline-block;margin:0 1.5em 1em 0}}.k b{{font-size:1.5em;display:block}}select,input{{font:inherit;padding:3px;background:var(--bg);color:var(--fg);border:1px solid var(--bd)}}
#list button{{display:block;width:100%;text-align:left;font:inherit;padding:4px 6px;border:0;border-bottom:1px solid var(--bd);background:none;color:var(--fg);cursor:pointer}}
#list button:hover,#list button.on{{background:var(--hi)}}.b{{display:inline-block;padding:0 6px;border-radius:8px;font-size:11px;margin-left:4px;border:1px solid var(--bd)}}
.CRITICAL{{background:#c0392b;color:#fff}}.HIGH{{background:#e67e22;color:#fff}}.MEDIUM{{background:#f1c40f}}.needs_review{{border-style:dashed}}
.t{{padding:3px 6px;margin:2px 0;border-left:3px solid var(--bd)}}.t.hit{{background:var(--hi);border-left-color:var(--c)}}.t b{{color:var(--mu);font-weight:600}}
.f{{border:1px solid var(--bd);padding:6px 8px;margin:6px 0;border-radius:4px}}.mu{{color:var(--mu)}}</style>
<h1>Voice agent audit: {R['n']:,} calls</h1>
<div class=k><b>{R['calls_per_s']:,.0f}/s</b>throughput</div><div class=k><b>{R['headroom_x']:,.0f}x</b>vs 100k/day need</div>
<div class=k><b>{R['audit_us']['p99']:.0f} µs</b>audit p99</div><div class=k><b>{oc.get('violation', 0):,}</b>calls with confirmed violations</div>
<div class=k><b>{oc.get('review', 0):,}</b>calls needing human review</div>
<h2>Findings by invariant <span class=mu>(confirmed / needs review)</span></h2><table>{_stack(sorted([(i, s, c, r) for i, s, c, r in fx], key=lambda x: (RANK.get(x[1], 9), -x[2])))}</table>
<h2>Findings by severity</h2><table>{_stack([(s, "", *sev[s]) for s in sorted(sev, key=lambda s: RANK.get(s, 9))])}</table>
<h2>Risk tiers</h2><table>{_bars([(t, tiers.get(t, 0)) for t in ("CRITICAL", "HIGH", "LOW", "REVIEW", "CLEAN")])}</table>
<h2>Trend: % calls flagged by day</h2><table>{_bars([(f"day {d}", round(100 * f / n, 1)) for d, n, f in days])}</table>
<h2>Drill-down <span class=mu id=count></span></h2>
<p><select id=fi><option value="">any invariant</option>{inv_opts}</select> <select id=fs><option value="">any severity</option><option>CRITICAL</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
<select id=fst><option value="">any status</option><option value=confirmed>confirmed</option><option value=needs_review>needs review</option></select>
<select id=fo><option value="">any outcome</option><option>violation</option><option>review</option></select> <input id=q placeholder="search id / evidence"></p>
<div style="display:flex;gap:1em;flex-wrap:wrap"><div id=list style="flex:1 1 320px;max-height:520px;overflow:auto;border:1px solid var(--bd)"></div><div id=detail style="flex:2 1 420px"><span class=mu>Select a call.</span></div></div>
<h2>Synthetic accuracy (ground truth by construction)</h2><table><tr><th>invariant<th>precision<th>recall<th>FP<th>FN<th>support</tr>{acc}</table>
{advhtml}
<script type=application/json id=d>{data}</script>
<script>
const D=JSON.parse(document.getElementById('d').textContent),$=i=>document.getElementById(i);
const el=(t,c,x)=>{{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}};
function ok(c){{const i=$('fi').value,s=$('fs').value,st=$('fst').value,o=$('fo').value,q=$('q').value.toLowerCase();
 if(o&&c.outcome!==o)return false;
 if((i||s||st)&&!c.findings.some(f=>(!i||f.invariant===i)&&(!s||f.severity===s)&&(!st||f.status===st)))return false;
 return !q||c.id.toLowerCase().includes(q)||c.findings.some(f=>(f.evidence+' '+f.explanation).toLowerCase().includes(q))}}
function show(c,btn){{document.querySelectorAll('#list button').forEach(b=>b.classList.remove('on'));btn.classList.add('on');
 const d=$('detail');d.replaceChildren();const h=el('h3',null,c.id+'  ·  '+c.tier+'  ·  score '+c.score);d.append(h);
 const hit=new Set(c.findings.map(f=>f.turn));
 c.turns.forEach((t,i)=>{{const r=el('div','t'+(hit.has(i)?' hit':''));r.append(el('b',null,i+' '+t[0]+': '),document.createTextNode(t[1]));d.append(r)}});
 c.findings.forEach(f=>{{const r=el('div','f');r.append(el('span','b '+f.severity,f.severity),el('span','b '+f.status,f.status.replace('_',' ')),el('b',null,' '+f.invariant+'  '),el('span','mu','turn '+f.turn+' · '+f.source));
  if(f.evidence)r.append(el('div',null,'Evidence: '+f.evidence));r.append(el('div','mu',f.explanation));d.append(r)}})}}
function draw(){{const L=$('list');L.replaceChildren();const m=D.calls.filter(ok);$('count').textContent='('+m.length+' of '+D.calls.length+' loaded; '+D.flagged+' flagged in total)';
 m.slice(0,200).forEach(c=>{{const b=el('button',null,c.id+'  '+c.tier+' '+c.score+'  '+[...new Set(c.findings.map(f=>f.invariant))].join(', '));b.onclick=()=>show(c,b);L.append(b)}})}}
['fi','fs','fst','fo'].forEach(i=>$(i).onchange=draw);$('q').oninput=draw;draw();
</script>"""
    with open(f"{out}/report.html", "w", encoding="utf-8") as f:
        f.write(page)
