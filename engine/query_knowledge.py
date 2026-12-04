"""Read-only lookup. Ambiguous short class names are never silently resolved."""
import argparse,json
from pathlib import Path
class Knowledge:
    def __init__(self,path=None):
        self.model=json.loads(Path(path or Path(__file__).parent/'knowledge/model.json').read_text())
    def leaf_names(self):
        if not hasattr(self,'_leafs'): self._leafs=frozenset(n.rsplit('.',1)[-1] for n in self.model['classes'])
        return self._leafs
    def search(self,term):
        return sorted(n for n in self.model['classes'] if term.casefold() in n.casefold())
    def resolve(self,name):
        hits=[n for n in self.model['classes'] if n.casefold()==name.casefold() or n.rsplit('.',1)[-1].casefold()==name.casefold()]
        if len(hits)!=1: raise ValueError(f'Expected unique class: {name}; matches={hits}')
        return hits[0]
    def attribute(self,name,attr):
        n=self.resolve(name); a=self.model['classes'][n]['attributes'][attr]; result={'class':n,'attribute':attr,**a}
        for prefix,key in [('enumRef:','enums'),('derivedRef:','derived_types'),('structRef:','structs')]:
            if prefix in a['type']:
                ref=a['type'].split(prefix)[-1]; result['referenced_definition']=self.model[key].get(ref)
        return result
    def describe(self,name):
        n=self.resolve(name); return {'class':n,**self.model['classes'][n]}
    def relations(self,name):
        n=self.resolve(name); return {'containment':[x for x in self.model['containment'] if n in (x['parent'],x['child'])],'references':[x for x in self.model['relationships'] if x['class']==n or any(t['class']==n for t in x['targets'])]}
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('operation',choices=['search','describe','attribute','relations']); p.add_argument('name'); p.add_argument('attribute',nargs='?'); a=p.parse_args(); k=Knowledge(); print(json.dumps(k.attribute(a.name,a.attribute) if a.operation=='attribute' else getattr(k,a.operation)(a.name),indent=2,ensure_ascii=False))
