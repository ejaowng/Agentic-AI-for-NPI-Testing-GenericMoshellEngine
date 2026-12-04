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
    def make(self, writable=True, faults=None):
        t = ReplayTransport(CAP, writable=writable, faults=faults); t.release = Engine().k.model['release']   # replay under the matching model release
        e = Engine(t); self.t = t; self.c = ConfigEngine(e, tempfile.mkdtemp()); self.e = e
        return self.c
    def pick(self, n=2, skip=(), ints=False):
        """n (class, attribute, instance, current raw) tuples of different classes where the model says writable, scalar, no notes and a changed value is valid."""
        e = self.e; found = []; classes = set()
        for cls in ('NRCellDU', 'NRSectorCarrier', 'GNBDUFunction', 'FieldReplaceableUnit', 'NRCellCU', 'EUtranCellFDD'):
            try: full = e.k.resolve(cls)
            except Exception: continue
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if l.split(',')[-1].startswith(leaf + '=')]
            if not inst: continue
            for a, d in e.k.model['classes'][full]['attributes'].items():
                if a in skip or a == 'administrativeState' or set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}: continue
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if not v or v['raw'] == '' or v.get('label') is not None: continue
                nv = other(self.t, v)
                if nv is None or full in classes or (ints and (isinstance(v['value'], bool) or not isinstance(v['value'], int))): continue
                prop = e.g.generate('update', cls, 'ManagedElement=' + self.t.root.split('=', 1)[1] + ',' + inst[0], a, nv)
                if prop['status'] == 'PROPOSED' and not prop['reasoning'].get('operational_notes'):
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
    def test_writes_disabled_by_default(self):
        c = self.make(writable=False); f = self.pick(); p = c.plan_changes(self.req(f)); orig = self.mem(f)
        a = c.apply_plan(p['plan_id']); self.assertEqual(a['status'], 'BLOCKED'); self.assertEqual(self.mem(f), orig); self.assertEqual(self.t.nwrites, 0)
    def test_invalid_value_unknown_attr_ambiguous_and_lifecycle_blocked(self):
        c = self.make(); f = self.pick(1)[0]
        for bad in (dict(f, value='not-a-number-or-bool') if isinstance(f['value'], int) and not isinstance(f['value'], bool) else dict(f, value=10**15),
                    dict(f, attribute='noSuchAttribute'), dict(f, instance='nonexistent'), dict(f, attribute='administrativeState', value=0)):
            p = c.plan_changes(self.req([bad])); self.assertEqual(p['status'], 'BLOCKED', bad); self.assertNotIn('plan_id', p)
    def test_attribute_with_operational_notes_blocked_without_reviewed_rule(self):
        c = self.make(); e = self.e; hit = None
        for full, k in e.k.model['classes'].items():
            leaf = full.rsplit('.', 1)[-1]; inst = [l for l in self.t.mos if l.split(',')[-1].startswith(leaf + '=')]
            if not inst: continue
            for a, d in k['attributes'].items():
                v = self.t.mos[inst[0]]['attributes'].get(a)
                if v and v['raw'] in ('true', 'false') and not set(d['flags']) & {'readOnly', 'restricted', 'key', 'preliminary'}:
                    pr = e.g.generate('update', leaf, 'ManagedElement=' + self.t.root.split('=', 1)[1] + ',' + inst[0], a, v['raw'] != 'true')
                    if pr['status'] == 'PROPOSED' and pr['reasoning'].get('operational_notes'): hit = (leaf, a, inst[0].split(',')[-1].split('=', 1)[1], v['raw'] != 'true'); break
            if hit: break
        self.assertTrue(hit); ch = [dict(mo=hit[0], attribute=hit[1], value=hit[3], instance=hit[2])]
        p = c.plan_changes(ch); self.assertEqual(p['status'], 'BLOCKED'); self.assertIn('Operational notes', p['blocked_items'][0]['reason'])
        rel = e.k.model['release']; cls = e.k.resolve(hit[0]); json.dump({'%s|%s|%s' % (rel, cls, hit[1]): {'reviewed': True, 'source': 'unit-test'}}, open(c.rules_path, 'w'))
        self.assertEqual(c.plan_changes(ch)['status'], 'PLANNED')      # a reviewed rule releases the block
    def test_one_blocked_change_blocks_whole_plan(self):
        c = self.make(); f = self.pick(); r = self.req(f) + [dict(self.req(f)[0], attribute='noSuchAttribute')]
        self.assertEqual(c.plan_changes(r)['status'], 'BLOCKED')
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
        lt = LiveTransport.__new__(LiveTransport); lt.write_enabled = False; lt.write_nodes = set(); lt.root = 'ManagedElement=1'
        for cmd in ('lset ^ManagedElement=1,A=1$ x 1', 'lset ^A=1$ x 1; get .', 'lset ^ManagedElement=1,A=1$ x "text"', 'lbl ^ManagedElement=1,A=1$'):
            with self.assertRaises(PermissionError): lt.write(cmd)
        lt.write_enabled = True; lt.write_nodes = {'ManagedElement=1'}
        with self.assertRaises(PermissionError): lt.write('lset ^ManagedElement=2,A=1$ x 1')     # other node tree
if __name__ == '__main__': unittest.main()
