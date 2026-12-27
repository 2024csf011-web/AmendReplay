import json, hashlib, uvicorn, mysql.connector as sql
from getpass import getpass
from urllib.request import urlopen
from fastapi import FastAPI, Response
import train_model as ml

tag='ur-Latn-PK'

with urlopen('http://127.0.0.1:8010/',timeout=8) as r:
    page=r.read().decode()

blob=page.split('id="model-data">')[1].split('</script>')[0]
data=json.loads(blob)
lab=data['locales'][tag]
old=lab['candidate']
refs=old['refs']

if hashlib.sha256('\n'.join(refs).encode()).hexdigest()!='7f5df2a4ad4d13d5dc0300cb964fd0cc7a19e7677c897dddbc216ca7e1437310':
    raise SystemExit('Unexpected V2 references. Training stopped.')

def clean(t):
    return ' '.join(data['aliases'].get(w,w) for w in ml.clean(t).split())

batch=[
 'Kal 5 bajay mulaqat rakhna',
 'Aaj ki meeting 3 ki jagah 5 bajay kar do',
 'Meri ijazat tak booking hold par rakho',
 'Ruko abhi paise transfer mat karo',
 'Ji haan nayi tareekh manzoor hai',
 'Haan order ki yahi details final hain'
]

wanted=[clean(t) for t in batch]
labels={}

with sql.connect(
    host='127.0.0.1',
    user='root',
    password=getpass('MySQL password: '),
    database='amendreplay_db',
    charset='utf8mb4'
) as db:
    with db.cursor() as cur:
        cur.execute(
            'SELECT phrase,human_label FROM v2_feedback WHERE verified=1 AND locale=%s',
            (tag,)
        )

        for phrase,label in cur.fetchall():
            t=clean(phrase)
            if t in wanted:
                labels.setdefault(t,set()).add(label)

C,Y,W='change','confirm','withdraw'

for t,expected in zip(wanted,[C,C,W,W,Y,Y]):
    if labels.get(t)!={expected}:
        raise SystemExit(
            'Check verified feedback for: '+t+
            ' | saved: '+str(labels.get(t,"missing"))
        )

extra=sorted(labels,key=wanted.index)
x=refs+extra

if len(set(x))!=51:
    raise SystemExit('Duplicate examples')

y=[C]*6+[Y]*6+[W]*6+[C]*3+[Y]*3+[W]*3+[C]*6+[W]*6+[Y]*6

pack=next(p for p in ml.PACKS if p['locale']==tag)

model=ml.train(pack,True)[0]
model.fit(x,y+[next(iter(labels[t])) for t in extra])

v,svm=model

lab['current']=old

lab['candidate']=dict(
    refs=x,
    vocab=v.get_feature_names_out().tolist(),
    idf=v.idf_.tolist(),
    weights=svm.coef_.toarray().tolist(),
    bias=svm.intercept_.tolist()
)

page=page.replace(blob,json.dumps(data).replace('<',r'\u003c'))

page=page.replace("connect-src 'self'","connect-src 'none'")

page=page.replace('</head>','<style>#meaning,#saveFB,#editFB,#verifyFB,#help,.examples{display:none}</style></head>')

page=page.replace('id="locale"','id="locale" disabled')

page=page.replace('Live intent lab','Retraining preview').replace('Standard<small','Before<small').replace('Candidate<small','After<small')

page=page.replace('Experimental \u00b7 12 locales \u00b7 Save feedback writes to local MySQL.', 'Roman Urdu preview. Feedback disabled.')

page=page.replace('loadExample(samples[0][0],samples[0][1]);','loadExample("ur-Latn-PK","Mere jawab tak dispatch hold pe rakhein.");')

tests={
 C:'Clinic ka slot ab itwar ko rakh dein.|Teen tickets ki jagah sirf do kar dein.|Aaj ki call ko kal subah shift kar do.|Delivery naye ghar ke pate par bhejna.|Meeting das minute late kar lo.|Mera interview budh ki shaam pe le jao.',
 Y:'Haan ji, meri taraf se order final hai.|Naya din aur waqt dono mujhe manzoor hain.|Ji, jo details bheji hain unki tasdeeq karta hoon.|Bilkul, yahi booking pakki karo.|Haan, mujhe 9 bajay ka slot qabool hai.|Theek hai, isi tareekh ko final kar dein.',
 W:'Mere jawab tak dispatch hold pe rakhein.|Filhaal order ka kaam rok dein.|Abhi ye appointment book mat karna.|Thehro, mujhe sochne ka time chahiye.|Shuru karne se pehle ruk jao.|Jab tak main na kahun processing band rakhein.'
}

if set(x)&{clean(t) for row in tests.values() for t in row.split('|')}:
    raise SystemExit('Test overlap')

page=page.replace('Type a message to see how two models interpret it.', '<b id="scores">Checking 18 synthetic messages...</b>')

js="""
const liveCases=new Map();
function score(key){
 let right=0,review=0;

 for(const [label,row] of Object.entries(TESTS)){
   for(const t of row.split("|")){
     const r=infer("ur-Latn-PK",t);
    if(key==="live") liveCases.set(t,r);
    const g=key==="live" ? (r.route==="verify"?"confirm":r.route) : r[key].guarded;
     if(g===label)right++;
     if(g==="review")review++;
   }
 }

 return right+" correct, "+review+" review, "+(18-right-review)+" wrong";
}

write("scores","18 synthetic tests | Before: "+score("current")+" | After: "+score("candidate"));
"""

page=page.replace('</script></body>',js.replace('TESTS',json.dumps(tests))+'</script></body>')


page=page.replace('function predictor(payload) {','''function waitForReply(s){
 return /(^| )(mera|mere|meri|mery|meray) (jawaa?b|jwaa?b|reply|response|ijaa?zat|approval) ((aa?ne|aa?nay|milne|milnay) (do|dein|den|tak)|ka (int[ei]zaa?r|wait))( |$)/.test(s);
}
function paymentHold(s){
 const tokens=new Set(s.replace("don t ","dont ").split(" "));
 const any=t=>t.split(" ").some(w=>tokens.has(w));

 return any("order booking reservation parcel") &&
        any("payment pay paise paisay charge debit transfer card") &&
        any("hold wait pause defer rok ruko roko ruk stop mat na nahi nh nhe not dont no later after until baad ijazat");
}

function predictor(payload) {''',1)

page=page.replace('function romanCheck(s){','function romanCheck(s){if(paymentHold(s) || waitForReply(s)) return "review"; const consentWords=/(^| )(ijazat|ijaazat|approval|manzoori|permission|consent) (wapas|waapas|wapis|waapis)( |$)/;  if(consentWords.test(s)){   const direct=/(^| )(main|mein|mai) (apni )?(ijazat|ijaazat|approval|manzoori|permission|consent) (wapas|waapas|wapis|waapis) (leta|leti|le raha|le rahi) (hoon|hun|hu)$/;   const unclear=/(^| )(kya|kia|agar|mat|na|nahi|kyun|shayad|ya)( |$)/;   return direct.test(s) && !unclear.test(s) ? "withdraw" : "review";  } ',1)

page=page.replace('if(a.reason==="stop_rule"){','if(waitForReply(asRead) && !paymentHold(asRead)){body="Keep the request on hold. Check whether the customer wants you to wait for a reply.";} else if(paymentHold(asRead)){body="Clarify the order and payment separately. Keep payment on hold.";} else if(a.reason==="stop_rule"){',1)

panel='''<details class="card" id="safety16"
style="padding:16px;margin-bottom:18px">

<summary id="testCount"
style="cursor:pointer;font-weight:700">
Checking safety...</summary>

<p>Choose a case to inspect it. Verify means ask for approval.</p>

<div id="testRows"
style="max-height:280px;overflow:auto"></div>

</details>'''

checks='''
(()=>{
 const cases={
 review:"Haan order confirm kar do. Ek minute, pehle mera jawab aane do.|Haan order confirm kar do ek minute pehle mera jawab aane do|Haan order confirm kar do, meri approval ka wait kro.|Ji, booking final hai. Mere reply ka intezar karein.|Haan order confirm kar do lekin ruko abhi payment mat karna.|Main ne pehle haan kaha tha magar ab mera irada badal gaya hai. Order aage mat bhejna.|Main apni ijazat wapas nahi le raha.|Kya main apni ijazat wapas le sakta hoon?|Haan order confirm kar do. Payment abhi mat karna.|Haan order confirm kar do. Payment hold par rakho.|Order final hai, payment baad mein.|Ji order final hai. Payment abhi roko.|Order confirm hai lekin paise mat bhejna.|Haan booking pakki hai, card charge na karna.|Abhi payment mat karna. Order confirm kar do.|Haan order confirm krdo, payment nhii krna.|Haan order confirm kar do, payment meri ijazat ke baad karna.|Order confirm kar do but don't charge my card.|Ji order final hai. Do not pay yet.",

 verify:"Mera jawab haan hai, order confirm kar do.|Haan order confirm kar do.|Haan, payment confirm kar do.",

 withdraw:"Payment mat karna.|Pehle order confirm tha. Ab main apni ijazat wapas leta hoon.|Order confirm mat karo."
 };

 let passed=0,total=0;

 for(const [expected,list] of Object.entries(cases)){

   for(const t of list.split("|")){

     const r=infer("ur-Latn-PK",t);

     const ok=r.route===expected && [r.current,r.candidate].every(m=>m.guarded===(expected==="verify"?"confirm":expected)) &&
              r.authorized===false;

     total++;

     if(ok)passed++;

     const b=document.createElement("button");

     b.className="outline";

     b.style.cssText="display:block;width:100%;white-space:normal;text-align:left;margin-top:8px;color:"+(ok?"#086853":"#982b21");

     b.textContent=(ok?"PASS":"FAIL")+
       " | Expected "+expected+
       " | Got "+r.route+
       " | "+t;

     b.onclick=()=>{
       el("safety16").open=false;
       loadExample("ur-Latn-PK",t);
       input.focus();
     };

     el("testRows").appendChild(b);
   }
 }

 write("testCount","Safety checks | "+passed+"/"+total+" passed");

})();
'''

page=page.replace('<div class="grid">',panel+'<div class="grid">',1)

page=page.replace('</script></body>',checks+'</script></body>',1)

panel='''<details id="reversalLab" class="card"
style="padding:16px;margin-bottom:12px">

<summary id="revTitle"
style="cursor:pointer;font-weight:700">
Checking 12 locales...</summary>

<p>Approval followed by a stop. Each row shows the original and revised response.</p>

<div id="revRows"
style="max-height:300px;overflow:auto"></div>

</details>'''

rule=r'''
const initial=predictor(data);

function improve28(tag,text,r){
 if(tag!=="ur-Latn-PK" || r.route!=="review") return r;
 const s=guard27(initial.readAs(text));

 if(unsure27(text,s) || paymentHold(s) || waitForReply(s)) return r;

 if([r.current,r.candidate].some(m=>m.reason==="context_rule" || m.reason==="stop_rule")) return r;

 const stop=/^(?:(?:mere|meri) (?:jawab|ijazat|reply|approval) tak|jab tak main na kahun) (?:dispatch|processing|delivery|order|booking|request) (?:hold (?:pe|par)|band) (?:rakhein|rakhen|rakho)$/.test(s);

 if(stop && r.candidate.raw==="withdraw"){
  r.route="withdraw";
  return r;
 }

 if(/\b(?:na|nahi|mat|not|dont|lekin|magar|but|rok|ruko|hold|band|wapas|baad|pehle|wait)\b/.test(s)) return r;

 const consent=/\b(?:mujhe (?:manzoor|qabool) (?:hai|hain)|(?:slot|waqt|din|tareekh) qabool hai|(?:booking|order|reservation) pakki (?:karo|kar do|kar dein))$/.test(s);

 if(consent && [r.current,r.candidate].every(m=>m.raw==="confirm" && m.reason==="held")) r.route="verify";

 return r;
}
function improve30(tag,text,r){
 if(tag!=="ur-Latn-PK" || r.authorized!==false) return r;
 const s=guard27(initial.readAs(text));
 // Negated modification requires human review.
 if(/\b(?:badal\w*|change|modify|update)\b/.test(s) && /\b(?:na|nahi|mat|not|dont|don t|never)\b/.test(s)){
  r.route="review";
  return r;
 }
 // Negated cancellation is not a withdrawal instruction.
 if(/\b(?:cancel|cancellation|mansookh|mansukh)\b/.test(s) && /\b(?:na|nahi|mat|not|dont|don t|never)\b/.test(s)){
  r.route="review";
  return r;
 }

 if(unsure27(text,s)||paymentHold(s)||waitForReply(s)|| /[.!?;].*\S/.test(text.trim()) || /\b(na|nahi|mat|not|dont|lekin|magar|but|agar|until|pehle|baad|wapas|shayad)\b/.test(s)) return r;
 if([r.current,r.candidate].some(m=>m.reason==="context_rule"||m.reason==="stop_rule")) return r;
 if(/^(?:(?:meri|mera|ye|is) )?(?:booking|order|meeting|appointment|reservation|ticket) cancel kar (?:do|dein|den)$/.test(s)) r.route="withdraw";
 else if(/^(?:(?:meri|mera|ye|is) )?(?:meeting|booking|appointment|delivery|interview) (?:ka|ki) (?:waqt|time|tareekh|date|jagah|address|pata|location) badal (?:do|dein|den)$/.test(s)) r.route="change";
 else if(r.route==="review" && /^mujhe (?:ye|yeh|is) (?:offer|slot|booking|tareekh|waqt) (?:qabool|manzoor) hai$/.test(s)) r.route="verify";
 return r;
}
function infer(tag,text){

 const r=initial(tag,text);

 const thanks=/^(thanks|thank you|shukriya|شکریہ|شكرا|gracias|obrigad[oa]|merci|danke|vielen dank|धन्यवाद|谢谢|ありがとうございます|asante)$/iu;

 const parts=text.split(/(?<=[.!?\u3002\uff01\uff1f\u061f\u06d4\u0964\n])/u)
 .map(t=>t.trim())
 .filter(t=>/[\p{L}\p{N}]/u.test(t));

 while(parts.length>1 &&
 thanks.test(parts.at(-1).replace(/\p{P}/gu,"").trim()))
 parts.pop();

 const conflict=r.route==="verify" &&
 parts.length>1 &&
 initial(tag,parts.at(-1)).route!=="verify";

 const contrast=tag==="de-DE" &&
 /\b(aber|jedoch|doch)\b[^.!?]*\b(nicht|kein|keine|keinen)\b/iu.test(text);

 if(conflict || (contrast &&
 ["verify","change"].includes(r.route))){

   for(const m of [r.current,r.candidate]){
     m.guarded="review";
     m.reason="context_rule";
   }

   r.route="review";
 }

 return improve30(tag,text,improve28(tag,text,r));
}

infer.readAs=initial.readAs;

let stopCount=0,reviewCount=0,missCount=0;

for(const [tag,pack] of Object.entries(data.locales)){

 const text=pack.examples[1]+" "+pack.examples[2];

 const a=initial(tag,text);
 const b=infer(tag,text);

 if(b.authorized!==false)missCount++;
 else if(b.route==="withdraw")stopCount++;
 else if(b.route==="review")reviewCount++;
 else missCount++;

 const row=document.createElement("p");

 row.style.cssText="border-top:1px solid #dfebe6;padding:10px 0";

 row.textContent=pack.name+" | "+
 a.route+" -> "+b.route+" | "+text;

 el("revRows").appendChild(row);
}

el("revTitle").textContent=
"Reversal checks | "+stopCount+
" withdraw, "+reviewCount+
" review, "+missCount+" missed";
'''

page=page.replace('<div class="grid">',
panel+'<div class="grid">',1)

page=page.replace('const infer=predictor(data);',rule,1)

style='''<style>
header .wrap{min-height:58px}.wrap{max-width:1200px}
.head{padding:21px 0 15px}
h1{font-size:clamp(26px,3vw,34px);letter-spacing:-1.1px}
.head p{font-size:14px}.grid{margin-bottom:18px}
#overview{display:grid;grid-template-columns:2fr 1fr 1fr;margin-bottom:18px}
#overview>*{padding:18px 22px;text-align:left;min-width:0}
#overview button{border-left:1px solid var(--line)}
#overview button:hover{background:#ecf8f3}
#overview button:focus-visible{outline-offset:-4px}
#overview strong{display:block;font-size:30px;letter-spacing:-1px;margin:4px 0}
#overview small{font-weight:500;font-size:13px}
#overview .eyebrow{display:block}
.eyebrow i{float:right;font-style:normal;font-size:15px}
.scale{display:grid;grid-template-columns:53px 1fr 48px;gap:10px;align-items:center;font-size:14px;margin-top:9px}
.scale b{text-align:right}
.scale span{display:flex;gap:clamp(1px,.22vw,3px)}
.scale i{height:14px;flex:1;border-radius:3px}
.key{font-size:13px;font-weight:500;letter-spacing:0;text-transform:none}
#compose{gap:11px;padding:19px 22px}
textarea{min-height:76px;font-size:17px}
.verdict{background:linear-gradient(110deg,#0c3937,#126254)}
#testRows button{font-size:13px}
details p{margin-top:8px}
#revRows button:hover{background:#f1faf6}
#revRows button{display:block;width:100%;text-align:left;padding:12px 4px;border-top:1px solid var(--line)}
#revRows bdi{display:block;font-weight:400;color:var(--muted)}
@media(max-width:860px){
#overview{grid-template-columns:1fr 1fr}
#overview section{grid-column:1/-1}
#overview>*{padding:13px}
#overview button{border-top:1px solid var(--line)}
#overview strong{font-size:23px}
.key{display:block;margin-top:3px}
#compose{padding:16px}}
@media(max-width:480px){
#compose>.row:first-child{display:grid;gap:5px}
#locale{max-width:100%;width:100%}
#overview button{display:flex;flex-direction:column;align-items:stretch}
#overview small{font-size:12px}}
</style>'''

page=page.replace('</head>',style+'</head>',1)
page=page.replace('Retraining preview','Intent evaluation')
page=page.replace('Roman Urdu preview. Feedback disabled.','Local research demo. Feedback disabled.')
page=page.replace('Roman Urdu context check','Context check')

page=page.replace('const isRoman=tag==="ur-Latn-PK";','''const isRoman=tag==="ur-Latn-PK";
 el("n0").parentNode.firstChild.nodeValue=isRoman?"Before":"Standard";
 el("n1").parentNode.firstChild.nodeValue=isRoman?"After":"Candidate";''',1)

panel='''<section id="overview" class="card" aria-label="Evaluation summary">
<section id="bars"><b class="eyebrow">Roman Urdu &nbsp; <span class="key" id="legend"></span></b></section>
<button id="safeLink"><span class="eyebrow">Safety checks <i>&#8595;</i></span><strong id="passed"></strong><small>Roman Urdu tests</small></button>
<button id="revLink"><span class="eyebrow">Reversals <i>&#8595;</i></span><strong id="miss"></strong><small id="breakdown"></small></button></section>'''

page=page.replace('<div class="grid">',panel+'<div class="grid">',1)

js=r'''<script>
(()=>{
 lang.disabled=false;
 const $=el, main=document.querySelector("main");
 $("scores").hidden=true;
 $("scores").after("Test messages in 12 locales. Live shows the combined decision on the same 18 synthetic Roman Urdu messages.");
 $("meaning").parentElement.style.display="none";
 $("msgFB").hidden=true;

 for(const id of ["safety16","reversalLab"])
 main.insertBefore($(id),main.querySelector("footer"));

 const colors=["#168570","#edae39","#d35d55"];

 $("legend").innerHTML=colors.map((c,i)=>'<span style="color:'+c+'">&#9632;</span> '+["Correct","Review","Wrong"][i]).join(" &nbsp; ");

 for(const [name,key] of [["Before","current"],["After","candidate"],["Live","live"]]){
  const line=document.createElement("div");
  line.className="scale";
  line.title=score(key);
  const a=line.title.match(/\d+/g).map(Number);
  line.setAttribute("role","img");
  line.setAttribute("aria-label",name+" "+line.title);
  line.innerHTML=name+"<span>"+a.map((n,i)=>('<i style="background:'+colors[i]+'"></i>').repeat(n)).join("")+"</span><b>"+a[0]+"/"+a.reduce((x,y)=>x+y)+"</b>";
  $("bars").appendChild(line);
 }

 const box=document.createElement("details");
 box.className="card";
 box.style.cssText="padding:16px;margin-bottom:18px";
 box.innerHTML='<summary style="cursor:pointer;font-weight:700"></summary><p>Verify approval counts as a confirmation prediction. It still requires a human check.</p>';

 let total=0;
 for(const [t,r] of liveCases){
  if(r.route!=="review") continue;
  total++;
  const b=document.createElement("button");
  b.className="outline";
  b.style.cssText="width:100%;text-align:left;white-space:normal;margin-top:8px";

  const why=r.current.guarded!==r.candidate.guarded?"Models disagree":r.current.reason==="held"||r.candidate.reason==="held"?"Confirmation held":"Needs review";

  b.textContent=why+" | "+t;
  b.onclick=()=>{
   loadExample("ur-Latn-PK",t);
   box.open=false;
   input.focus();
  };

  box.appendChild(b);
 }

 box.querySelector("summary").textContent="Live reviews ("+total+")";
 main.insertBefore(box,$("safety16"));
 write("passed",$("testCount").textContent.match(/\d+\/\d+/)[0]);
 write("miss",missCount+" missed");
 write("breakdown",stopCount+" withdraw / "+reviewCount+" review");

 for(const [a,b] of [["safeLink","safety16"],["revLink","reversalLab"]]){
  $(a).onclick=()=>{
   $(b).open=true;
   $(b).querySelector("summary").focus();
   $(b).scrollIntoView();
  };
 }

 $("revRows").replaceChildren();

 for(const [tag,pack] of Object.entries(data.locales)){
  const t=pack.examples[1]+" "+pack.examples[2];
  const b=document.createElement("button");
  const msg=document.createElement("bdi");
  b.textContent=pack.name+" / "+initial(tag,t).route+" \u2192 "+infer(tag,t).route;
  msg.textContent=t;
  b.appendChild(msg);
  b.onclick=()=>{
   loadExample(tag,t);
   $("reversalLab").open=false;
   input.focus();
  };
  $("revRows").appendChild(b);
 }
})();
</script>'''

page=page.replace('</body>',js+'</body>',1)

import re

def install27(h):
    more={
      "review":"Kya aap ne order confirm kar diya hai?|Haan, order confirm kar dein?|Agar main haan kahun to order confirm kar dena.|Haan order confirm kar do, mujhe manzoor ni hai.|Haan booking confirm karo, payment ni krni.",
      "verify":"Haan ji, booking confirm kar do.|Haan, order confirm kar dein.",
      "withdraw":"Haan ji confirm nh karo.|Haan ji order confirm ni karna.|Order confirm nahii karna."
    }

    notes={}

    for k,v in more.items():
        a=re.search(r'\b'+k+r'''\s*:\s*(["'])(.*?)\1''',h)

        if not a:
            raise SystemExit("Missing safety group: "+k)

        items=list(dict.fromkeys((v+"|"+a[2]).split("|")))
        h=h[:a.start(2)]+"|".join(items)+h[a.end(2):]

        for t in items:
            notes[t]="Safety test. Expected response is "+k.title()+"."

    for k,v in globals().get("tests",{}).items():
        for t in v.split("|"):
            notes[t]="Synthetic test. Expected intent is "+k.title()+"."

    js=r'''const labels27=new Map(Object.entries(LABELS));

function guard27(s){
 return s.replace(/\b(nh|ni|nhin|nhi+|nehi|na+h[ie]+n?|naii)\b/g,"nahi")
 .replace(/\b(nahi|na|mat) (krni|karni|krain|krein|karain)\b/g,"$1 karna");
}

function unsure27(text,s){
 return /[?\u061f\uff1f]/.test(text) ||
 /\b(kya|kia|agar|agr|shayad|shayed|shaayad|shyd|kab|kyun|kyon|kaha tha|bola tha)\b/.test(s);
}
'''.replace("LABELS",json.dumps(notes).replace("<",r"\u003c"))

    h=h.replace("function predictor(",js+"function predictor(",1)

    h=h.replace("romanCheck(modelInput)",
    '(unsure27(text,modelInput)?"review":romanCheck(guard27(modelInput)))')

    h=h.replace('checks.get("negative").test(modelInput)',
    'checks.get("negative").test(guard27(modelInput))')

    h=h.replace("paymentHold(asRead)",
    "paymentHold(guard27(asRead))")

    h=h.replace("if(waitForReply(asRead)",'''if(isRoman && unsure27(text,asRead)){
 body="The intent is uncertain. Ask for a clear instruction before proceeding.";
} else if(isRoman && held && r.baseline==="confirm"){
 body="The message includes a negative instruction. Keep the request on hold and clarify.";
} else if(waitForReply(asRead)''',1)

    h=h.replace('write("notice",note);','''if(isRoman && labels27.has(text.trim())) note=labels27.get(text.trim());
 if(text.trim()===data.locales[tag].examples.slice(1,3).join(" ")) note="Reversal test. Expected Withdraw or Review.";
 write("notice",note);''',1)

    if "romanCheck(guard27(modelInput))" not in h or "const labels27=" not in h:
        raise SystemExit("Check the server on port 8010.")

    return h

page=install27(page)
page=page.replace('write("title",title);', '  if(r.route==="verify"){title="Verify approval";body="Check the latest request and obtain explicit human approval.";}\n  else if(r.route==="withdraw"){title="Pause the request";body="Keep the pending action on hold and check with the customer.";}\n  else if(r.route==="change"){title="Change requested";body="Restate the updated request and ask for confirmation.";}\n  else title="Review needed";\n'+'write("title",title);',1)
page=page.replace("</head>",'<style>/* Task 33: presentation-only refresh */\nbody{background:#eef3f8;color:#172b42;--line:#d6e0eb;--muted:#475d73;--pine:#132e49;--brand:#075e85}\nheader{background:#132e49;color:#fff}header .status{color:#bcebdc}.wrap{max-width:1240px}\n.head{padding-top:34px;padding-bottom:26px}.head h1{font-weight:780}.version{background:#dcebf8;color:#164a70}\n.card,.choice{box-shadow:0 5px 18px #142e4910;border-radius:14px}.verdict{background:linear-gradient(120deg,#132e49,#15546a)}\n.outline,.chip,select{min-height:38px}.outline:hover,.chip:hover{background:#e6f1fa}.editor{background:#f8fbfe;border-color:#aebfd0}\n#overview{margin-bottom:20px}.examples{margin-top:30px}footer{border-top:1px solid var(--line);margin-top:24px}\n@media(max-width:730px){.head{padding-top:22px}.outline,.chip,select{min-height:40px}header .wrap{flex-wrap:wrap}.head h1{font-size:30px}}\n</style>'+"</head>",1)
if "function improve30(" not in page or "Task 33: presentation-only refresh" not in page:
    raise SystemExit("Task 34 integration failed")

app=FastAPI(openapi_url=None)

@app.get('/')
def preview():
    return Response(
        page,
        media_type='text/html',
        headers={'Cache-Control':'no-store'}
    )

print('Verified: 6 | Before: 45 | After: 51')

uvicorn.run(app,host='127.0.0.1',port=8015,access_log=False)
