import unittest
from runtime_reasoner import RuntimeReasoner
from operational_planner import Planner
from command_generator import Generator
class TestRuntime(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.g=Generator(); cls.release=cls.g.r.k.model['release']; cls.name=cls.g.r.k.resolve('NRCellDU'); cls.r=RuntimeReasoner(Planner(cls.g,{(cls.release,cls.name,'cellBarred'):dict(template='UPDATE_WITH_LOCK',source='synthetic only',reviewed=True)}))
 def setUp(self):
  self.req=dict(operation='update',mo='NRCellDU',ldn='ManagedElement=1,GNBDUFunction=1,NRCellDU=1',attribute='cellBarred',value=1); ref='ManagedElement=1,GNBDUFunction=1,NRSectorCarrier=1'; self.e=dict(live=False,release=self.release,ldn=self.req['ldn'],**{'class':self.name},unique=True,session_id='fixture',preconditions_satisfied=True,original_value=0,administrative_state=1,nRSectorCarrierRef=[ref],reference_targets=[dict(ldn=ref,**{'class':'GNBDU.NRSectorCarrier'},session_id='fixture',unique=True)])
 def run_case(self,**kw): return self.r.evaluate(self.req,dict(self.e,**kw))
 def test_unlocked(self):
  p=self.run_case(); self.assertEqual(p['status'],'PATH_SELECTED',p); self.assertIn('restore_original_state',[s['name'] for s in p['steps']]); self.assertFalse(p['execution_authorized'])
 def test_locked(self):
  p=self.run_case(administrative_state=0); self.assertEqual(p['status'],'PATH_SELECTED'); self.assertNotIn('lock_if_needed',[s['name'] for s in p['steps']])
 def test_no_change(self): self.assertEqual(self.run_case(original_value=1)['status'],'NO_CHANGE')
 def test_transitional(self): self.assertEqual(self.run_case(administrative_state=2)['status'],'BLOCKED')
 def test_missing_ref(self): self.assertEqual(self.run_case(nRSectorCarrierRef=[])['status'],'BLOCKED')
 def test_missing_target(self): self.assertEqual(self.run_case(reference_targets=[])['status'],'BLOCKED')
 def test_multiple(self): self.assertEqual(self.run_case(nRSectorCarrierRef=['a','b'])['status'],'BLOCKED')
 def test_wrong_session(self): self.assertEqual(self.run_case(session_id='other')['status'],'BLOCKED')
 def test_wrong_release(self): self.assertEqual(self.run_case(release='other')['status'],'BLOCKED')
 def test_unknown_precondition(self): self.assertEqual(self.run_case(preconditions_satisfied=None)['status'],'BLOCKED')
 def test_unrecoverable(self): self.assertEqual(self.run_case(original_value=500)['status'],'BLOCKED')
 def test_live_blocked(self): self.assertEqual(self.run_case(live=True)['status'],'BLOCKED')
