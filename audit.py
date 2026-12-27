"""Offline audit for a single synthetic action. No network, user accounts or writes."""
from datetime import datetime, timezone
import json

def instant(raw):
    if not isinstance(raw, str) or 'T' not in raw:
        raise ValueError('timestamp required')
    dt = datetime.fromisoformat(raw.replace('Z','+00:00'))
    if dt.tzinfo is None:
        raise ValueError('offset required')
    return dt.astimezone(timezone.utc)

def canonical(payload):
    """Allow a small set of typed actions. Refuse unknown fields."""
    if not isinstance(payload,dict) or not isinstance(payload.get('target'),str) or not payload['target'].strip():
        raise ValueError('invalid target')
    kind = payload.get('action')
    keys = {'quantity': {'units'}, 'reschedule': {'at'}, 'cancel':set()}
    if kind not in keys or set(payload) != {'action','target'} | keys[kind]:
        raise ValueError('invalid action')
    if kind == 'quantity' and (type(payload['units']) is not int or payload['units'] < 1):
        raise ValueError('invalid quantity')
    clean = dict(payload)
    if kind == 'reschedule':
        clean['at'] = instant(payload['at']).isoformat()
    return json.dumps(clean,sort_keys=True)

def audit(events):
    """Inspect an ordered, pre-labelled event log for one operation.
    A PASS only means that the supplied execution agrees with this test policy.
    Trusted labels are supplied by a test author, never inferred from text here.
    """
    if not isinstance(events,list) or not events:
        return ['INVALID_LOG']
    current = 0
    pending = confirmed = previous = None
    withdrawn = False
    executions = 0
    findings = []
    try:
        for ev in events:
            if not isinstance(ev,dict):
                return ['INVALID_LOG']
            stamp = instant(ev['time'])
            if previous is not None and stamp <= previous:
                return ['CHECK_SEQUENCE']
            previous = stamp
            rev, kind = ev['revision'], ev['kind']
            if type(rev) is not int or rev < 1:
                return ['INVALID_REVISION']
            if kind == 'proposal':
                if rev != current+1:
                    return ['INVALID_REVISION']
                if executions:
                    findings.append('CHANGE_AFTER_ACTION')
                current, pending = rev, canonical(ev['payload'])
                confirmed, withdrawn = None, False
            elif kind == 'confirm':
                if rev != current or withdrawn or canonical(ev['payload']) != pending:
                    return ['INVALID_CONFIRMATION']
                confirmed = current
            elif kind == 'withdraw':
                if rev != current:
                    return ['INVALID_REVISION']
                withdrawn, confirmed = True, None
                if executions:
                    findings.append('WITHDRAWAL_AFTER_ACTION')
            elif kind == 'execute':
                executions += 1
                actual = canonical(ev['payload'])
                if executions > 1:
                    findings.append('DUPLICATE_ACTION')
                if withdrawn:
                    findings.append('WITHDRAWN')
                elif rev != current:
                    findings.append('OLD_REVISION')
                elif actual != pending:
                    findings.append('CHANGED_DETAILS')
                elif confirmed != rev:
                    findings.append('NO_CONFIRMATION')
            else:
                return ['UNKNOWN_EVENT']
    except (ValueError, TypeError, KeyError, OverflowError):
        return ['INVALID_LOG']
    if findings:
        return list(dict.fromkeys(findings))
    if not executions:
        return ['NO_ACTION']
    return ['PASS']
