import unittest
from query_knowledge import Knowledge
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.k=Knowledge()
    def test_enum(self):
        a=self.k.attribute('NRCellRelation','sCellCandidate'); self.assertEqual(a['constraints']['range']['raw'],'0,1,2'); self.assertEqual(a['referenced_definition']['values']['2'],'ONLY_ALLOWED_FOR_DL')
    def test_readonly(self): self.assertIn('readOnly',self.k.attribute('NRCellDU','operationalState')['flags'])
    def test_search(self): self.assertIn('GNBDU.NRSectorCarrier',self.k.search('NRSectorCarrier'))
    def test_unknown(self):
        with self.assertRaises(ValueError): self.k.resolve('NonexistentMO')
    def test_relation(self): self.assertTrue(self.k.relations('NRCellRelation')['containment'])
    def test_provenance(self): self.assertGreater(self.k.attribute('NRCellRelation','sCellCandidate')['source']['line'],0)
    def test_summary(self):
        for c in self.k.model['classes'].values(): self.assertTrue(set(c['summary']['members_raw'].split(','))<=set(c['attributes'])|set(c['actions']))
    def test_flags(self):
        for c in self.k.model['classes'].values():
            for a in c['attributes'].values():
                for x in a.get('constraints',{}).values(): self.assertEqual(set(a['flags']),set(x['flags']))
if __name__=='__main__': unittest.main()
