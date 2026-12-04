import unittest
from execution_adapter import Adapter,Session,FixtureTransport
from command_generator import Generator
class AdapterTests(unittest.TestCase):
 @classmethod
 def setUpClass(c): c.g=Generator(); c.release=c.g.r.k.model['release']; c.cls=c.g.r.k.resolve('NRCellDU')
 def setUp(self):
  self.target='GNBDUFunction=1,NRCellDU=1'; self.ldn='ManagedElement=1,'+self.target; self.s=Session('N',self.release,'S','ManagedElement=1')
  self.match={'ldn':self.target,'class':self.cls}; self.replies=[('lt ^NRCellDU$',self.r()),('lpr ^'+self.target+'$',self.r(matches=[self.match])),('lget ^'+self.target+'$ ^administrativeState$',self.r(ldn=self.target,attribute='administrativeState',value=1,**{'class':self.cls}))]
 def r(self,**kw): return dict(ok=True,session_id='S',**kw)
 def go(self,op='read',node='N',ldn=None,attribute='administrativeState'):
  self.t=FixtureTransport(self.s,self.replies); return Adapter(self.t,'N',self.g).execute(node,op,'NRCellDU',self.ldn if ldn is None else ldn,attribute)
 def test_read(self): self.assertEqual(self.go()['result'],1); self.assertTrue(self.t.closed)
 def test_write_blocked(self): self.assertEqual(self.go('update')['status'],'BLOCKED'); self.assertFalse(self.t.commands)
 def test_lock_blocked(self): self.assertEqual(self.go('lock')['status'],'BLOCKED')
 def test_node(self): self.assertEqual(self.go(node='X')['status'],'BLOCKED')
 def test_release(self): self.s=Session('N','old','S','ManagedElement=1'); self.assertEqual(self.go()['status'],'BLOCKED'); self.assertFalse(self.t.commands)
 def test_root(self): self.assertEqual(self.go(ldn=self.ldn.replace('ManagedElement=1','ManagedElement=2'))['status'],'BLOCKED'); self.assertFalse(self.t.commands)
 def test_duplicate(self): self.replies[1][1]['matches']*=2; self.assertEqual(self.go()['status'],'BLOCKED'); self.assertEqual(len(self.t.commands),2)
 def test_missing(self): self.replies[1][1]['matches']=[]; self.assertEqual(self.go()['status'],'BLOCKED')
 def test_case(self): self.replies[1][1]['matches']=[dict(self.match,ldn=self.target.lower())]; self.assertEqual(self.go()['status'],'BLOCKED')
 def test_session(self): self.replies[1][1]['session_id']='other'; self.assertEqual(self.go()['status'],'ERROR')
 def test_timeout(self): self.replies[1]=(self.replies[1][0],TimeoutError()); self.assertEqual(self.go()['status'],'ERROR'); self.assertTrue(self.t.closed)
 def test_read_identity(self): self.replies[2][1]['attribute']='other'; self.assertEqual(self.go()['status'],'BLOCKED')
 def test_discover(self): self.replies=[self.replies[0],('pr ^NRCellDU=',self.r(matches=[self.match]))]; self.assertEqual(self.go('discover',ldn='',attribute=None)['status'],'BLOCKED'); self.t=FixtureTransport(self.s,self.replies); self.assertEqual(Adapter(self.t,'N',self.g).execute('N','discover','NRCellDU')['status'],'SUCCESS')
 def test_state(self): self.replies[2]=('lst ^'+self.target+'$',self.r(ldn=self.target,state={'administrativeState':1},**{'class':self.cls})); self.assertEqual(self.go('state',attribute=None)['status'],'SUCCESS')
