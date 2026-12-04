import unittest,json,subprocess,sys
from mcp_server import Server
class MCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.s=Server()
    def setUp(self): self.s.phase='new'
    def req(self,method,params=None): return self.s.handle(dict(jsonrpc='2.0',id=1,method=method,params=params or {}))
    def ready(self):
        self.req('initialize',{'protocolVersion':'2025-03-26'}); self.s.handle(dict(jsonrpc='2.0',method='notifications/initialized'))
    def call(self,name,**args):
        self.ready(); return self.req('tools/call',{'name':name,'arguments':args})['result']
    def test_init(self): self.assertEqual(self.req('initialize',{'protocolVersion':'2024-11-05'})['result']['protocolVersion'],'2024-11-05')
    def test_not_ready(self): self.assertIn('error',self.req('tools/list'))
    def test_list(self): self.ready(); self.assertEqual(len(self.req('tools/list')['result']['tools']),5)
    def test_search(self): self.assertFalse(self.call('search_mo',term='NRCell')['isError'])
    def test_attribute(self): self.assertFalse(self.call('get_attribute',mo='NRCellRelation',attribute='sCellCandidate')['isError'])
    def test_relations(self): self.assertFalse(self.call('get_relations',mo='NRCellDU')['isError'])
    def test_proposal(self): self.assertFalse(self.call('propose_command',operation='discover',mo='NRCellDU')['isError'])
    def test_block_live(self): self.assertTrue(self.call('execute_read',node='DEMO',operation='discover',mo='NRCellDU')['isError'])
    def test_block_write(self): self.assertTrue(self.call('execute_read',node='DEMO',operation='update',mo='NRCellDU')['isError'])
    def test_extra(self): self.assertTrue(self.call('search_mo',term='NRCell',command='raw')['isError'])
    def test_type(self): self.assertTrue(self.call('search_mo',term=123)['isError'])
    def test_stdio(self):
        messages=[dict(jsonrpc='2.0',id=1,method='initialize',params={'protocolVersion':'2025-03-26'}),dict(jsonrpc='2.0',method='notifications/initialized'),dict(jsonrpc='2.0',id=2,method='tools/call',params={'name':'propose_command','arguments':{'operation':'discover','mo':'NRCellDU'}})]
        p=subprocess.run([sys.executable,'mcp_server.py'],input='\n'.join(map(json.dumps,messages))+'\n',text=True,capture_output=True,timeout=15,check=True)
        replies=list(map(json.loads,p.stdout.splitlines())); self.assertEqual(len(replies),2); self.assertFalse(replies[1]['result']['isError']); self.assertEqual(p.stderr,'')
