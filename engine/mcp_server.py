"""Minimal MCP stdio server (JSON-RPC, protocol 2024-11-05/2025-03-26).
No network transport is configured by default. Only trusted local code may inject one.
"""
import json, sys
from command_generator import Generator

S=lambda desc: {'type':'string','description':desc,'minLength':1,'maxLength':1024}
MO=S('Qualified or unique MO class'); LDN=S('Full literal LDN including ManagedElement'); ATTR=S('Exact attribute name')
VALUE={'anyOf':[{'type':'string','maxLength':1024},{'type':'integer'},{'type':'boolean'}]}
def tool(name,description,props,required):
    return dict(name=name,description=description,inputSchema=dict(type='object',properties=props,required=required,additionalProperties=False))
TOOLS=[tool('search_mo','Search model class names; offline.',{'term':S('Search term')},['term']),
       tool('get_attribute','Retrieve MOM attribute metadata; offline.',{'mo':MO,'attribute':ATTR},['mo','attribute']),
       tool('get_relations','Retrieve containment and references; offline.',{'mo':MO},['mo']),
       tool('propose_command','Generate offline command proposal only; never authorizes execution.',{'operation':{'type':'string','enum':['discover','read','state','update','lock','unlock']},'mo':MO,'ldn':LDN,'attribute':ATTR,'value':VALUE},['operation','mo']),
       tool('execute_read','Read-only execution through locally configured adapter; unavailable by default.',{'node':S('Authorized node alias'),'operation':{'type':'string','enum':['discover','read','state']},'mo':MO,'ldn':LDN,'attribute':ATTR},['node','operation','mo'])]

def valid(v,s):
    if 'anyOf' in s: return any(valid(v,x) for x in s['anyOf'])
    t=s['type']; ok={'string':type(v) is str,'integer':type(v) is int,'boolean':type(v) is bool}[t]
    return ok and ('enum' not in s or v in s['enum']) and (t!='string' or s.get('minLength',0)<=len(v)<=s.get('maxLength',1024))

class Server:
    def __init__(self,adapter=None):
        self.g=Generator(); self.k=self.g.r.k; self.adapter=adapter; self.phase='new'
    def call(self,name,args):
        spec=next((t['inputSchema'] for t in TOOLS if t['name']==name),None)
        if spec is None: raise ValueError('Unknown tool')
        if not isinstance(args,dict) or not set(spec['required'])<=args.keys() or not args.keys()<=spec['properties'].keys() or any(not valid(v,spec['properties'][k]) for k,v in args.items()): raise ValueError('Invalid tool arguments')
        if name=='search_mo': return {'matches':self.k.search(args['term'])}
        if name=='get_attribute': return self.k.attribute(args['mo'],args['attribute'])
        if name=='get_relations': return self.k.relations(args['mo'])
        if name=='propose_command': return self.g.generate(**args)
        if self.adapter is None: return {'status':'BLOCKED','live':False,'reason':'Live transport not configured'}
        return self.adapter.execute(**args)
    def handle(self,m):
        def err(code,msg): return {'jsonrpc':'2.0','id':m.get('id') if isinstance(m,dict) else None,'error':{'code':code,'message':msg}}
        if not isinstance(m,dict) or m.get('jsonrpc')!='2.0' or not isinstance(m.get('method'),str): return err(-32600,'Invalid request')
        method=m['method']; p=m.get('params',{}); notification='id' not in m
        if notification:
            if method=='notifications/initialized' and self.phase=='initializing': self.phase='ready'
            return None
        if not isinstance(p,dict): return err(-32602,'Invalid params')
        if method=='initialize':
            if self.phase!='new' or not isinstance(p.get('protocolVersion'),str): return err(-32602,'Invalid initialization')
            version=p['protocolVersion'] if p['protocolVersion'] in ('2024-11-05','2025-03-26') else '2025-03-26'
            self.phase='initializing'; result={'protocolVersion':version,'capabilities':{'tools':{}},'serverInfo':{'name':'mini-telecom','version':'0.5.0'}}
        elif method=='ping': result={}
        elif self.phase!='ready': return err(-32000,'Server not initialized')
        elif method=='tools/list': result={'tools':TOOLS}
        elif method=='tools/call':
            try:
                data=self.call(p.get('name'),p.get('arguments',{})); bad=data.get('status') in ('BLOCKED','ERROR','REJECT','UNKNOWN','FAILED_RECOVERED','FAILED_UNRESOLVED')
                result={'content':[{'type':'text','text':json.dumps(data,ensure_ascii=False)}],'isError':bad}
            except (ValueError,KeyError,TypeError): result={'content':[{'type':'text','text':'Invalid request or unknown model definition'}],'isError':True}
            except Exception: result={'content':[{'type':'text','text':'Internal tool failure'}],'isError':True}
        else: return err(-32601,'Method not found')
        return {'jsonrpc':'2.0','id':m['id'],'result':result}

def main(server=None):
    server=server if server is not None else Server()
    for line in sys.stdin:
        try: response=server.handle(json.loads(line))
        except (ValueError,RecursionError): response={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
        if response is not None: print(json.dumps(response,ensure_ascii=False),flush=True)
if __name__=='__main__': main()
