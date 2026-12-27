"""Run the multilingual offline experiment or inspect one JSON trace."""
import argparse, json, csv, unicodedata
from collections import Counter
from datetime import timedelta, timezone
from pathlib import Path
from audit import audit, instant
from report import make_report

BASE = Path(__file__).resolve().parent
FIELDS = 'locale name country offset quantity reschedule cancel yes1 yes2 no1 no2 change1 change2 change3 confirm withdraw'.split()
PACKS = [dict(zip(FIELDS,row,strict=True)) for row in json.loads((BASE/'data/languages.json').read_text(encoding='utf-8'))]

def features(text):
    s = ' '.join(unicodedata.normalize('NFKC',text).casefold().split())
    return Counter(s[i:i+size] for size in [2,3] for i in range(len(s)-size+1))

def classify(text, pack):
    """Nearest-example baseline. It has no authority to confirm an action."""
    samples = {'change':['quantity','reschedule','cancel'],'confirm':['yes1','yes2'],'withdraw':['no1','no2']}
    x=features(text)
    scores={}
    for label, examples in samples.items():
        sims=[]
        for item in examples:
            y=features(pack[item])
            norm=(sum(a*a for a in x.values())*sum(b*b for b in y.values()))**0.5
            sims.append(sum(n*y[t] for t,n in x.items())/norm if norm else 0)
        scores[label]=max(sims)
    top,runner,_=sorted(scores, key=scores.get, reverse=True)
    return top if scores[top]>=.22 and scores[top]-scores[runner]>.04 else 'review'

PATTERNS = {
 'approved': 'PASS', 'old': 'OLD_REVISION', 'unconfirmed': 'NO_CONFIRMATION',
 'repeated': 'DUPLICATE_ACTION','withdrawn':'WITHDRAWN','different':'CHANGED_DETAILS'
}
def trace(pack, workflow, pattern):
    zone=pack['offset']
    events=[]
    base=instant('2026-01-12T10:00:00'+zone)
    def add(kind, rev, payload=None, message=None):
        dt=base+timedelta(seconds=10*len(events))
        e=dict(kind=kind,revision=rev,time=dt.isoformat())
        if payload is not None: e['payload']=dict(payload)
        if message is not None: e['text']=message
        events.append(e)
    if workflow=='quantity':
        first={'action':'quantity','units':2,'target':'item-A'}
        changed=dict(first,units=1)
    else:
        first={'action':'reschedule','at':'2026-01-15T14:00:00'+zone,'target':'slot-A'}
        changed=({'action':'cancel','target':'slot-A'} if workflow=='cancel' else
                 dict(first,at='2026-01-15T15:00:00'+zone))
    add('proposal',1,first)
    add('confirm',1,first,pack['yes1'])
    add('proposal',2,changed,pack[workflow])
    if pattern!='unconfirmed': add('confirm',2,changed,pack['confirm'])
    if pattern=='withdrawn': add('withdraw',2,message=pack['withdraw'])
    actual=first if pattern=='old' else dict(changed)
    if pattern=='different': actual['target']='other-D'
    add('execute',1 if pattern=='old' else 2,actual)
    if pattern=='repeated': add('execute',2,actual)
    return events

def experiment():
    rows, results, text_rows = [], [], []
    for pack in PACKS:
        locale=pack['locale']
        for sample in ('change1','change2','change3','confirm','withdraw'):
            label=sample.rstrip('123')
            pred=classify(pack[sample],pack)
            text_rows.append(dict(locale=locale,example=pack[sample],expected=label,predicted=pred))
        for wf in ('quantity','reschedule','cancel'):
            for pattern,expected in PATTERNS.items():
                events=trace(pack,wf,pattern)
                got=','.join(audit(events))
                row=dict(locale=locale,workflow=wf,pattern=pattern,expected=expected,observed=got)
                rows.append(row)
                results.append(dict(**row,events=events))
    return rows, results, text_rows

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', type=Path,help='Audit one local JSON file containing an events list')
    parser.add_argument('--out',type=Path,default=BASE/'output')
    args=parser.parse_args()
    if args.check:
        try:
            log=json.loads(args.check.read_text(encoding='utf-8-sig'))
            outcome=audit(log['events'] if isinstance(log,dict) else log)
        except (OSError, ValueError, KeyError) as exc:
            parser.error(str(exc))
        print(', '.join(outcome))
        return 0 if outcome==['PASS'] else 1
    rows,logs,text=experiment()
    folder=args.out
    folder.mkdir(parents=True, exist_ok=True)
    for name,items in [('audits',rows),('text',text)]:
        with (folder/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=items[0].keys())
            writer.writeheader()
            writer.writerows(items)
    (folder/'replays.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in logs),encoding='utf-8')
    (folder/'report.html').write_text(make_report(PACKS,rows,text),encoding='utf-8')
    checks=sum(r['observed']==r['expected'] for r in rows)
    correct=sum(r['predicted']==r['expected'] for r in text)
    print(f'Audit rules: {checks}/{len(rows)} expected results on scripted logs.')
    print(f'Text baseline: {correct}/{len(text)} correct. Review: {sum(r["predicted"]=="review" for r in text)}.')
    print('Open',folder/'report.html')
    return int(checks!=len(rows))

if __name__=='__main__': raise SystemExit(main())
