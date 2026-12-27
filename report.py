"""Single local report. Native HTML disclosure controls work without a server."""
from html import escape as h

STYLE="""
*{box-sizing:border-box}
body{background:#f6f7fa;color:#1c293c;margin:0;font:16px/1.55 'Segoe UI',system-ui,sans-serif}
main,header{max-width:1010px;padding:0 22px;margin:auto}
header,.between,summary,.score,.legend{display:flex;align-items:center;justify-content:space-between;gap:14px}
header{padding-block:22px}
header strong{font-size:21px;letter-spacing:-.9px}
header strong span{color:#3957cb}
small,footer{font-size:13px;color:#58677d}
.hero{background:#192747;color:white;border-radius:19px;padding:30px 32px}
.kicker{font-size:12px;letter-spacing:1.5px;font-weight:700;text-transform:uppercase;color:#9dc8ff}
h1{font-size:clamp(30px,4.8vw,46px);line-height:1.12;letter-spacing:-1.5px;margin:11px 0}
h2{font-size:23px;line-height:1.25;letter-spacing:-.5px;margin:0 0 10px}
p{margin:7px 0 12px}
.hero p{color:#d2dbed;max-width:660px;margin:0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:15px;margin:16px 0}
.card,details{background:white;border:1px solid #dbe1eb;border-radius:14px;padding:22px}
.card .kicker{color:#465575}.card p,.muted{font-size:14px;color:#53637a}.card p{margin-bottom:0}
.number{font-weight:700;font-size:34px;line-height:1.1;margin:10px 0 15px;letter-spacing:-1px}
.number span{font-size:18px;color:#5f6c81;letter-spacing:0}
.bar{display:flex;height:9px;background:#dce5ee;overflow:hidden;border-radius:5px}
.bar div{background:#158573}.bar div:nth-child(2){background:#dd982b}.bar div:last-child:not(:first-child){background:#ce4e62}
.legend{justify-content:start;gap:12px;font-size:13px;flex-wrap:wrap;margin-top:8px}
.ok{color:#086957}.miss{color:#ad2844}.review{color:#8d5405}
section{margin:25px 0 18px}
.ex{background:#e6ecff;color:#253d88;padding:18px 20px;border-radius:12px;font-size:15px}
.ex p{margin:4px 0}
details{padding:0;margin:8px 0;overflow:hidden}
summary{padding:15px 19px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary:hover{background:#f3f7fe}
summary:after{content:'+';color:#344da2;font-size:23px;line-height:1}
details[open] summary:after{content:'−'}
summary .language{flex:1;min-width:0}
.language small{display:block}.score{gap:5px;font-weight:650;font-size:14px;color:#334775}
.track{padding:0 19px 14px}
.example{display:grid;grid-template-columns:1.5fr 1fr;align-items:center;gap:10px;padding:12px 0;border-top:1px solid #e0e6ee}
.example bdi{font-size:16px;line-height:1.7;overflow-wrap:anywhere}
.example span{text-align:right;font-weight:600;font-size:14px}.example small{font-weight:400;display:block}
.workflow{display:flex;justify-content:space-between;gap:15px;padding:10px 0;border-bottom:1px solid #e0e6ee;font-size:14px}
.workflow b{text-align:right}
footer{padding:8px 0 30px}
@media(max-width:650px){main,header{padding-inline:14px}.grid{grid-template-columns:1fr;gap:10px}.hero,.card{padding:18px}header small{text-align:right;max-width:145px}.example{grid-template-columns:1fr;gap:2px}.example span{text-align:left}.example small{display:inline;margin-left:6px}.score{font-size:13px}summary{padding:12px;gap:8px}.track{padding-inline:12px}.language small{font-size:12px}.workflow{flex-direction:column;gap:1px}.workflow b{text-align:left}}
"""
def make_report(packs,rows,labels):
    correct=sum(x["expected"]==x["predicted"] for x in labels)
    reviews=sum(x["predicted"]=="review" for x in labels)
    wrong=len(labels)-correct-reviews
    passed=sum(x["expected"]==x["observed"] for x in rows)
    bars="".join(f'<div style="width:{100*n/len(labels):.5f}%"></div>' for n in [correct,reviews,wrong])
    out=[f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>AmendReplay | Multilingual action audit</title><style>{STYLE}</style></head>
<body><header><strong>Amend<span>Replay</span></strong><small>Offline research prototype · v0.1</small></header>
<main><div class="hero"><div class="kicker">Multilingual AI evaluation</div>
<h1>Did the order match the final request?</h1>
<p>Replay order changes, appointment updates and cancellations across {len(packs)} language settings. All examples are fictional. No live orders are sent.</p></div>
<div class="grid">
<div class="card"><div class="kicker">Scripted action checks</div><div class="number">{passed} <span>/ {len(rows)} expected outcomes</span></div>
<div class="bar"><div style="width:{100*passed/len(rows)}%"></div></div><p>Each scenario supplies a labelled action and approval history. A correctly flagged error counts as a matching result.</p></div>
<div class="card"><div class="kicker">Text classification</div><div class="number">{correct} <span>/ {len(labels)} phrases matched</span></div>
<div class="bar">{bars}</div><div class="legend"><b class="ok">{correct} matched</b><b class="review">{reviews} for review</b><b class="miss">{wrong} wrong</b></div>
<p>This simple text model has no permission to execute actions.</p></div></div>
<div class="ex"><b>Try the order correction case</b><p>“Do nahi sirf aik bhejna.”</p>
The customer wants one item. When the log contains a new confirmation for one but records a shipment for two under the previous approval, the audit flags the old revision.</div>
<section><h2>Inspect the text results</h2>
<p class="muted">Open a language to compare five example phrases with the predicted intent. “Change” includes a request to cancel an existing booking. “Withdraw” means stopping a pending action.</p>"""]
    for pack in packs:
        loc=pack["locale"]
        items=[x for x in labels if x["locale"]==loc]
        n=sum(r['predicted']==r['expected'] for r in items)
        out.append(f"""<details{' open' if loc=='ur-Latn-PK' else ''}><summary><span class="language"><bdi lang="{h(loc)}" dir="auto"><b>{h(pack['name'])}</b></bdi>
<small>{h(pack['country'])} · {h(loc)} · UTC{h(pack['offset'])}</small></span><span class="score">{n}/{len(items)} matched</span></summary><div class="track">""")
        for item in items:
            expected,pred = item["expected"],item["predicted"]
            css='ok' if pred==expected else 'review' if pred=='review' else 'miss'
            out.append(f'<div class="example"><bdi lang="{h(loc)}" dir="auto">{h(item["example"])}</bdi><span class="{css}">{h(pred.title())}<small>Expected {h(expected)}</small></span></div>')
        out.append('</div></details>')
    out.append('</section><section class="card"><h2>Audit outcomes</h2><p class="muted">Each pattern runs once per language setting and workflow. Only the supplied action history determines the decision.</p>')
    reasons={'PASS':'Matches the current approval','OLD_REVISION':'Used a superseded approval','NO_CONFIRMATION':'No approval for this update','DUPLICATE_ACTION':'Action attempted twice','WITHDRAWN':'Permission withdrawn','CHANGED_DETAILS':'Different item or booking'}
    for key,title in reasons.items():
        count=sum(x["observed"]==key for x in rows)
        out.append(f'<div class="workflow"><span>{title}</span><b>{count} cases</b></div>')
    out.append("""</section><footer>AmendReplay · Amanullah Mukhtiar<br>These small examples were written for testing. They do not measure voice recognition, market readiness or accuracy on customer calls. Each time offset belongs to a sample, not an entire country.</footer></main></body></html>""")
    return ''.join(out)
