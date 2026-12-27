# Audit reference

## Roman Urdu walkthrough

1. Report mein Roman Urdu kholo. “Do nahi sirf aik bhejna” ko text model review ke liye bhejta hai. Matlab usay is jumlay par bharosa kam hai.
2. Ab VS Code mein **examples/changed_order.json** kholo. Pehle do items approve hue. Customer ne quantity aik ki aur naya order confirm kiya. Shipment record ne purani approval use ki.
3. Neeche wali pehli command se OLD_REVISION aayega. Doosri se PASS aur teesri se WITHDRAWN. Ye sirf farzi records hain. Kisi company ko order nahi bheja jata.

```powershell
python run.py --check examples/changed_order.json
python run.py --check examples/confirmed_booking.json
python run.py --check examples/withdrawn_cancellation.json
python -m unittest discover -s tests -v
```

A flagged example deliberately returns exit code 1 so automated tests can catch it. A matching execution returns 0. Command-line input errors return 2.

## Two independent evaluations

**Action history.** An audit compares labelled proposals, confirmations, withdrawals and recorded executions. Only the current, confirmed version with matching details is accepted. Editing the proposal invalidates previous approval. The supplied text has no authority to approve anything. Each trace represents one operation, so a second execution is always flagged. The system reads a file locally and cannot prevent or reverse a live shipment.

**Text interpretation.** A small nearest-example classifier compares Unicode character pairs and triples using cosine similarity. The locale is supplied. It labels a message as change, confirm, withdraw or review. A score below 0.22 or a margin of at most 0.04 sends it to review. These cutoffs are exploratory. The algorithm does not extract quantities or times from free text. Requesting cancellation of an existing appointment counts as a change. Withdrawing a pending instruction has a separate label. The two tasks use separate inputs. The audit does not treat a predicted label as consent.

## Results on the included examples

| Test | Result | Interpretation |
|---|---|---|
| Structured logs | 216 expected outcomes in 216 checks | 12 language settings × 3 workflows × 6 patterns. Rules matched 36 valid actions and flagged 180 deliberately faulty ones. |
| Text samples | 48 correct, 10 referred for review, 2 incorrect | 60 fictional examples in total. Every setting has five test sentences and seven reference phrases. |
| Automated tests | 16 passing | Includes UTC equivalence, stale revisions, malformed inputs, withdrawn permission and duplicate actions. |

The same six patterns are repeated across language settings. The structured cases are deliberately controlled checks. The sample texts are author-created and need independent review by native speakers. No live chatbot, speech recognition system, real customer data or independent accuracy benchmark was used. The shipped English interface is not translated.

## Files and integration

- **audit.py** exposes audit(events) for labelled traces, independent of language, chatbot vendor or country.
- **run.py** creates the evaluation fixtures, runs the text model and checks files. The default run replaces generated output files. Use --out followed by a different directory name for a separate run.
- **report.py** builds the local HTML report with right-to-left rendering for appropriate examples.
- **output/audits.csv**, **output/text.csv** and **output/replays.jsonl** contain the detailed results.
- **examples/** contains three individual traces. **tests/** contains the automated tests.
- **data/languages.json** has one array per locale. Each row is ordered as locale tag, display name, example country, UTC offset, then seven reference texts and five test texts. The exact field list is FIELDS in run.py. Use a new row to experiment with another language. Update the expected fixture counts in the tests when adding settings.

A trace is a JSON list or an object with an events list. Each record carries a strictly increasing time with a UTC offset, a positive integer revision, and a kind. Kinds are proposal, confirm, withdraw and execute. Every kind except withdraw carries a payload. The supported actions are quantity with positive integer units, reschedule with an offset-aware time in at, and cancel. Each payload also needs a target ID. See the examples for exact values. Submitted labels and identities are assumed trustworthy for tests. Keep personal data out of all input files.

## International use and next research step

The sample uses English, Urdu, Roman Urdu, Arabic, Spanish, Portuguese, French, German, Hindi, Simplified Chinese, Japanese and Swahili. Sample offsets are fixed for individual dates. They cannot determine a whole country's time zone or handle future daylight saving changes. A live deployment needs reliable time-zone handling, authenticated event sources, per-user permission checks, durable duplicate prevention and local privacy review.

A useful next experiment would test naturally written corrections from consenting speakers who did not write the reference examples. Hold out entire speakers and businesses. Compare a multilingual model against this baseline on missed withdrawals, unnecessary reviews, wrong actions and latency. Publish counts by language with limitations. Use only approved, de-identified material.

### Engineering references

- [W3C language tags and locale identifiers](https://www.w3.org/TR/ltli/)
- [Python offset-aware datetime objects](https://docs.python.org/3/library/datetime.html)
- [OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)

These are design references. This prototype is not certified for production use.

