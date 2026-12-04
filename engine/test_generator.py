import unittest
from command_generator import Generator
class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.g=Generator()
    rel='ManagedElement=1,GNBCUCPFunction=1,NRCellCU=1,NRCellRelation=2'
    cell='ManagedElement=1,GNBDUFunction=1,NRCellDU=1'
    def gen(self,op='update',mo='NRCellRelation',ldn=None,attribute='sCellCandidate',value='ALLOWED',**kw):
        return self.g.generate(op,mo,self.rel if ldn is None else ldn,attribute,value,**kw)
    def test_enum(self):
        r=self.gen(); self.assertEqual(r['status'],'PROPOSED'); self.assertIn('sCellCandidate 1',r['commands'][3]);self.assertFalse(r['execution_authorized']);self.assertTrue(r['mutation_blocked'])
    def test_invalid(self): self.assertEqual(self.gen(value='500')['commands'],[])
    def test_read(self): self.assertEqual(self.gen('read',value=None)['commands'][-1],f'lget ^{self.rel}$ ^sCellCandidate$')
    def test_discover(self): self.assertEqual(self.g.generate('discover','NRCellDU')['commands'],['lt ^NRCellDU$','pr ^NRCellDU='])
    def test_injection(self):
        for suffix in [';get all','\nget all','.*','|all','$x',' ','/x']:
            self.assertEqual(self.gen(ldn=self.rel+suffix)['commands'],[])
    def test_wrong_path(self): self.assertEqual(self.gen(ldn='ManagedElement=1,NRCellRelation=2')['commands'],[])
    def test_wrong_class(self): self.assertEqual(self.gen(ldn=self.cell)['commands'],[])
    def test_release(self): self.assertEqual(self.gen(release='old')['commands'],[])
    def test_unknown_attr(self): self.assertEqual(self.gen(attribute='fake')['commands'],[])
    def test_readonly(self): self.assertEqual(self.gen(mo='NRCellDU',ldn=self.cell,attribute='operationalState',value='1')['commands'],[])
    def test_lifecycle(self):
        for op,cmd in [('lock','lbl'),('unlock','ldeb')]:
            r=self.g.generate(op,'NRCellDU',self.cell);self.assertEqual(r['status'],'PROPOSED');self.assertIn(f'{cmd} ^{self.cell}$',r['commands']);self.assertTrue(r['mutation_blocked'])
    def test_state(self): self.assertEqual(self.g.generate('state','NRCellDU',self.cell)['commands'][-1],f'lst ^{self.cell}$')
    def test_raw_operation(self): self.assertEqual(self.g.generate('shell','NRCellDU')['commands'],[])
    def test_attr_injection(self): self.assertEqual(self.gen(attribute='sCellCandidate|all')['commands'],[])
    def test_string_safe_token(self):
        r=self.gen(mo='NRCellDU',ldn=self.cell,attribute='userLabel',value='abc-1.2_x');self.assertEqual(r['status'],'PROPOSED',r.get('reason'))
        self.assertEqual(r['commands'][3],'lset ^'+self.cell+'$ userLabel abc-1.2_x')
        import moshell_parser as P; self.assertTrue(P.WRITE_RE.fullmatch(r['commands'][3]))
    def test_string_unsafe_never_serialized(self):
        for v in ('a b','a;get .','a,b','"q"',"q'",'a=b','x$','^x','a\nb','é','a'*129):
            r=self.gen(mo='NRCellDU',ldn=self.cell,attribute='userLabel',value=v);self.assertEqual(r['commands'],[],v);self.assertNotEqual(r['status'],'PROPOSED',v)
if __name__=='__main__': unittest.main()
