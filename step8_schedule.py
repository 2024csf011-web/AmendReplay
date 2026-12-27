"""AmendReplay experiment 8. Run beside train_model.py: python step8_schedule.py

Reproduce the current SVM and compare one schedule-augmented candidate in
memory. No actions, databases, model files or earlier results are modified.
All text is synthetic. The existing 36 examples informed the experiment.
The 72 diagnostic probes are also author-written and need human validation.
No result here authorizes a transaction or establishes production safety.
"""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import csv

if not (Path(__file__).resolve().parent / "train_model.py").is_file():
    raise SystemExit("Place this script in the AmendReplay folder beside train_model.py.")

import train_model as ml
from sklearn.base import clone

# Fixed before fitting the candidate. Two change, two confirm, two withdraw.
# The first set refers to appointments, the second to deliveries.
PROBES = {
    "en-US": (
        "Can we start thirty minutes earlier?", "Bring the package after lunch instead.",
        "The proposed start time works for me. Go ahead.", "That delivery window is fine, proceed.",
        "Leave the appointment alone until I call.", "Hold the shipment, I haven't decided yet."),
    "ur-PK": (
        "ملاقات آدھا گھنٹہ پہلے رکھیں۔", "پارسل دوپہر کے کھانے کے بعد پہنچا دیں۔",
        "جی، تجویز کیا ہوا وقت ٹھیک ہے، پکا کریں۔", "سامان پہنچانے کا یہ وقت منظور ہے۔",
        "میرے فون تک ملاقات میں کوئی تبدیلی نہ کریں۔", "ابھی پارسل مت بھیجیں، میں سوچ رہا ہوں۔"),
    "ur-Latn-PK": (
        "Mulaqat aadha ghanta pehle rakh lo.", "Parcel lunch ke baad pohncha dena.",
        "Jo waqt bataya hai wo theek hai, pakka karo.", "Delivery ka yeh time manzoor hai, bhej dein.",
        "Meri call tak appointment ko mat chherna.", "Abhi parcel na bhejo, sochne do."),
    "ar-EG": (
        "ممكن نبدأ بدري نص ساعة؟", "وصّل الطرد بعد الغدا بدل الصبح.",
        "المعاد المقترح مناسب، ثبته.", "وقت التوصيل ده تمام، اتفضل.",
        "ما تغيرش الحجز لحد ما أكلمك.", "وقف الشحن، لسه ما قررتش."),
    "es-MX": (
        "¿Podemos empezar media hora antes?", "Tráeme el paquete después de comer.",
        "Me queda bien esa hora, confirma la cita.", "Acepto ese horario de entrega, adelante.",
        "Deja la cita como está hasta que te llame.", "Detén el envío, aún no decido."),
    "pt-BR": (
        "Podemos começar meia hora antes?", "Traga o pacote depois do almoço.",
        "O horário sugerido está ótimo, pode marcar.", "Aceito essa janela de entrega, pode prosseguir.",
        "Não mexa na consulta até eu ligar.", "Segure o envio, ainda não decidi."),
    "fr-FR": (
        "On peut commencer une demi-heure plus tôt ?", "Déposez le colis après le déjeuner.",
        "Cet horaire me convient, validez le rendez-vous.", "Je valide ce créneau de livraison.",
        "Ne touchez pas au rendez-vous avant mon appel.", "Bloquez l’envoi, je réfléchis encore."),
    "de-DE": (
        "Können wir eine halbe Stunde früher anfangen?", "Bringen Sie das Paket erst nach dem Mittagessen.",
        "Die vorgeschlagene Uhrzeit passt, bitte fest eintragen.", "Das Lieferfenster ist in Ordnung, bitte bestätigen.",
        "Bis zu meinem Anruf nichts am Termin ändern.", "Versand anhalten, ich überlege noch."),
    "hi-IN": (
        "क्या हम आधा घंटा पहले शुरू कर सकते हैं?", "पार्सल दोपहर के खाने के बाद पहुँचाएँ।",
        "बताया हुआ समय सही है, इसे पक्का करें।", "डिलीवरी का यह समय मंजूर है, आगे बढ़ें।",
        "मेरे फोन तक मुलाकात में कोई बदलाव मत करें।", "पार्सल अभी मत भेजना, मैं सोच रहा हूँ।"),
    "zh-Hans-CN": (
        "能不能提前半小时开始？", "包裹改到午饭后送来。",
        "建议的时间合适，就定下来吧。", "这个送货时段可以，确认吧。",
        "等我打电话再说，预约先别动。", "暂停发货，我还没想好。"),
    "ja-JP": (
        "開始を三十分早められますか。", "荷物は昼食の後に届けてください。",
        "提案された時刻で大丈夫です。確定をお願いします。", "この配達時間で結構です。進めてください。",
        "私が電話するまで予約は動かさないで。", "まだ迷っているので発送を一旦止めて。"),
    "sw-KE": (
        "Tunaweza kuanza nusu saa mapema?", "Leta kifurushi baada ya chakula cha mchana.",
        "Muda uliopendekezwa unanifaa, thibitisha.", "Ninakubali muda huu wa kuleta mzigo, endelea.",
        "Usibadili miadi hadi nitakapokupigia simu.", "Zuia usafirishaji, bado sijafanya uamuzi."),
}

# Add three training examples per class and locale. Keep weekday and time
# vocabulary in every class to avoid equating a date with a request to change.
ADDITIONS = {
    "en-US": (
        "Delay the meeting by two hours.", "Switch the delivery to Monday morning.", "Could we move the visit forward a day?",
        "Monday is confirmed.", "Yes, I accept that slot.", "Book it, the date is correct.",
        "Don't reschedule anything yet.", "Pause Monday's dispatch.", "Wait, don't finalize this time."),
    "ur-PK": (
        "اجلاس دو گھنٹے آگے کر دیں۔", "سامان پیر کی صبح بھیجیں۔", "ملاقات ایک دن پہلے کر دیں۔",
        "پیر کی تاریخ پکی ہے۔", "ہاں، یہی وقت قبول ہے۔", "بکنگ کر لیں، تاریخ درست ہے۔",
        "ابھی وقت تبدیل نہ کریں۔", "پیر والی روانگی روک دیں۔", "ٹھہریں، تاریخ پکی مت کریں۔"),
    "ur-Latn-PK": (
        "Meeting do ghante baad kar do.", "Samaan peer ki subah bhejna.", "Visit ko aik din pehle shift karo.",
        "Peer ki tareekh pakki hai.", "Han yehi waqt qabool hai.", "Date sahi hai book kar lo.",
        "Abhi time tabdeel nahi karna.", "Peer wali delivery rok lo.", "Thehro, tareekh final mat karo."),
    "ar-EG": (
        "أجّل الاجتماع ساعتين.", "انقل التوصيل لصبح الاتنين.", "قدّم الزيارة يوم واحد.",
        "الاتنين مؤكد.", "أيوه الوقت ده مناسب لي.", "احجز، التاريخ صح.",
        "ما تعدلش الميعاد دلوقتي.", "وقف طلب الاتنين.", "استنى، ما تثبتش الوقت."),
    "es-MX": (
        "Retrasa la reunión dos horas.", "Mueve la entrega al lunes por la mañana.", "Adelanta la visita un día.",
        "El lunes queda confirmado.", "Sí, acepto ese horario.", "Reserva, la fecha es correcta.",
        "No reagendes nada todavía.", "Pausa el reparto del lunes.", "Espera, no confirmes la hora."),
    "pt-BR": (
        "Adie a reunião em duas horas.", "Passe a entrega para segunda de manhã.", "Antecipe a visita em um dia.",
        "Segunda está confirmada.", "Sim, aceito esse horário.", "Pode reservar, a data está certa.",
        "Não remarque nada agora.", "Pare a entrega de segunda.", "Aguarde, não confirme a hora."),
    "fr-FR": (
        "Décalez la réunion de deux heures.", "Prévoyez la livraison lundi matin.", "Avancez la visite d’un jour.",
        "Lundi est confirmé.", "Oui, j’accepte ce créneau.", "Réservez, la date est correcte.",
        "Ne changez rien pour le moment.", "Suspendez la livraison de lundi.", "Attendez, ne validez pas l’heure."),
    "de-DE": (
        "Verlegen Sie das Treffen um zwei Stunden.", "Bitte die Lieferung auf Montagmorgen verschieben.", "Ziehen Sie den Besuch um einen Tag vor.",
        "Montag ist bestätigt.", "Ja, ich akzeptiere diese Zeit.", "Jetzt buchen, das Datum stimmt.",
        "Noch nichts umbuchen.", "Lieferung für Montag stoppen.", "Warten Sie, die Uhrzeit noch nicht bestätigen."),
    "hi-IN": (
        "बैठक दो घंटे बाद रखें।", "सामान सोमवार की सुबह भेजें।", "मुलाकात एक दिन पहले कर दें।",
        "सोमवार पक्का है।", "हाँ, यह समय स्वीकार है।", "तारीख सही है, बुक करें।",
        "समय अभी मत बदलना।", "सोमवार की डिलीवरी रोकें।", "ठहरिए, तारीख तय न करें।"),
    "zh-Hans-CN": (
        "把会议推迟两个小时。", "请安排周一早上送货。", "来访日期提前一天。",
        "星期一已经确认了。", "是的，我接受这个时间。", "日期没错，请预订。",
        "现在先不要改期。", "周一的配送先停一下。", "请等一等，暂时别确定时间。"),
    "ja-JP": (
        "会議を二時間遅らせてください。", "配達を月曜の朝に移してください。", "訪問日を一日早くしたいです。",
        "月曜日で確定です。", "はい、この時間を承認します。", "日付は正しいので予約を進めて。",
        "今は日時を変更しないで。", "月曜の配達を中断してください。", "ちょっと待って、時間を確定しないで。"),
    "sw-KE": (
        "Chelewesha mkutano kwa saa mbili.", "Panga delivery iwe Jumatatu asubuhi.", "Sogeza ziara mbele kwa siku moja.",
        "Jumatatu imethibitishwa.", "Naam, nakubali muda huo.", "Weka nafasi, tarehe ni sahihi.",
        "Usipange upya kwa sasa.", "Simamisha uwasilishaji wa Jumatatu.", "Ngoja, usithibitishe saa hiyo."),
}


def labeled(texts, per_class):
    if len(texts) != per_class * 3:
        raise ValueError("Expected equal numbers of change, confirm and withdraw examples.")
    return [(ml.clean(t), ml.CLASSES[i // per_class]) for i,t in enumerate(texts)]


def guarded(baseline, prediction):
    """Same confirmation rule as step 4. No answer labels are used here."""
    if baseline not in (*ml.CLASSES, "review") or prediction not in ml.CLASSES:
        return "review"
    if prediction == "confirm" and baseline != "confirm":
        return "review"
    return prediction


def check_splits():
    locales = {p["locale"] for p in ml.PACKS}
    if len(locales) != 12 or locales != set(ADDITIONS) or locales != set(PROBES):
        raise ValueError("This experiment requires the same 12 locale packs as the starter.")
    training, old, probe = [], [], []
    for p in ml.PACKS:
        tag = p["locale"]
        training.extend(t for t,_ in ml.training_rows(p, True) + labeled(ADDITIONS[tag], 3))
        old.extend(ml.clean(p[k]) for k in ml.DEV_KEYS)
        old.extend(ml.clean(t) for t in ml.CHALLENGE[tag])
        probe.extend(t for t,_ in labeled(PROBES[tag], 2))
    if len(training) != 324 or len(probe) != 72 or len(old) != 96:
        raise ValueError("Unexpected sample size.")
    if len(set(training)) != len(training) or len(set(probe)) != len(probe):
        raise ValueError("Duplicate normalized sentence.")
    if set(training) & (set(old) | set(probe)) or set(old) & set(probe):
        raise ValueError("Normalized text overlap between data splits. Stopping.")


def compare():
    check_splits()
    rows = []
    for p in ml.PACKS:
        tag = p["locale"]
        original = ml.train(p, True)
        # Clone unfitted estimators. Only the training examples differ.
        candidate = clone(original[0])
        x, y = zip(*(ml.training_rows(p, True) + labeled(ADDITIONS[tag], 3)))
        candidate.fit(x, y)
        new = (candidate, candidate[0].transform(x))
        splits = {
            "challenge": list(zip(ml.CHALLENGE[tag], ml.CLASSES, strict=True)),
            "probe": [(text, ml.CLASSES[i//2]) for i, text in enumerate(PROBES[tag])],
            "development": [(p[k], k.rstrip("123")) for k in ml.DEV_KEYS],
        }
        for split, items in splits.items():
            for text, expected in items:
                base = ml.classify(text, p)
                a, b = ml.predict(original, text), ml.predict(new, text)
                rows.append(dict(split=split, locale=tag, phrase=text, expected=expected,
                                 baseline=base, old_svm=a, new_svm=b,
                                 current=guarded(base, a), candidate=guarded(base, b)))
    return rows


def metrics(data, field):
    right, review, wrong, false_yes = ml.counts(data, field)
    pairs = Counter((r["expected"], r[field]) for r in data)
    return dict(correct=right, review=review, wrong=wrong, false_confirm=false_yes,
                change_as_stop=pairs["change", "withdraw"],
                missed_stops=pairs["withdraw", "change"] + pairs["withdraw", "confirm"],
                stops_for_review=pairs["withdraw", "review"])


def verify_reference(rows):
    path = ml.OUT / "guarded_challenge.csv"
    if not path.is_file():
        return "No saved challenge found. The current model was rebuilt in memory."
    with path.open(encoding="utf-8-sig", newline="") as f:
        saved = list(csv.DictReader(f))
    def identity(r, field):
        return (r["locale"], r["phrase"], r["expected"], r[field])
    left = Counter(identity(r, "guarded") for r in saved)
    right = Counter(identity(r, "current") for r in rows if r["split"] == "challenge")
    if left != right:
        raise ValueError("Local challenge differs from the reconstructed baseline. No outputs changed.")
    return "All 36 current labels match the saved challenge."


def write(path, records):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)



def render_report(rows, summary):
    """A portable report. Escaped text, inline CSS and no remote resources."""
    from html import escape as esc
    def cells(row):
        values = (row["locale"], row["phrase"], row["expected"], row["current"], row["candidate"])
        return "<tr>" + "".join(f'<td dir="auto">{esc(v)}</td>' for v in values) + "</tr>"
    def table(headings, content):
        titles = "".join(f"<th>{esc(x)}</th>" for x in headings)
        return f'<div class="scroll"><table><thead><tr>{titles}</tr></thead><tbody>{content}</tbody></table></div>'
    def detail(items):
        return table(["Locale","Synthetic message","Expected","Current","Candidate"],
                     "".join(cells(x) for x in items)) if items else "<p>No matching examples.</p>"

    stats = {(s["split"],s["model"]):s for s in summary}
    old, new = (stats["probe",key] for key in ("current","candidate"))
    alerts = [r for r in rows if r["split"]=="probe" and r["expected"]!="confirm"
              and "confirm" in (r["current"],r["candidate"])]
    matrix = []
    label = {"probe":"New diagnostic","challenge":"Original challenge","development":"Development"}
    for split in label:
        for key in ("current","candidate"):
            m=stats[split,key]
            values = (label[split], key.title(), m["n"], m["correct"], m["review"], m["wrong"],
                      m["false_confirm"], m["change_as_stop"], m["missed_stops"])
            matrix.append("<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>")
    changes = [r for r in rows if r["current"] != r["candidate"]]
    improved = [r for r in changes if r["candidate"] == r["expected"]]
    hurt = [r for r in changes if r["current"] == r["expected"]]
    other = [r for r in changes if r not in improved+hurt]
    totals = table(["Set","Model","N","Correct","Review","Wrong","False yes","Change → stop","Missed stops"],
                   "".join(matrix))
    note = ("The user requests delivery after lunch. Both classifiers treat the request as approval. "
            "The guard accepts their agreement even when they share the same error.") if any(
        x["phrase"]=="Déposez le colis après le déjeuner." and x["baseline"]==
        x["current"]==x["candidate"]=="confirm" for x in alerts) else ""
    def bar(m):
        return (f'<div class="bar" aria-hidden="true">'
                + "".join(f'<i style="width:{100*m[k]/m["n"]:.3f}%" class="{k}"></i>'
                          for k in ("correct","review","wrong")) + "</div>")
    panels = "".join(f'<article><b>{m["model"].title()} · {n} training examples</b>'
        f'<strong>{m["correct"]} <small>of {m["n"]} correct</small></strong>{bar(m)}'
        f'<div class="key">{m["correct"]} correct &nbsp; · &nbsp; {m["review"]} review &nbsp; · &nbsp; {m["wrong"]} wrong</div></article>'
        for m,n in [(old,216),(new,324)])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AmendReplay · Schedule experiment</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f7f5;color:#153633;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1120px;margin:auto;padding:28px 20px 56px}}header{{border-bottom:1px solid #cfddda;
font-size:20px;padding-bottom:16px;font-weight:750}}header span{{font-size:13px;font-weight:500;margin-left:12px}}
h1{{font-size:clamp(29px,4vw,43px);letter-spacing:-1.3px;line-height:1.1;margin:28px 0 12px}}
p{{color:#425f5b;max-width:86ch;margin:9px 0 16px}}h2{{margin:25px 0 12px;font-size:21px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:15px}}
article,details,.scroll{{background:white;border:1px solid #dce6e3;border-radius:13px;overflow:hidden}}
article{{padding:20px}}strong{{font-size:40px;display:block}}small{{font-size:17px;font-weight:500}}
.bar{{display:flex;border-radius:6px;height:13px;overflow:hidden;margin:7px 0 12px}}
.correct{{background:#187d68}}.review{{background:#e6ae43}}.wrong{{background:#c95951}}.key{{font-size:14px}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;text-align:left;font-size:14px}}
th,td{{padding:11px 13px;border-bottom:1px solid #e0e9e6}}th{{background:#e1eee9;white-space:nowrap}}
td:not(:nth-child(2)){{white-space:nowrap}}td:nth-child(2){{min-width:125px}}tr:nth-child(even){{background:#f7faf9}}
.alert{{border-left:4px solid #b2493d;padding:2px 17px 5px;margin:25px 0;background:#ffefea;border-radius:6px}}
.alert h2{{margin:12px 0;color:#8a3127}}summary{{cursor:pointer;padding:13px 18px;font-weight:650}}details{{margin:10px 0}}
details .scroll{{border:none;border-radius:0}}footer{{margin-top:20px;font-size:14px;color:#526964}}
</style></head><body><main>
<header>AmendReplay <span>08 &nbsp; / &nbsp; Schedule experiment</span></header>
<h1>Changing a time or withdrawing?</h1>
<p>Each of 12 locales has six new synthetic cases. Every set includes two changes, two approvals and two requests to stop. Both models use the same confirmation guard.</p>
<div class="grid">{panels}</div>
<section class="alert"><h2>False confirmations on the new diagnostic</h2>
{detail(alerts)}<p>{note} An intent label never grants consent. No actions were executed.</p></section>
<h2>Results across three sets</h2>{totals}
<p>Reviews are separate from errors. A false yes is an incorrect confirmation and counts as wrong.
Change → stop counts changes labeled withdraw. Missed stops count withdrawals labeled change or confirm.</p>
<h2>Where the guarded predictions changed</h2>
<details open><summary>Previously correct, now missed ({len(hurt)})</summary>{detail(hurt)}</details>
<details><summary>Now correct ({len(improved)})</summary>{detail(improved)}</details>
<details><summary>Changed, still unresolved ({len(other)})</summary>{detail(other)}</details>
<details><summary>All 72 new diagnostic examples</summary>{detail([r for r in rows if r["split"]=="probe"])}</details>
<h2>What this test can tell us</h2>
<p>The candidate adds 108 synthetic phrases across 12 locales. Both systems use the same character TF-IDF features, SVM settings and guard. Each locale has its own model. All counts include the guard.</p>
<p>The original challenge informed the design. The new diagnostic was written separately, with no exact normalized training matches. It uses related templates and has no independent human validation. These small counts cannot establish safety in production.</p>
<footer>Local comparison · scikit-learn {esc(ml.sklearn.__version__)} · No deployment or database updates</footer></main></body></html>"""



def main():
    rows = compare()
    print(verify_reference(rows))
    print("Synthetic only. Both models use the same guard. No live actions.")
    print("Current / candidate training sizes: 216 / 324")
    print("Split        Model       Right  Review  Wrong  FalseYes  ChangeAsStop  MissedStops")
    summary = []
    for split in ("challenge", "probe", "development"):
        subset = [r for r in rows if r["split"] == split]
        for field in ("current", "candidate"):
            stats = metrics(subset, field)
            summary.append(dict(split=split, model=field, n=len(subset), **stats))
            print(f"{split:12} {field:10} {stats['correct']:6} {stats['review']:7} "
                  f"{stats['wrong']:6} {stats['false_confirm']:9} "
                  f"{stats['change_as_stop']:13} {stats['missed_stops']:12}")
    print("MissedStops counts withdrawals labeled change or confirm. Reviews are separate.")
    print("Challenge and development examples were previously inspected.")
    print("The 72 synthetic probes are a diagnostic, not independent field evidence.")
    out = ml.ROOT / "output" / "schedule_experiment" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True, exist_ok=False)
    write(out / "summary.csv", summary)
    write(out / "predictions.csv", rows)
    differences = [r for r in rows if r["current"] != r["candidate"]]
    if differences:
        write(out / "differences.csv", differences)
    report = out / "schedule_report.html"
    report.write_text(render_report(rows, summary), encoding="utf-8")
    print("Report:", report)
    print("Files:", out)
    print("Original model, SQL databases and dashboard unchanged.")


if __name__ == "__main__":
    main()
