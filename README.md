# AmendReplay

[Try the live demo](https://amanullah58.github.io/AmendReplay/) · Compare a request with its negation in your browser. No installation required.

**Does a recorded action still match the customer’s latest approval?**

A customer confirms two items, changes the order to one, and confirms again. A shipment recorded against the first approval gets flagged as `OLD_REVISION`. AmendReplay replays the sequence to show where the details diverged.

Built by [Amanullah Mukhtiar](https://github.com/amanullah58) · Python · FastAPI · scikit-learn · MySQL

## Research paper

[When One Word Reverses a Request: A Paired Diagnostic for Roman Urdu Intent Routing](https://doi.org/10.5281/zenodo.25686560)

Amanullah Mukhtiar · Zenodo preprint · Version R4 · 27 December 2026

[Research page](https://amanullah58.github.io/AmendReplay/research/) · [Full paper (PDF)](https://amanullah58.github.io/AmendReplay/research/Roman-Urdu-Routing-R4-Author.pdf) · [BibTeX](https://amanullah58.github.io/AmendReplay/research/amendreplay-r4.bib)

“Booking cancel karna” means “Cancel the booking.” Add one word and “Booking cancel **na** karna” means “Do not cancel the booking.” The paper uses 30 synthetic pairs like this to test whether the router handles both messages correctly.

## Try it locally

Download and extract the repository. Open **dashboard-preview.html** in a browser to try the self-contained intent demo. Select Roman Urdu and compare “Booking cancel kar dein” with “Booking cancel na karna”. The second message should go to human review.

To audit the included synthetic histories, open a terminal in the extracted folder. The core audit uses only the Python 3.10+ standard library.

```powershell
python run.py
Start-Process .\output\report.html
python -m unittest discover -s tests -v
```

On macOS or Linux, use python3 and open output/report.html in your browser.

| Try a trace | Expected result | Meaning |
|---|---|---|
| `python run.py --check examples/changed_order.json` | OLD_REVISION | Earlier approval used after an edit |
| `python run.py --check examples/confirmed_booking.json` | PASS | Details match the active approval |
| `python run.py --check examples/withdrawn_cancellation.json` | WITHDRAWN | Execution recorded after permission was withdrawn |

The CLI returns 0 for a match, 1 for a flagged trace and 2 for an input error.

## How the two checks work

- **Event audit** checks structured proposals, confirmations, withdrawals and executions in timestamp order. A new revision invalidates prior approval.
- **Intent lab** compares character-based models across 12 locales. The user selects the language. Roman Urdu rules handle negation, conflicting instructions and payment holds. A prediction never grants permission to act.

## Reproducible results

| Evaluation | Result |
|---|---|
| Core unit tests | 16 passed |
| Scripted histories | 216 of 216 expected outcomes |
| Offline text baseline | 48 correct, 10 referred for review, 2 incorrect out of 60 |

The histories repeat controlled patterns across locales. The dashboard uses a separate set of 18 synthetic Roman Urdu messages. These figures do not establish accuracy on real customer conversations. The tool cannot execute or reverse orders.

[Local database and retraining guide](docs/SETUP.md) · [Trace schema and evaluation details](docs/AUDIT.md)
