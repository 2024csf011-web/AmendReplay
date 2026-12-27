# AmendReplay R4 — Experimental research

Author: Amanullah Mukhtiar

R4 investigates conservative routing of Roman Urdu and English cancellation, modification and approval requests. A route prediction is not authorization to execute an action.

## Reported offline results

These figures refer to the separate R4 research package, not necessarily the currently deployed demo or main-branch implementation.

| Evaluation | R3 | R4 |
|---|---:|---:|
| Previous audit | 26/30 | 30/30 |
| Development examples | 18/32 | 32/32 |
| Synthetic stress examples | 21/32 | 25/32 |
| Safety checks | 35/35 | 35/35 |

On the 32 stress examples, R4 routed 19 to review, including seven additional referrals beyond the 12 intended review items. No incorrect non-review route was reported on this sample.

## Limitations

Examples and provisional labels were AI-assisted and rule-aware. Repeated templates are dependent observations. No independent human judgments or real customer records have yet been collected for this evaluation. A fixed false authorization flag does not establish real-world safety.

## Planned validation

Two consenting adult Roman Urdu speakers independently label 62 existing synthetic audit/stress messages without model outputs. Report raw agreement and Cohen's kappa before adjudication. This is retrospective validation, not a fresh independent test set. A prospective study should freeze the router before collecting new fictional scenarios.

## Publication status

Experimental research; human validation and peer review pending. No acceptance or DOI is claimed. ChatGPT assisted with study design, synthetic examples, provisional labels, rules, evaluation code and manuscript drafting.
