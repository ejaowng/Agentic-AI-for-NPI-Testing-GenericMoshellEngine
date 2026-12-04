import unittest
from reasoning import Reasoner,in_range,Unsupported
class ReasoningTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.r=Reasoner()
 def check(self,mo,a,v,status):
  x=self.r.evaluate('update',mo,a,v);self.assertEqual(x['status'],status,x);self.assertFalse(x['write_authorized']);return x
 def test_enum(self): self.assertEqual(self.check('NRCellRelation','sCellCandidate','ALLOWED','VALID')['normalized_value'],1)
 def test_enum_invalid(self): self.check('NRCellRelation','sCellCandidate',500,'REJECT')
 def test_readonly(self): self.check('NRCellDU','operationalState',1,'REJECT')
 def test_barred(self): self.assertEqual(self.check('NRCellDU','cellBarred','BARRED','VALID')['normalized_value'],0)
 def test_string(self): self.check('NRCellDU','userLabel','x'*129,'REJECT');self.check('NRCellDU','userLabel','abc','VALID')
 def test_unknown(self): self.check('NRCellDU','fake',1,'REJECT')
 def test_release(self): self.assertEqual(self.r.evaluate('read','NRCellDU','cellBarred',release='wrong')['status'],'REJECT')
 def test_read(self): self.assertEqual(self.r.evaluate('read','NRCellDU','operationalState')['status'],'VALID')
 def test_range(self): self.assertTrue(in_range(-1,'-1,10 to 100'));self.assertFalse(in_range(5,'-1,10 to 100'));self.assertTrue(in_range(100,'1 to *'))
 def test_bad_range(self):
  with self.assertRaises(Unsupported): in_range(1,'foo')
 def test_numeric(self): self.check('GNBCUCP.AdmissionControl','connUeCapPerCmMax',5,'REJECT');self.check('GNBCUCP.AdmissionControl','connUeCapPerCmMax',90,'VALID')
 def test_null(self): self.check('NRCellDU','cellBarred',None,'UNKNOWN')
 def test_bool_not_int(self): self.check('NRCellRelation','sCellCandidate',True,'REJECT')
 def test_complex(self): self.check('ENBCUUP.GtpuSupervisionProfile','interfaceList',[0],'UNKNOWN')
 def test_restricted(self): self.check('NRFrequency','arfcnValueNRDl',100,'REJECT')
