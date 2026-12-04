import unittest
from recovery import RecoveryEngine,FixtureNode
import test_runtime

class TestRecovery(unittest.TestCase):
 @classmethod
 def setUpClass(cls): test_runtime.TestRuntime.setUpClass()
 def setUp(self):
  f=test_runtime.TestRuntime(); f.setUp(); self.req=f.req; self.e=f.e; self.engine=RecoveryEngine(f.r)
 def case(self,faults=None,**kw):
  n=FixtureNode(dict(self.e,**kw),faults); return self.engine.run(self.req,n),n
 def test_success(self):
  r,n=self.case(); self.assertEqual(r['status'],'SUCCESS'); self.assertEqual((n.value,n.state),(1,1))
 def test_before_write(self):
  r,n=self.case({'modify':'before'}); self.assertEqual(r['status'],'FAILED_RECOVERED'); self.assertEqual((n.value,n.state),(0,1))
 def test_after_write(self):
  r,n=self.case({'modify':'after'}); self.assertEqual(r['status'],'FAILED_RECOVERED'); self.assertEqual((n.value,n.state),(0,1))
 def test_ignored_write(self): self.assertEqual(self.case({'modify':'ignored'})[0]['status'],'FAILED_RECOVERED')
 def test_recovery_failure(self): self.assertEqual(self.case({'modify':'after','recovery_value':'before'})[0]['status'],'FAILED_UNRESOLVED')
 def test_reconcile_failure(self): self.assertEqual(self.case({'modify':'after','reconcile':'unavailable'})[0]['status'],'FAILED_UNRESOLVED')
 def test_final_failure(self): self.assertEqual(self.case({'final':'unavailable'})[0]['status'],'FAILED_RECOVERED')
 def test_locked(self):
  r,n=self.case({'modify':'after'},administrative_state=0); self.assertEqual(r['status'],'FAILED_RECOVERED'); self.assertEqual(n.state,0); self.assertNotIn('recovery_restore_state',n.events)
 def test_no_change(self): self.assertEqual(self.case(original_value=1)[0]['status'],'NO_CHANGE')
 def test_live_blocked(self): self.assertEqual(self.case(live=True)[0]['status'],'BLOCKED')
 def test_initial_failure(self): self.assertEqual(self.case({'initial':'unavailable'})[0]['status'],'BLOCKED')
 def test_lock_failure(self): self.assertEqual(self.case({'lock':'after'})[0]['status'],'FAILED_RECOVERED')
