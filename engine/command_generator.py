"""Offline command proposals only. No execution, authorization or shell access."""
import argparse,json,re
from reasoning import Reasoner

IDENT=r'[A-Za-z][A-Za-z0-9_]*'
# Conservative string serialization: one bare token, documented positional form 'lset <mo> <attr> <value>' (user guide 3.4).
# Characters with shell/Moshell meaning (space , ; = $ ^ quotes) and empty values are never serialized.
STRING_TOKEN=re.compile(r'[A-Za-z0-9_.:/@+-]{1,128}',re.ASCII)
LDN=re.compile(rf'{IDENT}=[A-Za-z0-9_-]+(?:,{IDENT}=[A-Za-z0-9_-]+)*',re.ASCII)
class Generator:
    def __init__(self,reasoner=None): self.r=reasoner or Reasoner()
    def generate(self,operation,mo,ldn=None,attribute=None,value=None,release=None):
        k=self.r.k; out={'operation':operation,'status':'REJECT','commands':[], 'execution_authorized':False,'model_release':k.model['release'],'runtime_verified':False}
        def stop(reason,status='REJECT'): out.update(reason=reason,status=status); return out
        if operation not in ('discover','read','update','state','lock','unlock'): return stop('Unsupported operation','UNKNOWN')
        if release is not None and release!=k.model['release']: return stop('MOM release mismatch')
        try: name=k.resolve(mo)
        except (ValueError,AttributeError) as e: return stop(str(e))
        leaf=name.rsplit('.',1)[-1]; out['class']=name
        if not re.fullmatch(IDENT,leaf): return stop('Unsupported class syntax','UNKNOWN')
        if operation=='discover':
            if any(x is not None for x in (ldn,attribute,value)): return stop('Discovery accepts class only')
            out.update(status='PROPOSED',commands=[f'lt ^{leaf}$',f'pr ^{leaf}='],reason='Discovery proposal; verify returned class and session')
            return out
        if not isinstance(ldn,str) or len(ldn)>1024 or not LDN.fullmatch(ldn): return stop('Require literal full LDN with supported identifiers; no regex or whitespace')
        parts=[x.split('=',1)[0] for x in ldn.split(',')]
        paths=[]
        for p in k.model['ldn_paths']:
            raw=p['raw'].split('   ')[0]; path=re.findall(r'([A-Za-z][A-Za-z0-9_]*)\[',raw)
            if path and path[-1]==leaf: paths.append(path)
        if parts not in paths: return stop('LDN class path not present in MOM containment model')
        # MoShell regex is case insensitive: runtime uniqueness and exact returned identity are mandatory.
        target='^'+ldn+'$'; pre=[f'lt ^{leaf}$',f'lpr {target}']; out['target_ldn']=ldn
        out['runtime_requirements']=['Verify live release matches model','Use same node and session for discovery and operation','Require exactly one matching MO and exact returned LDN and model class','Stop on ambiguity or mismatch']
        if operation in ('read','update'):
            if not isinstance(attribute,str) or not re.fullmatch(IDENT,attribute): return stop('Require exact attribute identifier')
            if operation=='read' and value is not None: return stop('Read does not accept value')
            result=self.r.evaluate(operation,name,attribute,value,release); out['reasoning']=result
            if result['status']!='VALID': return stop(result['reason'],result['status'])
            read=f'lget {target} ^{attribute}$'
            if operation=='read': out.update(status='PROPOSED',commands=pre+[read],reason='Read proposal'); return out
            normalized=result['normalized_value']
            if type(normalized) is bool: token=str(normalized).lower()
            elif type(normalized) is int: token=str(normalized)
            elif type(normalized) is str and STRING_TOKEN.fullmatch(normalized): token=normalized
            elif type(normalized) is str: return stop('String not serializable as a single safe Moshell token (allowed: [A-Za-z0-9_.:/@+-], 1..128 chars; no quoting/escaping is generated)','UNKNOWN')
            else: return stop('Value type not serializable','UNKNOWN')
            out.update(status='PROPOSED',commands=pre+[read,f'lset {target} {attribute} {token}',read],reason='Conditional write proposal only')
        else:
            if attribute is not None or value is not None: return stop('State/lifecycle accepts target only')
            attrs=k.model['classes'][name]['attributes']
            if 'administrativeState' not in attrs: return stop('Administrative state not defined for class','UNKNOWN')
            state=f'lst {target}'
            if operation=='state': out.update(status='PROPOSED',commands=pre+[state],reason='State proposal'); return out
            out.update(status='PROPOSED',commands=pre+[state,f'{"lbl" if operation=="lock" else "ldeb"} {target}',state],reason='Conditional lifecycle proposal only')
        out['runtime_requirements']+=['Explicit user approval and target allowlist','Verify operational preconditions and transaction requirements','Capture original state/value; verify result and define recovery before execution']
        out['mutation_blocked']=True
        return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['discover','read','update','state','lock','unlock']);p.add_argument('mo');p.add_argument('--ldn');p.add_argument('--attribute');p.add_argument('--value');p.add_argument('--release');a=p.parse_args();print(json.dumps(Generator().generate(**vars(a)),indent=2))
