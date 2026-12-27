"""AmendReplay local FastAPI report. Run with python amendreplay_api.py.

Only the startup reader talks to MySQL. It reads a consistent snapshot, checks
the review log, and disconnects before opening the local HTTP port. No model
output grants permission to place an order or perform an action.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from getpass import getpass
from html import escape
import sys
from typing import Literal
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

Label = Literal["confirm", "change", "withdraw", "review"]
Group = Literal["review", "wrong", "all"]
DATABASE = "amendreplay_db"
LOCALE = r"^[A-Za-z0-9-]{1,64}$"


class Case(BaseModel):
    """An anonymous prediction. No phrase, password or file hash is returned."""
    model_config = ConfigDict(frozen=True)
    batch: int = Field(ge=1)
    row: int = Field(ge=1)
    locale: str = Field(pattern=LOCALE)
    expected: Label
    model: Label
    guarded: Label
    event: Literal["CONFIRM_HELD", "MODEL_REVIEW", "OTHER_REVIEW"] | None


class Outcomes(BaseModel):
    correct: int
    review: int
    wrong: int
    false_confirmations: int


class Summary(BaseModel):
    predictions: int
    locales: int
    batches: int
    logged: int
    held: int
    valid_confirmations_held: int
    model_review: int
    before: Outcomes
    after: Outcomes


class SetupError(Exception):
    """A safe, actionable message for the local operator."""


# Restrict the projection at the database boundary. Even the review queue is
# joined by its composite key, not by the contents of the customer message.
READ_SQL = """
SELECT p.batch, p.row_num, p.locale, p.expected, p.svm_extended, p.guarded,
       q.row_num, e.event_type, e.svm_label, e.locale, e.source_time, p.created_at
FROM prediction_history AS p
LEFT JOIN review_queue AS q ON q.batch=p.batch AND q.row_num=p.row_num
LEFT JOIN security_events AS e ON e.batch=p.batch AND e.row_num=p.row_num
ORDER BY p.batch, p.row_num
"""
COUNTS_SQL = """
SELECT (SELECT COUNT(*) FROM prediction_history),
       (SELECT COUNT(*) FROM review_queue),
       (SELECT COUNT(*) FROM security_events)
"""
TRIGGER_SQL = """
SELECT COUNT(*) FROM information_schema.TRIGGERS
WHERE TRIGGER_SCHEMA=DATABASE() AND EVENT_OBJECT_TABLE='prediction_history'
  AND TRIGGER_NAME='ar_review_after_insert_v1'
  AND ACTION_TIMING='AFTER' AND EVENT_MANIPULATION='INSERT'
"""


def read_cases(cur) -> tuple[Case, ...]:
    cur.execute(COUNTS_SQL)
    predictions, queue, events = cur.fetchone()
    if not predictions:
        raise SetupError("No MySQL predictions. Run the migration first.")
    cur.execute(TRIGGER_SQL)
    if cur.fetchone()[0] != 1:
        raise SetupError("Review trigger absent or not visible. Check Step 6 in Workbench.")
    cur.execute(READ_SQL)
    batches, seen, cases = {}, set(), []
    for batch, row, locale, expected, model, guard, queued, event, svm, loc, time, created in cur.fetchall():
        if (batch, row) in seen:
            raise SetupError("Duplicate prediction key. Check review_queue.")
        seen.add((batch, row))
        should_log = guard == "review"
        if (queued is not None) != should_log or (event is not None) != should_log:
            raise SetupError("Review queue or log mismatch. Run the full Step 6 SQL script.")
        if should_log:
            reason = {"confirm": "CONFIRM_HELD", "review": "MODEL_REVIEW"}.get(model, "OTHER_REVIEW")
            if (reason, model, locale, created) != (event, svm, loc, time):
                raise SetupError("A logged event differs from its prediction. Check Step 6.")
        try:
            cases.append(Case(batch=batches.setdefault(batch, len(batches)+1),
                              row=row, locale=locale, expected=expected,
                              model=model, guarded=guard, event=event))
        except ValueError:
            raise SetupError("Unrecognized labels, locale or row ID in the database.") from None
    reviews = sum(c.guarded == "review" for c in cases)
    if len(cases) != predictions or not (queue == events == reviews):
        raise SetupError("Review totals do not match. Check the migration and log.")
    return tuple(cases)


def mysql_snapshot(user: str) -> tuple[Case, ...]:
    try:
        import mysql.connector as mysql
    except ImportError:
        raise SetupError("Install mysql-connector-python first.") from None
    if not sys.stdin.isatty():
        raise SetupError("Run in an interactive terminal for hidden password input.")
    try:
        with closing(mysql.connect(host="127.0.0.1", port=3306, database=DATABASE,
                user=user, password=getpass("MySQL password (hidden): "),
                connection_timeout=8, charset="utf8mb4", autocommit=False)) as db:
            db.start_transaction(consistent_snapshot=True,
                                 isolation_level="REPEATABLE READ", readonly=True)
            try:
                with db.cursor(buffered=True) as cur:
                    return read_cases(cur)
            finally:
                db.rollback()
    except mysql.Error as err:
        hint = {1045: "Sign-in failed. Check your local MySQL login.",
                1049: "Create amendreplay_db and run the migration.",
                1146: "Missing table or view. Run migration and the Step 6 SQL script.",
                1142: "The account cannot read the required tables.",
                2003: "Check whether the local MySQL server is running."}
        raise SetupError(f"MySQL {err.errno}. " + hint.get(err.errno, "Check Workbench and run Step 6.")) from None


def outcomes(rows, field):
    labels = [(getattr(c, field), c.expected) for c in rows]
    correct = sum(x == y and x != "review" for x, y in labels)
    review = sum(x == "review" for x, _ in labels)
    return Outcomes(correct=correct, review=review, wrong=len(rows)-correct-review,
                    false_confirmations=sum(x == "confirm" and y != "confirm" for x, y in labels))


def summary(rows) -> Summary:
    by_type = Counter(c.event for c in rows)
    return Summary(predictions=len(rows), locales=len({c.locale for c in rows}),
                   batches=len({c.batch for c in rows}), logged=len(rows)-by_type[None],
                   held=by_type["CONFIRM_HELD"], model_review=by_type["MODEL_REVIEW"],
                   valid_confirmations_held=sum(c.event=="CONFIRM_HELD" and c.expected=="confirm" for c in rows),
                   before=outcomes(rows, "model"), after=outcomes(rows, "guarded"))


def selected(rows, locale):
    if locale is None:
        return rows
    found = tuple(c for c in rows if c.locale == locale)
    if not found:
        raise HTTPException(404, "No examples for this locale.")
    return found


def in_group(c, group):
    if group == "wrong":
        return c.guarded != "review" and c.guarded != c.expected
    return group == "all" or c.guarded == "review"


def make_app(cases: tuple[Case, ...], captured: datetime) -> FastAPI:
    app = FastAPI(title="AmendReplay", version="1.0.0", redoc_url=None,
                  description="Local, read-only snapshot of a synthetic multilingual evaluation. "
                  "Restart to refresh. A review is an abstention. No endpoint executes actions.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    locales = sorted({c.locale for c in cases})

    @app.middleware("http")
    async def private_response(request, call_next):
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"})
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = ("default-src 'none'; style-src 'unsafe-inline'; "
                                                           "form-action 'self'; frame-ancestors 'none'")
        return response

    @app.get("/health")
    def health() -> dict:
        """Snapshot checks at startup. This does not probe the live DB."""
        return {"status":"ok", "mode":"read-only snapshot", "captured_utc":captured.isoformat()}

    @app.get("/api/summary")
    def metrics(locale: str | None = Query(None, pattern=LOCALE)) -> Summary:
        """Compare original and guarded predictions. A review is counted separately."""
        return summary(selected(cases, locale))

    @app.get("/api/locales")
    def by_locale() -> dict[str, Summary]:
        """Return one evaluation summary for each locale in this snapshot."""
        return {loc: summary(selected(cases, loc)) for loc in locales}

    @app.get("/api/reviews")
    def reviews(locale: str | None = Query(None, pattern=LOCALE), offset: int = Query(0, ge=0),
                limit: int = Query(50, ge=1, le=100)) -> list[Case]:
        """Review referrals from the verified event log, without the original messages."""
        return [c for c in selected(cases, locale) if c.event][offset:offset+limit]

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard(group: Group = "review", locale: str = Query("", max_length=64),
                  page: int = Query(1, ge=1)):
        rows = selected(cases, locale or None)
        return report(rows, locales, group, locale, page, captured)
    return app


NAMES = {"en-US":"English", "de-DE":"German", "ar-EG":"Arabic", "es-MX":"Spanish",
         "fr-FR":"French", "hi-IN":"Hindi", "ja-JP":"Japanese", "pt-BR":"Portuguese",
         "sw-KE":"Swahili", "ur-Latn-PK":"Roman Urdu", "ur-PK":"Urdu", "zh-Hans-CN":"Chinese"}


def describe(c):
    if c.event == "CONFIRM_HELD":
        return "Valid confirmation held" if c.expected == "confirm" else "False confirmation held"
    if c.event == "MODEL_REVIEW":
        return "Model requested review"
    if c.event:
        return "Referred for review"
    return "Matched expected label" if c.expected == c.guarded else "Incorrect label"


def report(rows, locales, group, locale, page, captured):
    stats = summary(rows)
    a = stats.after
    shown = [c for c in rows if in_group(c, group)]
    pages = max(1, (len(shown)+9)//10)
    if page > pages:
        raise HTTPException(404, "Page outside the current selection.")

    def url(g, n=1):
        return "/?" + escape(urlencode({"group":g, "locale":locale, "page":n}))

    groups = [("review","Review",a.review),("wrong","Errors",a.wrong),("all","All",len(rows))]
    tabs = "".join(f'<a href="{url(g)}" class="{"active" if g==group else ""}">{name} <b>{count}</b></a>'
                   for g, name, count in groups)
    choices = "".join(f'<option value="{loc}" {"selected" if loc==locale else ""}>{NAMES.get(loc,loc)} · {loc}</option>'
                      for loc in locales)
    outcomes_list = [("Correct",a.correct,"green"),("Review",a.review,"gold"),("Wrong",a.wrong,"red")]
    segments = "".join(f'<i class="{color}" style="width:{100*n/len(rows):.5f}%"></i>'
                       for _, n, color in outcomes_list)
    legend = "".join(f'<div><span><i class="{color}"></i>{name}</span><strong>{n}</strong></div>'
                     for name, n, color in outcomes_list)
    body = ""
    for c in shown[(page-1)*10:page*10]:
        style = "pending" if c.event else "ok" if c.expected == c.guarded else "miss"
        body += f"""<tr><td class="mono">{c.batch:02d} / {c.row:02d}</td>
          <td><b>{NAMES.get(c.locale,c.locale)}</b> <small>{c.locale}</small></td>
          <td>{c.expected}</td><td>{c.model}</td>
          <td><span class="pill {style}">{c.guarded}</span></td><td>{describe(c)}</td></tr>"""
    if not body:
        body = '<tr><td colspan="6" class="empty">No cases in this selection. Choose another tab or locale.</td></tr>'
    prev = f'<a href="{url(group,page-1)}">Previous</a>' if page>1 else ""
    nxt = f'<a href="{url(group,page+1)}">Next</a>' if page<pages else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AmendReplay · Review audit</title>
<style>{CSS}</style></head><body>
<header><div class="wrap flex"><div class="brand">
<svg width="34" height="34" viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" rx="10" fill="#103e3b"/>
<path d="M9 15a10 10 0 1 1 1 9M9 9v6h6m-1 4 3 3 6-7" stroke="#a2f1cb" fill="none" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
AmendReplay</div><nav><a href="/api/summary">JSON</a><a class="outline" href="/docs">API docs &#8599;</a></nav></div></header>
<main class="wrap"><div class="flex head"><div>
<div class="eyebrow">SYNTHETIC EVALUATION &nbsp; / &nbsp; LOCAL SNAPSHOT</div>
<h1>Confirmation audit</h1>
<p>{stats.predictions} examples &nbsp;·&nbsp; {stats.locales} locale{"s" if stats.locales != 1 else ""} &nbsp;·&nbsp; {stats.logged} logged for review</p></div>
<form><input type="hidden" name="group" value="{group}">
<select name="locale" aria-label="Filter by locale"><option value="">All locales</option>{choices}</select>
<button>Apply</button></form></div>
<section class="cards"><article class="dark"><h2>False confirmations</h2>
<div class="compare"><div><strong>{stats.before.false_confirmations}</strong>Model</div>
<span aria-label="to">&#8594;</span><div><strong>{a.false_confirmations}</strong>After guard</div></div>
<p>Of {stats.held} confirmations held for review, {stats.valid_confirmations_held} matched the expected label.</p>
</article><article><h2>Guarded outcomes</h2>
<div class="bar" aria-hidden="true">{segments}</div><div class="legend">{legend}</div>
<p>Reviews are counted separately from errors.</p></article></section>
<article class="cases"><div class="flex"><h2>Case explorer</h2><nav>{tabs}</nav></div>
<div class="scroll"><table><thead><tr><th>Batch / row</th><th>Locale</th><th>Expected</th><th>Model</th><th>Guarded</th><th>Outcome</th></tr></thead>
<tbody>{body}</tbody></table></div><div class="flex foot"><span>Page {page} of {pages} · {len(shown)} cases</span><nav>{prev} {nxt}</nav></div></article>
<footer>Read-only snapshot · {captured:%d %b %Y, %H:%M UTC} · Restart the server to refresh. No actions are executed.</footer>
</main></body></html>"""


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f4f6f5;color:#163336;font:15px/1.45 "Segoe UI",Arial,sans-serif}
.wrap{max-width:1160px;padding:0 32px;margin:auto}.flex,.brand,nav,form,.legend span{display:flex;align-items:center;gap:12px}
.flex{justify-content:space-between}header{background:white;border-bottom:1px solid #dfe5e4}header .wrap{height:70px}
.brand{font-size:21px;font-weight:750;letter-spacing:-.7px;gap:10px}a{color:#116a5b;text-decoration:none;font-weight:600}
nav{font-size:14px;gap:18px}a:hover{text-decoration:underline}.outline,button,select{border:1px solid #cad6d4;border-radius:8px;padding:9px 14px;background:white;color:inherit}
.head{margin:32px 0 23px;flex-wrap:wrap}.eyebrow,th{font-size:11px;font-weight:700;letter-spacing:1.4px;color:#51716e}
h1,h2,p{margin:0}h1{letter-spacing:-1.4px;font-size:clamp(29px,4vw,38px);line-height:1.25;margin:5px 0}
h2{font-size:19px;letter-spacing:-.4px}p,.foot,footer{color:#566f70;font-size:14px}button,select{font:inherit;cursor:pointer}
select{max-width:100%;min-width:0}button{background:#12544b;color:white;font-weight:600;border-color:#12544b}button:hover{background:#093a33}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:18px}article{border:1px solid #dbe3e0;border-radius:15px;padding:23px 26px;background:white;box-shadow:0 2px 3px #143a3604}
.dark{background:#103e3b;color:#f5fffb;border-color:#103e3b}.dark p{color:#d2e7df}.compare{display:flex;align-items:center;gap:32px;margin:15px 0 18px}
.compare div{font-size:13px;color:#c6e4db}.compare strong{display:block;font-size:48px;line-height:1.08;color:#fff}.compare div:last-child strong{color:#97efc0}
.compare span{font-size:34px;color:#88bcb2;align-self:flex-start}.bar{height:14px;border-radius:8px;overflow:hidden;display:flex;margin:23px 0 17px}
.green{background:#197a67}.gold{background:#dfa337}.red{background:#cf5a52}.legend{display:grid;grid-template-columns:1fr 1fr 1fr;margin-bottom:13px}
.legend span{color:#4e6768;font-size:14px;gap:7px}.legend i{display:inline-block;width:9px;height:9px;border-radius:3px}.legend strong{font-size:26px;line-height:1.3}
.cases{margin-top:20px;padding:0;overflow:hidden}.cases>.flex{padding:16px 24px;flex-wrap:wrap}.cases nav{gap:5px}
.cases nav a{padding:6px 12px;border-radius:7px;color:#496563}.cases nav b{font-weight:600;padding-left:3px}.cases nav .active{background:#def3eb;color:#115644}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:left;font-size:14px;white-space:nowrap}th,td{padding:13px 15px;border-block:1px solid #e6ebe9}
th{background:#f7f9f8;text-transform:uppercase;font-size:10.5px}tr>:first-child{padding-left:24px}tr>:last-child{padding-right:24px}
tbody tr:hover{background:#f8fbfa}td b{font-weight:600}small,.mono{color:#587070;font:12px/1.4 Consolas,monospace}small{margin-left:5px}
.pill{padding:4px 9px;font-weight:600;border-radius:6px;font-size:13px}.pending{color:#845300;background:#fff0cf}.ok{background:#def3eb;color:#115644}.miss{color:#a93934;background:#fce7e5}
.empty{text-align:center;padding:28px}.foot,footer{font-size:13px}.cases>.foot{padding-block:12px}footer{padding:20px 0 32px}
@media(max-width:790px){.wrap{padding:0 16px}.cards{grid-template-columns:1fr;gap:13px}article{padding:19px}.head{margin:22px 0 16px}
.cases>.flex{padding:14px 16px}.brand{font-size:18px;gap:6px}header nav{gap:12px}header nav a:first-child{display:none}.cases nav a{padding:6px 8px}
form{width:100%;gap:8px}select{flex:1}.cases{margin-top:13px}.compare{margin:11px 0}.legend span{font-size:13px}}
"""


def main():
    parser = argparse.ArgumentParser(description="Serve a private local AmendReplay snapshot")
    parser.add_argument("--user", default="root", help="MySQL login used only for the snapshot")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--check", action="store_true", help="Check MySQL and exit")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    cases = mysql_snapshot(args.user)
    captured = datetime.now(timezone.utc)
    stats = summary(cases)
    print(f"LOG CHECK OK | Predictions {stats.predictions} | Logged {stats.logged} | "
          f"Held {stats.held} | Model review {stats.model_review}")
    if args.check:
        return
    print(f"Dashboard: http://127.0.0.1:{args.port}/")
    print("MySQL disconnected. Press Ctrl+C to stop. Restart to refresh.")
    uvicorn.run(make_app(cases, captured), host="127.0.0.1", port=args.port,
                proxy_headers=False, access_log=False, server_header=False)


if __name__ == "__main__":
    try:
        main()
    except SetupError as error:
        raise SystemExit(f"Stopped. {error}") from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Cancelled.") from None
