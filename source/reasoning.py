"""Offline scalar MOM reasoning. Never authorizes or executes a write."""
import argparse,json,re
from query_knowledge import Knowledge

class Unsupported(ValueError): pass

def intervals(raw):
    result=[]
    for part in raw.split(','):
        match=re.fullmatch(r'\s*(-?\d+|\*)(?:\s+to\s+(-?\d+|\*))?\s*',part)
        if not match: raise Unsupported('Unsupported range: '+raw)
        lo,hi=match.groups(); hi=hi or lo
        if lo=='*' and hi=='*': raise Unsupported('Ambiguous wildcard range')
        a=None if lo=='*' else int(lo); b=None if hi=='*' else int(hi)
        if a is not None and b is not None and a>b: raise Unsupported('Reversed range')
        result.append((a,b))
    return result

def in_range(value,raw):
    return any((a is None or value>=a) and (b is None or value<=b) for a,b in intervals(raw))

class Reasoner:
    def __init__(self,knowledge=None): self.k=knowledge or Knowledge()
    def evaluate(self,operation,mo,attribute,value=None,release=None):
        r={'operation':operation,'class':mo,'attribute':attribute,'model_release':self.k.model['release'],'status':'UNKNOWN','write_authorized':False,'checks':[],'operational_preconditions_verified':False}
        def finish(status,reason): r.update(status=status,reason=reason); return r
        if operation not in ('read','update'): return finish('UNKNOWN','Unsupported operation')
        if release is not None and release!=r['model_release']: return finish('REJECT','MOM release mismatch')
        try: name=self.k.resolve(mo)
        except ValueError as e: return finish('REJECT',str(e))
        r['class']=name
        a=self.k.model['classes'][name]['attributes'].get(attribute)
        if a is None: return finish('REJECT','Unknown attribute (exact spelling required)')
        r.update(type=a['type'],flags=a.get('flags',[]),source=a['source'],constraints=a.get('constraints',{}))
        r['checks'].append('attribute exists')
        if operation=='read': return finish('VALID','Schema lookup only; runtime existence not checked')
        if set(r['flags']) & {'readOnly','restricted','key'}: return finish('REJECT','Read-only, restricted or key attribute')
        if 'preliminary' in r['flags']: return finish('UNKNOWN','Preliminary attribute requires review')
        if value is None: return finish('UNKNOWN','Null or omitted value not supported')
        t=a['type']; derived=None
        if t.startswith('derivedRef:'):
            derived=self.k.model['derived_types'].get(t.split(':',1)[1]);
            if not derived: return finish('UNKNOWN','Missing derived definition')
            t=derived['type']; r['derived_source']=derived['source']
        desc=a.get('description',''); r['operational_notes']=[s for s in desc.splitlines() if re.search(r'dependenc|precondition|change takes effect|\block|restart|must |only ',s,re.I)]
        try:
            if t.startswith('enumRef:'):
                e=self.k.model['enums'].get(t.split(':',1)[1]);
                if not e or not e.get('values'): raise Unsupported('Missing enumeration')
                vals=e['values']; s=str(value); hits=[k for k,v in vals.items() if s==k or s==v]
                if len(hits)!=1 or isinstance(value,bool): return finish('REJECT','Invalid or ambiguous enumeration value')
                normalized=int(hits[0]); r['enum_label']=vals[hits[0]]; r['enum_source']=e['source']
            elif re.fullmatch(r'u?int(8|16|32|64)',t):
                if isinstance(value,bool) or not re.fullmatch(r'-?\d+',str(value)): return finish('REJECT','Expected integer')
                normalized=int(value); bits=int(re.search(r'\d+',t).group()); lo=0 if t.startswith('u') else -(2**(bits-1)); hi=2**(bits if t.startswith('u') else bits-1)-1
                if not lo<=normalized<=hi: return finish('REJECT','Integer outside base type bounds')
            elif t=='boolean':
                if type(value) is bool: normalized=value
                elif value in ('true','false'): normalized=value=='true'
                else: return finish('REJECT','Expected boolean true/false')
            elif t=='string':
                if not isinstance(value,str): return finish('REJECT','Expected string')
                normalized=value
            else: raise Unsupported('Unsupported complex type: '+t)
            r['normalized_value']=normalized; r['checks'].append('scalar type checked')
            for definition in [a]+([derived] if derived else []):
                d=definition.get('description',''); constraints=definition.get('constraints',{}); raws=[]
                if 'range' in constraints: raws.append(constraints['range']['raw'])
                raws.extend(re.findall(r'^Range:\s*(.+)$',d,re.M))
                for raw in set(raws):
                    if t=='boolean': raise Unsupported('Boolean range requires review')
                    if not in_range(len(normalized) if t=='string' else normalized,raw): return finish('REJECT','Outside range: '+raw)
                if 'length' in constraints or re.search(r'(?:Min|Max)Length=',d): raise Unsupported('Length semantics require review')
                if re.search(r'^Valid values:',d,re.M|re.I): raise Unsupported('Text pattern constraint requires review')
            r['checks'].append('supported explicit ranges checked')
        except (Unsupported,ValueError,OverflowError) as e: return finish('UNKNOWN',str(e))
        return finish('VALID','Supported static checks passed; not permission to execute; operational rules and runtime state pending')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['read','update']);p.add_argument('mo');p.add_argument('attribute');p.add_argument('value',nargs='?');p.add_argument('--release');a=p.parse_args();print(json.dumps(Reasoner().evaluate(a.operation,a.mo,a.attribute,a.value,a.release),indent=2))
