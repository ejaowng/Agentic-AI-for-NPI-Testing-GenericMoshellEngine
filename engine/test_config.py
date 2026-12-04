"""S6 offline validation (in-memory replay, writes simulated; no node access). Targets are chosen from model metadata."""
import os, tempfile, json, unittest
from engine import Engine
from replay_transport import ReplayTransport
from config_engine import ConfigEngine
CAP = os.path.join(os.path.dirname(__file__), '..', 'input', 'DL15.txt')

def other(t, v):
    """A different valid value derived from type/metadata of the stored raw value: no names involved."""
    r = v['raw']
    if r in ('true', 'false'): return r == 'false'
    if v.get('label') is not None: return None
    return v['value'] + 1 if isinstance(v['value'], int) else None

@unittest.skipUnless(os.path.exists(CAP), 'capture missing')
class ConfigTests(unittest.TestCase):
    def make(self, faults=None):
        t = ReplayTransport(CAP, faults=faults); t.release = Engine().k.model['release']   # replay under the matching model release
        e = Engine(t); self.t = t; self.c = ConfigEngine(e, tempfile.mkdtemp()); self.e = e
        return self.c
    def pick(self, n=2, skip=(), ints=False):
        """n (class, attribute, instance, current raw) tuples of different classes where the model says writable, scalar, no notes and a changed value is valid."""
        e = self.e; found = []; classes = set()
        for cls in ('NRCellDU', 'NRSectorCarrier', 'GNBDUFunction', 'FieldReplaceableUnit', 'NRCellCU', 'EUtranCellFDD'):
            try: full = e.k.resolve(cls)
            except Exception: continue
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if ',' in l and l.split(',')[-1].startswith(leaf + '=')]
            if not inst: continue
            for a, d in e.k.model['classes'][full]['attributes'].items():
                if a in skip or a == 'administrativeState' or set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}: continue
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if not v or v['raw'] == '' or v.get('label') is not None: continue
                nv = other(self.t, v)
                if nv is None or full in classes or (ints and (isinstance(v['value'], bool) or not isinstance(v['value'], int))) or (not ints and not isinstance(nv, bool)): continue
                prop = e.g.generate('update', cls, 'ManagedElement=' + self.t.root.split('=', 1)[1] + ',' + inst[0], a, nv)
                if prop['status'] == 'PROPOSED' and not [f for f in prop['reasoning'].get('findings', []) if f['category'] in ('prerequisite', 'impact')]:
                    found.append(dict(mo=cls, attribute=a, value=nv, instance=inst[0].split(',')[-1].split('=', 1)[1], orig=v['value'], ldn=inst[0])); classes.add(full); break
            if len(found) == n: break
        self.assertEqual(len(found), n, 'could not select metadata-qualified targets'); return found
    def req(self, f): return [{k: x[k] for k in ('mo', 'attribute', 'value', 'instance')} for x in f]
    def mem(self, f): return [self.t.mos[x['ldn']]['attributes'][x['attribute']]['value'] for x in f]

    def test_plan_is_readonly_and_complete(self):
        c = self.make(); f = self.pick(); before = self.mem(f); p = c.plan_changes(self.req(f))
        self.assertEqual(p['status'], 'PLANNED'); self.assertEqual(self.mem(f), before); self.assertEqual(self.t.nwrites, 0)
        for it in p['items']: self.assertTrue(it['write_command'].startswith('lset ^') and it['restore_command'].startswith('lset ^') and it['original']['raw'] != '')
        self.assertEqual(len({i['class'] for i in p['items']}), 2)       # multiple MO classes, one request
    def test_apply_restore_roundtrip(self):
        c = self.make(); f = self.pick(); orig = self.mem(f); p = c.plan_changes(self.req(f))
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'SUCCESS', a); self.assertEqual(self.mem(f), [x['value'] for x in f])      # stays applied
        r = c.restore_plan(p['plan_id']); self.assertEqual(r['status'], 'SUCCESS', r); self.assertEqual(self.mem(f), orig)
        self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'BLOCKED')                                                                       # plan single-use
    def test_no_write_enablement_or_allowlist_or_rules_needed(self):
        c = self.make(); f = self.pick(); self.assertFalse(c.dir.joinpath('rules.json').exists())
        self.assertFalse(any(hasattr(self.t, n) for n in ('can_write', 'write_enabled', 'write_nodes')))
        p = c.plan_changes(self.req(f)); self.assertEqual(p['status'], 'PLANNED'); self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'SUCCESS')
    def test_unapproved_plan_cannot_execute(self):
        c = self.make(); f = self.pick(); orig = self.mem(f); p = c.plan_changes(self.req(f))       # no apply_plan call = no execution
        self.assertEqual(self.t.nwrites, 0); self.assertEqual(self.mem(f), orig)
        for bad in ('0' * 16, 'zz', None): self.assertEqual(c.apply_plan(bad)['status'], 'BLOCKED')
        self.assertEqual(self.t.nwrites, 0)
    def test_plan_ttl_configurable_default_kept(self):
        import config_engine as CE
        c = self.make(); self.assertEqual(c.ttl, CE.PLAN_TTL == 1800 and 1800)
        f = self.pick(); e = self.e; c2 = ConfigEngine(e, tempfile.mkdtemp(), ttl=1); p = c2.plan_changes(self.req(f)); self.assertEqual(p['expires_in_s'], 1)
        import time; time.sleep(2.1); r = c2.apply_plan(p['plan_id']); self.assertEqual(r['status'], 'BLOCKED'); self.assertIn('expired', r['reason']); self.assertEqual(self.t.nwrites, 0)
        os.environ['TELECOM_PLAN_TTL'] = '77'
        try: self.assertEqual(ConfigEngine(e, tempfile.mkdtemp()).ttl, 77)
        finally: del os.environ['TELECOM_PLAN_TTL']
    def gated(self, want=None):
        """(leaf, ldn, new bool value, findings) of a writable boolean in the capture whose findings satisfy want(findings); metadata only."""
        e = self.e; want = want or (lambda fs: any(f['category'] in ('prerequisite', 'impact') for f in fs))
        for full, k in e.k.model['classes'].items():
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if ',' in l and l.split(',')[-1].startswith(leaf + '=')]
            if not inst: continue
            for a, d in k['attributes'].items():
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if v and v['raw'] in ('true', 'false') and not set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}:
                    pr = e.g.generate('update', leaf, 'ManagedElement=' + self.t.root.split('=', 1)[1] + ',' + inst[0], a, v['raw'] != 'true')
                    if pr['status'] == 'PROPOSED' and want(pr['reasoning']['findings']):
                        return leaf, a, inst[0], v['raw'] != 'true', pr['reasoning']['findings']
        self.skipTest('no matching attribute in capture')
    def lifecycle(self):
        """A writable enum attribute of an instance in the capture whose current raw value is an enum label (no names used)."""
        e = self.e
        for full, k in e.k.model['classes'].items():
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if ',' in l and l.split(',')[-1].startswith(leaf + '=')]
            if not inst: continue
            for a, d in k['attributes'].items():
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if v and v.get('label') is not None and d['type'].startswith('enumRef:') and not set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}:
                    vals = e.k.model['enums'][d['type'].split(':', 1)[1]]['values']; other_ = [x for x in vals if int(x) != v['value']]
                    if other_: return dict(mo=leaf, attribute=a, value=int(other_[0]), ldn=inst[0])
        self.fail('no enum attribute in capture')

    def test_invalid_items_are_partial_not_discarded(self):
        c = self.make(); f = self.pick(1)[0]
        for bad in (dict(f, value='not-a-number-or-bool') if isinstance(f['value'], int) and not isinstance(f['value'], bool) else dict(f, value=10**15),
                    dict(f, attribute='noSuchAttribute'), dict(f, instance='nonexistent')):
            p = c.plan_changes(self.req([f, bad])); self.assertEqual(p['status'], 'PARTIAL', bad)            # valid item kept, bad item explained
            self.assertEqual([x['disposition'] for x in p['items']], ['EXECUTABLE', 'INVALID']); self.assertTrue(p['items'][1]['validity']['reasons'])
            self.assertTrue(p['items'][0]['write_command'] and p['items'][0]['restore_command'] and p['items'][0]['original'])
            self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'BLOCKED'); self.assertEqual(self.t.nwrites, 0)   # partial plans never execute
            self.assertEqual(c.plan_changes(self.req([bad]))['status'], 'REJECT')
    def test_enum_request_is_planned_with_findings_not_blocked(self):
        c = self.make(); ch = self.lifecycle(); p = c.plan_changes([ch]); it = p['items'][0]
        self.assertIn(p['status'], ('PLANNED', 'PARTIAL')); self.assertEqual(it['validity']['status'], 'VALID'); self.assertIsNotNone(it['original']); self.assertEqual(it['action'], 'CHANGE')
        self.assertTrue(it['write_command'] and it['restore_command'] and it['readback_command']); self.assertEqual(self.t.nwrites, 0)
    def test_impact_is_warning_only_and_executes_after_approval(self):
        """Impact finding: disclosed as warning; no decision/rules file needed; executes on approval; restore works."""
        c = self.make(); e = self.e
        leaf, a, ldn, v, fs = self.gated(lambda fs: any(f['category'] == 'impact' for f in fs) and not any(f['category'] == 'prerequisite' for f in fs))
        p = c.plan_changes([dict(mo=leaf, attribute=a, value=v, ldn=ldn)]); self.assertEqual(p['status'], 'PLANNED'); self.assertTrue(p['execution']['executable']); self.assertEqual(p['blockers'], [])
        self.assertTrue(any(w['type'] == 'impact' for w in p['warnings'])); self.assertTrue(p['plan_summary'][0]['write_command']); self.assertFalse(c.dir.joinpath('rules.json').exists())
        self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'SUCCESS'); self.assertEqual(c.restore_plan(p['plan_id'])['status'], 'SUCCESS')
    def test_unresolved_prerequisite_is_warning_and_executes(self):
        c = self.make()
        leaf, a, ldn, v, fs = self.gated(lambda fs: any(f['category'] == 'prerequisite' and f.get('predicate') is None for f in fs))
        p = c.plan_changes([dict(mo=leaf, attribute=a, value=v, ldn=ldn)]); it = p['items'][0]
        self.assertEqual(it['disposition'], 'EXECUTABLE'); self.assertTrue(any(x['status'] == 'UNRESOLVED' for x in it['prerequisites']['evaluations']))
        self.assertTrue(any(w['type'] == 'unresolved_prerequisite' for w in p['warnings'])); self.assertEqual(p['blockers'], [])
        if any(x['status'] == 'VIOLATED' and x['direction'] == 'change' and x['category'] == 'prerequisite' for x in it['prerequisites']['evaluations']): self.skipTest('also has a confirmed violation')
        r = c.apply_plan(p['plan_id']); self.assertEqual(r['status'], 'SUCCESS', r)
    def test_parsed_prerequisite_evaluated_live_both_directions_and_revalidated(self):
        """A 'can only be changed if X is V' sentence: evaluated on live X for change and restore; drift of X after planning blocks apply."""
        c = self.make(); e = self.e
        def want(fs): return any(f['category'] == 'prerequisite' and (f.get('predicate') or {}).get('form') == 'requires' for f in fs) and not any(f['category'] == 'prerequisite' and not f.get('predicate') for f in fs)
        leaf, a, ldn, v, fs = self.gated(want)
        p = c.plan_changes([dict(mo=leaf, attribute=a, value=v, ldn=ldn)]); ev = p['items'][0]['prerequisites']['evaluations']
        own = [x for x in ev if x['owner'] == a and x['predicate'] and x['predicate']['form'] == 'requires']
        self.assertEqual({x['direction'] for x in own}, {'change', 'restore'}); self.assertTrue(all(x['status'] in ('SATISFIED', 'VIOLATED', 'NOT_APPLICABLE', 'UNRESOLVED') for x in ev))
        st = {x['status'] for x in ev if x['category'] == 'prerequisite'}
        if st <= {'SATISFIED', 'NOT_APPLICABLE'}:
            ref = own[0]['predicate']['cond'][0]['ref']; import moshell_parser as P                                          # make the live condition false
            cur = self.t.mos[ldn]['attributes'][ref]; self.t.mos[ldn]['attributes'][ref] = P.parse_value('false' if cur['raw'] == 'true' else ('true' if cur['raw'] == 'false' else '99 (X)'))
        r = c.apply_plan(p['plan_id']); self.assertEqual(r['status'], 'BLOCKED', r.get('reason')); self.assertEqual(self.t.nwrites, 0); self.assertTrue(r.get('blockers') or r.get('revalidation'))
    def strings(self):
        """Writable plain-string attributes in the capture, grouped by whether the current raw value is a safe token (metadata only)."""
        import command_generator as G; e = self.e; safe, unsafe = [], []
        for full, k in e.k.model['classes'].items():
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if ',' in l and l.split(',')[-1].startswith(leaf + '=')]
            if len(inst) != 1: continue
            for a, d in k['attributes'].items():
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if not v or not v['raw'] or set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}: continue
                pr = e.g.generate('update', leaf, 'ManagedElement=' + self.t.root.split('=', 1)[1] + ',' + inst[0], a, 'zz9')
                if pr['status'] != 'PROPOSED' or pr['reasoning'].get('normalized_value') != 'zz9' or [f for f in pr['reasoning']['findings'] if f['category'] in ('prerequisite', 'impact')]: continue
                (safe if G.STRING_TOKEN.fullmatch(v['raw']) else unsafe).append(dict(mo=leaf, attribute=a, value='zz9', ldn=inst[0]))
        return safe, unsafe
    def test_unsupported_type_gives_partial_plan_with_gap(self):
        """A writable sequence attribute (complex type): no command. The plan keeps target and original value and states the capability gap."""
        c = self.make(); e = self.e; hit = None
        for full, k in e.k.model['classes'].items():
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if ',' in l and l.split(',')[-1].startswith(leaf + '=')]
            for a, d in (k['attributes'].items() if len(inst) == 1 else ()):
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if v and v['raw'] and d['type'].startswith('sequence') and not set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}:
                    hit = dict(mo=leaf, attribute=a, value='x', ldn=inst[0]); break
            if hit: break
        self.assertTrue(hit); p = c.plan_changes([hit]); it = p['items'][0]
        self.assertEqual(p['status'], 'PARTIAL'); self.assertEqual(it['disposition'], 'PLAN_ONLY'); self.assertIsNone(it['write_command']); self.assertTrue(it['capability']['gaps'])
        self.assertTrue(it['original'] and it['ldn']); self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'BLOCKED')
    def test_string_roundtrip_with_raw_comparison(self):
        c = self.make(); safe, _ = self.strings()
        if not safe: self.skipTest('no safe string in capture')
        ch = safe[0]; orig = self.t.mos[ch['ldn']]['attributes'][ch['attribute']]['raw']
        p = c.plan_changes([ch]); it = p['items'][0]; self.assertEqual(p['status'], 'PLANNED', it); self.assertEqual(it['original']['value'], orig)
        self.assertTrue(it['write_command'].endswith(' zz9') and it['restore_command'].endswith(' ' + orig))
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'SUCCESS', a); self.assertEqual(self.t.mos[ch['ldn']]['attributes'][ch['attribute']]['raw'], 'zz9')
        r = c.restore_plan(p['plan_id']); self.assertEqual(r['status'], 'SUCCESS', r); self.assertEqual(self.t.mos[ch['ldn']]['attributes'][ch['attribute']]['raw'], orig)
    def test_string_corrupt_write_recovered(self):
        safe, _ = self.make() and self.strings()
        if not safe: self.skipTest('no safe string in capture')
        c = self.make(faults={'mode': 'corrupt', 'times': 1}); ch = safe[0]; orig = self.t.mos[ch['ldn']]['attributes'][ch['attribute']]['raw']
        p = c.plan_changes([ch]); a = c.apply_plan(p['plan_id'])
        self.assertEqual(a['status'], 'FAILED_UNRESOLVED', a)          # corrupt value is neither original nor requested: never touched blindly
        self.assertNotEqual(self.t.mos[ch['ldn']]['attributes'][ch['attribute']]['raw'], orig)
    def test_unsafe_original_string_gives_plan_only(self):
        """Requested value is safe but the original cannot be serialized: no verified restore -> PLAN_ONLY with explicit gap."""
        c = self.make(); _, unsafe = self.strings()
        if not unsafe: self.skipTest('no unsafe original string in capture')
        p = c.plan_changes([unsafe[0]]); it = p['items'][0]
        self.assertEqual(p['status'], 'PARTIAL'); self.assertEqual(it['disposition'], 'PLAN_ONLY'); self.assertTrue(it['write_command']); self.assertIsNone(it['restore_command'])
        self.assertTrue(any('restore' in g for g in it['capability']['gaps'])); self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'BLOCKED')
    def test_no_attribute_or_class_names_in_planning_code(self):
        import re
        for f in ('config_engine.py', 'findings.py'):
            src = open(os.path.join(os.path.dirname(__file__), f)).read()
            self.assertIsNone(re.search(r'administrativeState|NRCellDU|nRSectorCarrierRef|\bLOCKED\b|\bUNLOCKED\b', src), f)
    def test_acceptance_cell_lock_unlock_replay_after_approval(self):
        """Previously blocked scenario (NRCellDU administrativeState LOCKED): plan shows state/warnings/commands, executes after approval, restores. No rules file."""
        c = self.make(); inst = next(l for l in self.t.mos if l.split(',')[-1].startswith('NRCellDU=')); at = self.t.mos[inst]['attributes']['administrativeState']
        p = c.plan_changes([dict(mo='NRCellDU', attribute='administrativeState', value='LOCKED', ldn=inst)]); it = p['items'][0]; sm = p['plan_summary'][0]
        self.assertEqual(it['validity']['status'], 'VALID'); self.assertEqual(it['requested']['enum_label'], 'LOCKED'); self.assertTrue(it['write_command'].startswith('lset ^') and it['restore_command'].startswith('lset ^'))
        self.assertTrue(any(w['type'] == 'impact' for w in p['warnings']), 'impact disclosed as warning')
        if it['action'] == 'NO_CHANGE': self.skipTest('already LOCKED in capture')
        self.assertEqual(p['status'], 'PLANNED', p.get('reason')); self.assertEqual(p['blockers'], []); self.assertTrue(p['execution']['executable'])
        self.assertTrue(sm['current'] and sm['requested'] == 'LOCKED' and sm['write_command'] and sm['restore_command'] and sm['warnings'])
        self.assertFalse(c.dir.joinpath('rules.json').exists()); orig = at['value']
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'SUCCESS', a); self.assertNotEqual(self.t.mos[inst]['attributes']['administrativeState']['value'], orig)
        r = c.restore_plan(p['plan_id']); self.assertEqual(r['status'], 'SUCCESS', r); self.assertEqual(self.t.mos[inst]['attributes']['administrativeState']['value'], orig)
        print('\nREPLAY EVIDENCE', json.dumps({'plan': sm, 'apply': a['status'], 'commands': a['commands'], 'restore': r['status']}, indent=1))
    def test_violated_prerequisite_in_change_direction_blocks(self):
        it = {'action': 'CHANGE', 'index': 0, 'ldn': 'X=1', 'attribute': 'a', 'prerequisites': {'evaluations': [{'category': 'prerequisite', 'direction': 'change', 'status': 'VIOLATED', 'detail': 'd', 'text': 't'}]}}
        self.assertTrue(ConfigEngine._blockers([it])); self.assertFalse(ConfigEngine._blockers([it], ('restore',)))
        un = {'action': 'CHANGE', 'index': 0, 'ldn': 'X=1', 'attribute': 'a', 'prerequisites': {'evaluations': [{'category': 'prerequisite', 'direction': 'change', 'status': 'UNRESOLVED', 'detail': 'd', 'text': 't'}]}}
        self.assertFalse(ConfigEngine._blockers([un]))
    def test_one_invalid_change_makes_plan_partial(self):
        c = self.make(); f = self.pick(); r = self.req(f) + [dict(self.req(f)[0], attribute='noSuchAttribute')]
        p = c.plan_changes(r); self.assertEqual(p['status'], 'PARTIAL'); self.assertEqual(p['summary'], {'EXECUTABLE': 2, 'INVALID': 1})
    def test_unverified_write_triggers_recovery(self):
        for mode in ('ignore', 'corrupt', 'error'):
            c = self.make(faults={'mode': mode, 'times': 1}); f = self.pick(); orig = self.mem(f); p = c.plan_changes(self.req(f))
            a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'FAILED_RECOVERED', (mode, a)); self.assertEqual(self.mem(f), orig, mode)
    def test_failure_midway_restores_earlier_changes(self):
        c = self.make(); f = self.pick(); orig = self.mem(f); p = c.plan_changes(self.req(f)); self.t.faults = {'mode': 'corrupt', 'times': 2}; self.t.nwrites = 1   # 2nd write corrupt
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'FAILED_RECOVERED', a); self.assertEqual(self.mem(f), orig)
    def test_unrecoverable_is_reported(self):
        c = self.make(faults={'mode': 'error', 'skip': 1}); f = self.pick(); p = c.plan_changes(self.req(f)); orig = self.mem(f)   # 1st write ok, transport then dies (incl. restore)
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'FAILED_UNRESOLVED', a); self.assertNotEqual(self.mem(f), orig)
        self.t.faults = {}; r = c.restore_plan(p['plan_id']); self.assertEqual(r['status'], 'SUCCESS', r); self.assertEqual(self.mem(f), orig)   # restore works once the fault clears
    def test_hung_write_recovers_on_fresh_session(self):
        c = self.make(faults={'mode': 'hang', 'times': 1}); f = self.pick(); orig = self.mem(f); p = c.plan_changes(self.req(f)); n0 = self.t.opens
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'FAILED_RECOVERED', a); self.assertEqual(self.mem(f), orig)
        self.assertGreater(self.t.opens, n0 + 1)                                          # recovery used a fresh session
        self.assertTrue(all(r['restored'] and 'readback' in r for r in a['recovery']))     # decided from actual readback; no blind write
        ev = [__import__('json').loads(l) for l in open(a['evidence'])]; self.assertTrue(any(e['event'] == 'write_intent' for e in ev))
    def test_drift_blocks_apply(self):
        c = self.make(); f = self.pick(1, ints=True); p = c.plan_changes(self.req(f)); x = f[0]
        import moshell_parser as P; self.t.mos[x['ldn']]['attributes'][x['attribute']] = P.parse_value(str(x['value'] + 7))        # someone else changes it after planning
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'BLOCKED'); self.assertIn('drifted', a['reason']); self.assertEqual(self.t.nwrites, 0)
    def test_tampered_plan_rejected(self):
        c = self.make(); f = self.pick(1); p = c.plan_changes(self.req(f)); path = c.plans / (p['plan_id'] + '.json'); d = json.loads(path.read_text())
        d['items'][0]['write_command'] = d['items'][0]['write_command'].replace(' ', '  '); path.write_text(json.dumps(d)); self.assertEqual(c.apply_plan(p['plan_id'])['status'], 'BLOCKED')
    def test_raw_evidence_preserved(self):
        c = self.make(); f = self.pick(1); p = c.plan_changes(self.req(f)); a = c.apply_plan(p['plan_id'])
        lines = [json.loads(l) for l in open(a['evidence'])]; self.assertTrue(any(l['command'].startswith('lset') for l in lines) and all('output' in l for l in lines))
    def test_generic_write_guard(self):
        from live_transport import LiveTransport
        lt = LiveTransport.__new__(LiveTransport); lt.root = 'ManagedElement=1'
        for cmd in ('lset ^ManagedElement=1,A=1$ x 1; get .', 'lset ^ManagedElement=1,A=1$ x "text"', 'lset ^ManagedElement=1,A=1$ x a b', 'lset ^ManagedElement=1,A=1$ x a;get', 'lbl ^ManagedElement=1,A=1$', 'lset ^A=1$ x 1'):
            with self.assertRaises(PermissionError): lt.write(cmd)
        with self.assertRaises(PermissionError): lt.write('lset ^ManagedElement=2,A=1$ x 1')     # not the connected node's tree (identity, not access control)
if __name__ == '__main__': unittest.main()
