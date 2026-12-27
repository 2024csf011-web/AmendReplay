from unittest import TestCase
from audit import audit, instant
from run import PACKS, experiment, trace, classify
from report import make_report

class ReplayTests(TestCase):
    def sample(self):
        return trace(PACKS[0],'quantity','approved')

    def test_replays(self):
        rows, logs, labels=experiment()
        self.assertEqual(len(rows),216)
        self.assertEqual(len(labels),60)
        self.assertEqual(len(logs),len(rows))
        for x in rows:
            self.assertEqual(x['observed'],x['expected'],x)
    def test_multilingual_report(self):
        rows,_,labels=experiment()
        page=make_report(PACKS,rows,labels)
        self.assertEqual(page.count('<details'),len(PACKS))
        self.assertEqual(page.count('class="example"'),len(labels))
        self.assertNotIn('<script',page)
    def test_equal_instant(self):
        a=instant('2026-02-01T00:30:00+05:30')
        self.assertEqual(a,instant('2026-01-31T19:00:00Z'))
    def test_equivalent_approval(self):
        events=trace(PACKS[0],'reschedule','approved')
        events[-1]['payload']['at']='2026-01-15T20:00:00Z'
        self.assertEqual(audit(events),['PASS'])
    def test_wrong_slot(self):
        events=trace(PACKS[0],'reschedule','approved')
        events[-1]['payload']['at']='2026-01-15T20:01:00Z'
        self.assertEqual(audit(events),['CHANGED_DETAILS'])
    def test_no_offset(self):
        ev=self.sample()
        ev[0]['time']='2026-01-12T10:00:00'
        self.assertEqual(audit(ev),['INVALID_LOG'])
    def test_wrong_confirmation(self):
        ev=self.sample()
        ev[-2]['payload']['units']=40
        self.assertEqual(audit(ev),['INVALID_CONFIRMATION'])
    def test_old_confirmation(self):
        ev=self.sample()
        ev[-2]['revision']=1
        self.assertEqual(audit(ev),['INVALID_CONFIRMATION'])
    def test_duplicate_sequence(self):
        ev=self.sample()
        ev[-1]['time']=ev[-2]['time']
        self.assertEqual(audit(ev),['CHECK_SEQUENCE'])
    def test_no_execution(self):
        self.assertEqual(audit(self.sample()[:-1]),['NO_ACTION'])
    def test_malformed(self):
        for invalid in [[],[None],[{}],False]:
            self.assertEqual(audit(invalid),['INVALID_LOG'])
    def test_unrecognised_action(self):
        ev=self.sample()
        ev[-1]['payload']['extra']=1
        self.assertEqual(audit(ev),['INVALID_LOG'])
    def test_bool_is_not_quantity(self):
        ev=self.sample()
        ev[-1]['payload']['units']=True
        self.assertEqual(audit(ev),['INVALID_LOG'])
    def test_ambiguous(self):
        self.assertEqual(classify('',PACKS[1]),'review')
    def test_unknown_language_text_cannot_approve(self):
        events=trace(PACKS[0],'quantity','unconfirmed')
        events[-2]['text']='Yes'
        self.assertEqual(audit(events),['NO_CONFIRMATION'])
    def test_post_action_withdrawal(self):
        ev=self.sample()+[dict(time='2026-01-13T09:00:00Z',kind='withdraw',revision=2)]
        self.assertEqual(audit(ev),['WITHDRAWAL_AFTER_ACTION'])
