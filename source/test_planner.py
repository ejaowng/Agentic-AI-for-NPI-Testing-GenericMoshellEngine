import unittest
from operational_planner import Planner
from command_generator import Generator
class TestPlanner(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.g=Generator(); cls.release=cls.g.r.k.model['release']
 def req(self): return dict(operation='update',mo='NRCellRelation',ldn='ManagedElement=1,GNBCUCPFunction=1,NRCellCU=1,NRCellRelation=2',attribute='sCellCandidate',value='ALLOWED')
 def test_read(self): self.assertEqual(Planner(self.g).plan('discover','NRCellDU')['template'],'READ')
 def test_unknown_rule(self): self.assertEqual(Planner(self.g).plan(**self.req())['status'],'BLOCKED')
 def test_invalid(self): self.assertEqual(Planner(self.g).plan(**dict(self.req(),value=500))['status'],'REJECT')
 def test_direct(self):
  p=Planner(self.g,{(self.release,'GNBCUCP.NRCellRelation','sCellCandidate'):dict(template='UPDATE_DIRECT',source='synthetic test only',reviewed=True)}).plan(**self.req()); self.assertEqual(p['status'],'PLANNED'); self.assertFalse(p['execution_authorized']); self.assertEqual(p['steps'][-1]['name'],'verify_value'); self.assertFalse(p['recovery']['implemented'])
 def test_unreviewed(self): self.assertEqual(Planner(self.g,{(self.release,'GNBCUCP.NRCellRelation','sCellCandidate'):dict(template='UPDATE_DIRECT',source='test')}).plan(**self.req())['status'],'BLOCKED')
 def test_wrong_release(self): self.assertEqual(Planner(self.g).plan(**dict(self.req(),release='other'))['status'],'REJECT')
 def test_lock_template(self):
  req=dict(operation='update',mo='NRCellDU',ldn='ManagedElement=1,GNBDUFunction=1,NRCellDU=1',attribute='cellBarred',value=1); name=self.g.r.k.resolve('NRCellDU'); p=Planner(self.g,{(self.release,name,'cellBarred'):dict(template='UPDATE_WITH_LOCK',source='synthetic test only',reviewed=True)}).plan(**req); self.assertEqual(p['status'],'PLANNED',p['reason']); self.assertIn('lock_if_needed',[s['name'] for s in p['steps']]); self.assertEqual(p['steps'][-1]['name'],'verify_original_state'); self.assertFalse(p['execution_authorized'])
