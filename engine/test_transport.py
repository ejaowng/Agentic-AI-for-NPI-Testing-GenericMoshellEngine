"""Live-transport write handling, offline: a fake SSH channel replays the Set-confirmation dialogue exactly as printed by
Moshell's other.awk (bldebset_confirmation==1). No network."""
import unittest, re
import live_transport as L

ROOT = 'ManagedElement=N1'; REL = 'A=1,B=x_1'; ATTR = 'someFlag'; CMD = 'lset ^%s,%s$ %s false' % (ROOT, REL, ATTR)
BAR = '=' * 83
def dialogue(attr=ATTR, n=1, mo=REL, warn=''):
    return ('Set %s on following %d MOs ?\n%s\n   18  %s\n%s\n%sSet %s on %d MOs. Are you Sure [y/n] ? ' % (attr, n, BAR, mo, BAR, warn, attr, n))
DONE = '\n' + '=' * 100 + '\nId  MO  someFlag  Result\n   18  B=x_1  false  >>> Set.\n' + '=' * 100 + '\nN1> '

class Chan:
    """Scripted channel: after each send, the next reply becomes readable. None = never answer (hang)."""
    def __init__(self, replies): self.replies = list(replies); self.sent = []; self.buf = ''
    def send(self, s): self.sent.append(s); r = self.replies.pop(0) if self.replies else None; self.buf += r or ''
    def recv_ready(self): return bool(self.buf)
    def recv(self, n): b, self.buf = self.buf, ''; return b.encode()
    def exit_status_ready(self): return False

def lt(replies):
    t = L.LiveTransport.__new__(L.LiveTransport); t._ch = Chan(replies); t.root = ROOT; t.timeout = 1; t.tainted = False
    ev = []; t._ev = ev; return t, (lambda e, x: ev.append((e, x)))

class TransportWrite(unittest.TestCase):
    def test_recognized_confirmation_answered_y(self):
        t, rec = lt([dialogue(), DONE]); out = t.write(CMD, record=rec)
        self.assertEqual(t._ch.sent, [CMD + '\n', 'y\n']); self.assertEqual(t._ev[0], ('send', CMD)); self.assertIn(('answer', 'y'), t._ev)
    def test_no_confirmation_configured(self):
        t, rec = lt([DONE]); t.write(CMD, record=rec); self.assertEqual(t._ch.sent, [CMD + '\n'])
    def test_mismatched_prompts_answered_n(self):
        for bad in (dialogue(attr='otherAttr'), dialogue(n=2), dialogue(mo='A=1,B=x_2')):
            t, rec = lt([bad, DONE])
            with self.assertRaises(RuntimeError): t.write(CMD, record=rec)
            self.assertEqual(t._ch.sent[-1], 'n\n', bad)
    def test_unknown_question_never_answered(self):
        t, rec = lt(['Something else entirely. Proceed [y/n] ? '])     # not the documented dialogue -> no prompt match
        with self.assertRaises(L.PromptTimeout): t.write(CMD, record=rec)
        self.assertEqual(t._ch.sent, [CMD + '\n']); self.assertTrue(t.tainted)
        self.assertTrue(any(e == 'timeout_partial' and 'Proceed' in x for e, x in t._ev))      # partial output preserved
    def test_tainted_session_refuses_further_commands(self):
        t, rec = lt([None]); t.tainted = True
        with self.assertRaises(RuntimeError): t.run('lget ^%s,%s$ ^%s$' % (ROOT, REL, ATTR))
        with self.assertRaises(RuntimeError): t.write(CMD, record=rec)
        self.assertEqual(t._ch.sent, [])
    def test_read_timeout_taints(self):
        t, _ = lt([None])
        with self.assertRaises(L.PromptTimeout): t.run('lget ^%s,%s$ ^%s$' % (ROOT, REL, ATTR))
        self.assertTrue(t.tainted)
    def test_moshell_warning_lines_do_not_block_and_are_recorded(self):
        w = 'Warning: this is a EricssonOnly attribute and should only be modified by Ericsson personnel.\n'
        t, rec = lt([dialogue(warn=w), DONE]); t.write(CMD, record=rec)
        self.assertEqual(t._ch.sent, [CMD + '\n', 'y\n']); self.assertTrue(any(e == 'confirmation_prompt' and 'EricssonOnly' in x for e, x in t._ev))
if __name__ == '__main__': unittest.main()
