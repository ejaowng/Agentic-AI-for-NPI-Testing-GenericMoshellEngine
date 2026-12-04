import unittest, os, json
from engine import Engine
from replay_transport import ReplayTransport
import moshell_parser as P
from engine_mcp import EngineServer
CAP = os.path.join(os.path.dirname(__file__), '..', 'input', 'DL15.txt')
HAVE = os.path.exists(CAP)

SAMPLE = ("=" * 100 + "\n3 Equipment=1,FieldReplaceableUnit=X\n" + "=" * 100 + "\nadministrativeState                  1 (UNLOCKED)\nuserLabel\nreservedBy                           [2] =\n >>> reservedBy = A=1\n >>> reservedBy = B=1\n")

class ParserTests(unittest.TestCase):
    def test_get(self):
        m = P.parse_get(SAMPLE)[0]
        self.assertEqual(m['ldn'], 'Equipment=1,FieldReplaceableUnit=X'); self.assertEqual(m['attributes']['administrativeState']['label'], 'UNLOCKED')
        self.assertEqual(len(m['attributes']['reservedBy']['items']), 2)
    def test_pr(self): self.assertEqual(P.parse_pr('1 A=1\n2 A=1,B=2\n'), ['A=1', 'A=1,B=2'])
    def test_error(self): self.assertTrue(P.has_error('ERROR: x'))

class EngineOffline(unittest.TestCase):
    def test_knowledge_tools(self):
        e = Engine(); self.assertTrue(e.describe_mo('NRCellDU')['addressable']); self.assertIn('cellBarred', [a['name'] for a in e.list_attributes('NRCellDU')['attributes']])
        self.assertIn('GNBDU.NRCellDU', e.list_children('GNBDUFunction')['children'])
    def test_no_transport_blocked(self): self.assertEqual(Engine().read_attributes('NRCellDU', ['cellBarred'])['status'], 'BLOCKED')

@unittest.skipUnless(HAVE, 'input/DL15.txt not present')
class EngineReplay(unittest.TestCase):
    @classmethod
    def setUpClass(c): c.t = ReplayTransport(CAP)
    def eng(self, override=True): return Engine(ReplayTransport(CAP), replay_release_override=override)
    def test_release_mismatch_blocked_by_default(self):
        r = self.eng(False).read_attributes('NRCellDU', ['cellBarred']); self.assertEqual(r['status'], 'BLOCKED'); self.assertEqual(len(r['commands']), 0)
    def test_generic_classes(self):
        for mo, a in (('NRCellDU', 'cellBarred'), ('NRSectorCarrier', 'configuredMaxTxPower'), ('FieldReplaceableUnit', 'administrativeState')):
            r = self.eng().read_attributes(mo, [a]); self.assertEqual(r['status'], 'SUCCESS', r); self.assertTrue(r['results'] and all(a in x['attributes'] for x in r['results']))
    def test_unknown_attribute_rejected(self): self.assertEqual(self.eng().read_attributes('NRCellDU', ['noSuchAttr'])['status'], 'BLOCKED')
    def test_only_read_commands(self):
        r = self.eng().read_attributes('NRCellDU', ['cellBarred']); self.assertTrue(all(c.split()[0] in ('lt', 'pr', 'lpr', 'lget') for c in r['commands']))
    def test_root_class_known_limit(self): self.assertEqual(self.eng().read_attributes('ManagedElement', ['managedElementType'])['status'], 'BLOCKED')  # M3 cannot address root MO (documented)
    def test_mcp_end_to_end(self):
        s = EngineServer(self.eng()); s.handle(dict(jsonrpc='2.0', id=1, method='initialize', params={'protocolVersion': '2025-03-26'})); s.handle(dict(jsonrpc='2.0', method='notifications/initialized'))
        names = [t['name'] for t in s.handle(dict(jsonrpc='2.0', id=2, method='tools/list'))['result']['tools']]; self.assertIn('read_attributes', names); self.assertEqual(len(names), 13)
        r = s.handle(dict(jsonrpc='2.0', id=3, method='tools/call', params={'name': 'read_attributes', 'arguments': {'mo': 'NRCellDU', 'attributes': ['cellBarred'], 'name_filter': '0001_10'}}))['result']
        self.assertFalse(r['isError']); self.assertEqual(json.loads(r['content'][0]['text'])['results'][0]['attributes']['cellBarred']['label'], 'NOT_BARRED')
if __name__ == '__main__': unittest.main()
