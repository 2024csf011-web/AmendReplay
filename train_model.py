"""AmendReplay • Step 3. Offline, advisory intent classification.

Put this file beside run.py, then run: python train_model.py
Optional: python train_model.py --locale ur-Latn-PK --text "Ruko zara"
Training is local. The audit engine and starter files are never modified.
"""
from pathlib import Path
import argparse
import csv
import unicodedata

ROOT = Path(__file__).resolve().parent
if not (ROOT / 'run.py').is_file() or not (ROOT / 'data/languages.json').is_file():
    raise SystemExit("Move train_model.py into the AmendReplay folder beside run.py.")

import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.svm import SVC
from run import PACKS, classify

# Each language has 7 starter reference phrases. These extra fictional examples
# are grouped as change / confirm / withdraw. The 60 evaluation phrases are
# never fitted. They have already been inspected, so treat them as development data.
EXTRA = {
'en-US': (
    ['Ship three items instead of four.', 'Make that a single box.', 'Send two, not five.'],
    ['Yes, proceed.', 'That is the correct order.', 'I approve this.', 'Please confirm it now.'],
    ['Stop right there.', 'Please hold on.', 'Wait a moment before proceeding.', 'No, do not continue.']),
'ur-PK': (
    ['ایک کے بجائے تین بھیجیں۔','مجھے صرف ایک ڈبہ چاہیے۔','چار نہیں، دو چیزیں بھیج دیں۔'],
    ['ہاں، آگے بڑھیں۔','جی، مجھے منظور ہے۔','یہ درست ہے۔','آرڈر پکا کر دیں۔'],
    ['ابھی رکیں۔','ذرا ٹھہر جائیں۔','آگے نہ بڑھیں۔','نہیں، یہ کام روک دیں۔']),
'ur-Latn-PK': (
    ['Sirf do box bhejna.', 'Aik ki jagah chaar karna.', 'Teen nahi, bas do chahiye.'],
    ['Haan bilkul, aage barho.', 'Order pakka hai.', 'Ji mujhe manzoor hai.', 'Theek hai kar do.'],
    ['Zara ruk jao.', 'Abhi aage na barho.', 'Nahi yaar, rehne dein.', 'Filhaal rok do.']),
'ar-EG': (
    ['أرسل قطعتين بدلاً من أربع.','أحتاج إلى علبة واحدة فقط.','أريد ثلاث قطع فقط.'],
    ['نعم، تفضل.','صحيح، أكمل.','أوافق على التعديل.','هذه هي الكمية الصحيحة.'],
    ['انتظر لحظة.','من فضلك توقف.','لا تتابع.','لا تنفذ ذلك الآن.']),
'es-MX': (
    ['Manda tres en vez de cuatro.','Solo necesito una caja.','Cambia de dos a cinco.'],
    ['Sí, continúa.','De acuerdo, hazlo.','Lo confirmo.','Eso es correcto.'],
    ['Espera un momento.','Por favor, detente.','No continúes.','Para ahora.']),
'pt-BR': (
    ['Envie duas caixas em vez de quatro.','Preciso de uma unidade só.','Quero três itens.'],
    ['Sim, prossiga.','Confirmo o pedido.','Isso mesmo.','Está aprovado.'],
    ['Espere um momento.','Por favor, pare.','Não prossiga.','Ainda não faça nada.']),
'fr-FR': (
    ['Envoyez trois articles au lieu de quatre.','Je veux un seul exemplaire.','Passez de cinq à deux.'],
    ['Oui, continuez.','Je confirme la commande.','C’est exact.','D’accord, faites-le.'],
    ['Attendez une seconde.','Ne continuez pas.','Stop, s’il vous plaît.','Non, laissez tomber.']),
'de-DE': (
    ['Senden Sie drei Stück statt fünf.','Ich brauche nur einen Artikel.','Bitte zwei Pakete schicken.'],
    ['Ja, weiter.','Ich bestätige den Auftrag.','Alles korrekt.','Bitte fortfahren.'],
    ['Warten Sie kurz.','Jetzt stoppen.','Bitte nicht fortfahren.','Nein, erst einmal anhalten.']),
'hi-IN': (
    ['चार के बजाय दो पैकेट भेजें।','मुझे केवल एक चाहिए।','तीन नहीं पाँच सामान भेजना।'],
    ['हाँ, आगे बढ़िए।','सही है, पुष्टि कर दें।','मुझे मंजूर है।','जी हाँ, यही चाहिए।'],
    ['अभी रुकें।','ज़रा ठहरिए।','आगे मत बढ़िए।','इसे अभी रोक दीजिए।']),
'zh-Hans-CN': (
    ['不要五件，改成三件。','只发两个包裹。','我只需要一份。'],
    ['确认提交。','对，就这样。','是的，可以继续。','没问题，请办理。'],
    ['请先等等。','暂停操作。','不要继续。','等一会儿再说。']),
'ja-JP': (
    ['三つではなく二つにしてください。','一個だけ届けてほしいです。','荷物を二個送ってもらえますか。'],
    ['はい、お願いします。','はい、確定で大丈夫です。','その内容で進めてください。','承認します。'],
    ['ちょっと待って。','今はやめてください。','手続きを止めて。','まだ進めないでください。']),
'sw-KE': (
    ['Tuma tatu badala ya nne.','Nataka moja pekee.','Badili kutoka mbili hadi tano.'],
    ['Ndiyo, fanya hivyo.','Nathibitisha agizo.','Ni sahihi.','Unaweza kuendelea.'],
    ['Subiri kwanza.','Tafadhali usiendelee.','Hapana, acha.','Sitisha kwa sasa.'])
}

# Frozen follow-up prompts written after the model and thresholds were fixed.
# Each row: new change, approval and withdrawal. These fictional paraphrases
# are a stress test, not an independently collected or representative sample.
CHALLENGE = {
    'en-US': ['Could you push it back by an hour?', 'Sounds good, go for it.', 'Hold off on that for now.'],
    'ur-PK': ['پارسل کل کی بجائے جمعے کو بھجوائیں۔','جی، آرڈر منظور ہے۔','ابھی یہ کام روک لیں۔'],
    'ur-Latn-PK': ['Kal ki jagah jumay ko bhej do.', 'Ji order final hai.', 'Ruk jaein, filhal kuch na karein.'],
    'ar-EG': ['خليها يوم الجمعة بدل الخميس.','تمام، أنا موافق.','استنى شوية، بلاش دلوقتي.'],
    'es-MX': ['Mejor envíalo el viernes.','Perfecto, así está bien.','Un momento, no sigas.'],
    'pt-BR': ['Dá para entregar na sexta?', 'Tudo certo, prossiga.', 'Segura aí, não continue.'],
    'fr-FR': ['Livrez plutôt vendredi.', 'Ça me va, vous pouvez continuer.', 'Une minute, suspendez la demande.'],
    'de-DE': ['Liefern Sie lieber am Freitag.', 'Einverstanden, machen Sie weiter.', 'Halt, noch nicht abschicken.'],
    'hi-IN': ['इसे कल की जगह शुक्रवार को भेजें।','हाँ, ये मंजूर है।','एक मिनट, आगे मत बढ़िए।'],
    'zh-Hans-CN': ['改成星期五送货吧。','就按这个方案办。','等等，先别提交。'],
    'ja-JP': ['金曜日の配送に変えてください。','ええ、それでお願いします。','いったん保留でお願いします。'],
    'sw-KE': ['Badilisha siku ya kuleta iwe Ijumaa.', 'Hiyo ni sawa, endelea.', 'Ngoja kidogo, usitume bado.']
}

CLASSES = ('change', 'confirm', 'withdraw')
SEED_KEYS = (('quantity','reschedule','cancel'), ('yes1','yes2'), ('no1','no2'))
DEV_KEYS = ('change1','change2','change3','confirm','withdraw')
OUT = ROOT / 'output' / 'ml'
MIN_MARGIN = 0.12  # illustrative, not a calibrated probability
MIN_SIMILARITY = 0.12

def clean(text):
    text = unicodedata.normalize('NFKC',text).casefold()
    return ' '.join(''.join(' ' if unicodedata.category(c).startswith('P') else c for c in text).split())

def training_rows(pack, expand):
    rows = []
    for i,label in enumerate(CLASSES):
        rows.extend((clean(pack[k]),label) for k in SEED_KEYS[i])
        if expand:
            rows.extend((clean(s),label) for s in EXTRA[pack['locale']][i])
    return rows

def train(pack, expand):
    rows = training_rows(pack,expand)
    x,y = zip(*rows)
    # Same learner and settings for both runs, fitted separately per locale.
    model = make_pipeline(
        TfidfVectorizer(analyzer='char', ngram_range=(2,4), lowercase=False, sublinear_tf=True),
        SVC(kernel='linear', C=3.0, class_weight='balanced', decision_function_shape='ovr')
    )
    model.fit(x,y)
    return model,model[0].transform(x)

def predict(bundle, phrase):
    model, references = bundle
    vec = model[0].transform([clean(phrase)])
    similarities = (vec @ references.T).toarray()[0]
    if vec.nnz == 0 or float(similarities.max()) < MIN_SIMILARITY:
        return 'review'
    scores = model[1].decision_function(vec)[0]
    order = np.argsort(scores)
    if scores[order[-1]] - scores[order[-2]] < MIN_MARGIN:
        return 'review'
    return str(model.classes_[order[-1]])

def counts(rows,key):
    correct = sum(r[key] == r['expected'] for r in rows)
    review = sum(r[key] == 'review' for r in rows)
    wrong = len(rows)-correct-review
    false_yes = sum(r[key]=='confirm' and r['expected']!='confirm' for r in rows)
    return correct, review, wrong, false_yes

def write_csv(name,rows):
    with (OUT/name).open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def draw(metrics, other):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,1,figsize=(10,6.1),gridspec_kw={'height_ratios':[3,2]})
    fig.subplots_adjust(left=.25,right=.93,top=.77,bottom=.16,hspace=.73)
    fig.text(.05,.92,'How often did the intent match?',fontsize=20,weight='bold',color='#182743')
    fig.text(.05,.86,'Fictional examples in 12 language settings. Each number is a count.',fontsize=11,color='#4e6074')
    for ax, dataset, title in zip(axes,[metrics,other],['Original set (60 phrases)','New challenge (36 phrases)']):
        n=sum(dataset[0][k] for k in ['correct','review','wrong'])
        ax.set_title(title,loc='left',fontsize=12,weight='bold',pad=7,color='#182743')
        left=np.zeros(len(dataset))
        for key,color in [('correct','#126957'),('review','#e7ad45'),('wrong','#a73551')]:
            values=[r[key] for r in dataset]
            rects=ax.barh(range(len(dataset)),values,left=left,color=color,label=key.title(),height=.68)
            for r,v in zip(rects,values):
                if v:
                    ax.text(r.get_x()+v/2,r.get_y()+r.get_height()/2,str(v),ha='center',va='center',
                            color='#1f2840' if key=='review' else 'white',weight='bold',fontsize=10)
            left+=values
        ax.set_yticks(range(len(dataset)),[r['model'] for r in dataset])
        ax.invert_yaxis()
        ax.set_xlim(0,n)
        ax.set_xticks([])
        ax.tick_params(length=0,pad=8,labelcolor='#263953')
        for sp in ax.spines.values():
            sp.set_visible(False)
    axes[0].legend(loc='lower left',bbox_to_anchor=(.045,.02),bbox_transform=fig.transFigure,frameon=False,ncol=3)
    fig.savefig(OUT/'comparison.png',dpi=150,facecolor='white')
    plt.close(fig)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--text',help='Optional phrase for a local prediction')
    ap.add_argument('--locale',default='ur-Latn-PK',choices=list(EXTRA))
    args=ap.parse_args()
    if len(PACKS)!=12 or {p['locale'] for p in PACKS} != set(EXTRA):
        raise SystemExit('This step expects the original 12 language settings.')
    dev={clean(p[k]) for p in PACKS for k in DEV_KEYS}
    train_text={t for p in PACKS for t,_ in training_rows(p,True)}
    challenge_text={clean(s) for group in CHALLENGE.values() for s in group}
    if (train_text & dev) or ((train_text | dev) & challenge_text):
        raise SystemExit('A normalized evaluation phrase also appears in training. Check the data.')
    OUT.mkdir(exist_ok=True,parents=True)
    models={}
    rows=[]
    for pack in PACKS:
        locale=pack['locale']
        seed=train(pack, False)
        extended=train(pack, True)
        models[locale]=extended
        for key in DEV_KEYS:
            text=pack[key]
            rows.append(dict(locale=locale, phrase=text, expected=key.rstrip('123'),
                baseline=classify(text,pack), svm_seed=predict(seed,text),
                svm_extended=predict(extended,text)))
    challenge=[]
    for p in PACKS:
        tag=p['locale']
        for intent, phrase in zip(CLASSES,CHALLENGE[tag],strict=True):
            challenge.append(dict(locale=tag, phrase=phrase, expected=intent,
                                  baseline=classify(phrase,p), svm_extended=predict(models[tag],phrase)))
    metrics=[]
    print('Development data: 60 synthetic examples. Review is separate from wrong.')
    print(f'{"Method":<20} {"Right":>6} {"Review":>8} {"Wrong":>7} {"False yes":>11}')
    for key,name in [('baseline','Starter'),('svm_seed','SVM / 84 phrases'),('svm_extended','SVM / 216 phrases')]:
        right, review, wrong, false_yes = counts(rows,key)
        print(f'{name:<20} {right:>6} {review:>8} {wrong:>7} {false_yes:>11}')
        metrics.append(dict(model=name,correct=right,review=review,wrong=wrong,false_confirm=false_yes))
    other=[]
    print('Separate challenge: 36 synthetic phrases')
    for key, name in [('baseline','Starter'), ('svm_extended','SVM / 216 phrases')]:
        right, review, wrong, false_yes=counts(challenge,key)
        print(f'{name:<20} {right:>6} {review:>8} {wrong:>7} {false_yes:>11}')
        other.append(dict(model=name,correct=right,review=review,wrong=wrong,false_confirm=false_yes))
    write_csv('challenge.csv',challenge)
    write_csv('predictions.csv',rows)
    write_csv('summary.csv',[dict(dataset=tag,**row) for tag, group in [('original',metrics),('challenge',other)] for row in group])
    write_csv('training_phrases.csv',[dict(locale=p['locale'],text=t,label=y) for p in PACKS for t,y in training_rows(p,True)])
    joblib.dump(dict(models=models,sklearn=sklearn.__version__,min_margin=MIN_MARGIN,
                     min_similarity=MIN_SIMILARITY), OUT/'intent_models.joblib',compress=3)
    draw(metrics,other)
    print('Previous errors (expected / predicted):')
    for r in rows:
        if r['baseline'] not in ('review',r['expected']):
            print(f"  {r['locale']}: {r['expected']} / {r['svm_extended']}")
    print('Saved files in output/ml/. No audit rules changed.')
    if args.text is not None:
        print('Advisory label:',predict(models[args.locale],args.text))

if __name__=='__main__':
    main()
