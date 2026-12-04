"""Offline, release-scoped extraction of Moshell MOM text. Python 3.10+."""
import argparse, json, re, hashlib
from pathlib import Path
from collections import Counter

def build(src, out):
    files={k:next(src.glob(p)) for k,p in {'detail':'*143619*.log','constraints':'*143646*.log','tree':'*143712*.log','summary':'mom.txt'}.items()}
    return build_files(files, out)

def build_files(files, out):
    """files: {'detail': path(mom . .), 'constraints': path(momrf . .), 'tree': path(momt), 'summary': path(mom .)}."""
    out.mkdir(parents=True, exist_ok=True)
    data={k:p.read_text(encoding='cp1252',errors='replace').splitlines() for k,p in files.items()}
    versions={k:sorted(set(re.findall(r'MSRBS_NODE_MODEL_\S+', '\n'.join(v[:10])))) for k,v in data.items()}
    if len({tuple(v) for v in versions.values()})!=1 or not versions['detail']: raise ValueError(versions)
    model={'release':versions['detail'][0],'classes':{},'structs':{},'enums':{},'derived_types':{},'containment':[],'relationships':[]}
    issues=[]; counts=Counter(); sources={k:{'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for k,p in files.items()}
    def loc(k,i): return {'source':k,'line':i+1}
    def cls(n): return model['classes'].setdefault(n,{'attributes':{},'actions':{}})
    def fields(s): return re.split(r'\s{2,}',s.strip())
    def put(d,k,v):
        if k in d: issues.append({'duplicate':k,'source':v.get('source')}); return
        d[k]=v
    lines=data['detail']; section=None
    headers={'MO Class Attribute Type Flags':'attributes','MO Class Action ReturnType Parameters':'actions','Struct StructMember Type':'structs','Enum Values':'enums','DerivedDataType Type':'derived_types'}
    for i,s in enumerate(lines):
        h=' '.join(s.split())
        if h in headers: section=headers[h]; continue
        if not section or i+1>=len(lines) or not re.fullmatch(r'-{20,}',lines[i+1]): continue
        f=fields(s)
        if not f or not re.fullmatch(r'[\w.]+',f[0]): continue
        j=i+2
        while j<len(lines) and not re.fullmatch(r'\*{20,}',lines[j]): j+=1
        if j==len(lines): issues.append({'unterminated':loc('detail',i)}); continue
        v={'description':'\n'.join(lines[i+2:j]),'source':loc('detail',i)}
        try:
            if section=='attributes':
                v.update(type=f[2],flags=f[3].split(',') if len(f)>3 else []); put(cls(f[0])['attributes'],f[1],v)
            elif section=='actions':
                v.update(return_type=f[2],parameters_raw=f[3] if len(f)>3 else None); put(cls(f[0])['actions'],f[1],v)
            elif section=='structs':
                v['type']=f[2]; put(model['structs'].setdefault(f[0],{'members':{}})['members'],f[1],v)
            elif section=='enums':
                v['values_raw']=f[1]; v['values']={m.group(1):m.group(2).strip() for m in re.finditer(r'(-?\d+):([^,]+)',f[1])}; put(model['enums'],f[0],v)
            else: v['type']=f[1]; put(model['derived_types'],f[0],v)
            counts[section]+=1
        except IndexError: issues.append({'malformed':loc('detail',i),'raw':s})
    # Summary class descriptions, including classes with no attributes.
    section=False
    for i,s in enumerate(data['summary']):
        if ' '.join(s.split())=='MO Class Attributes/Actions': section=True; continue
        if section and ' '.join(s.split())=='Struct Members': break
        if not section or not re.match(r'^\w+\.\w+\s{2,}',s): continue
        f=fields(s); j=i+1
        while j<len(data['summary']) and not re.fullmatch(r'-{20,}',data['summary'][j]): j+=1
        if j==len(data['summary']): continue
        c=cls(f[0]); c['summary']={'members_raw':f[1] if len(f)>1 else '', 'description':'\n'.join(data['summary'][i+1:j]),'source':loc('summary',i)}
    # Constraint columns have variable flag widths; split first two columns then flags/value.
    section=None
    for i,s in enumerate(data['constraints']):
        h=' '.join(s.split())
        if h.startswith('MO Class Attribute Flags '): section=h.split()[-1].lower(); continue
        if not section or not re.match(r'^\w+\.\w+\s{2,}',s): continue
        m=re.match(r'^(\S+)\s{2,}(\S+)(\s{2,})(.*)$',s)
        if not m: issues.append({'constraint_unparsed':loc('constraints',i)}); continue
        n,a,gap,tail=m.groups(); tail=tail.rstrip(); start=m.start(4)
        # Flag column begins at offset 95; empty flags leave whitespace through value column.
        if start>=115: flags=[]; value=tail
        else:
            parts=re.split(r'\s{2,}',tail,maxsplit=1)
            if len(parts)==2: flags=parts[0].split(','); value=parts[1]
            else: flags=[]; value=tail
        entry={'raw':value,'flags':flags,'source':loc('constraints',i)}
        target=model['classes'].get(n,{}).get('attributes',{}).get(a)
        if target is None: target=model['structs'].get(n,{}).get('members',{}).get(a)
        if target is None:
            model.setdefault('unmatched_constraints',[]).append({'class':n,'attribute':a,'kind':section,**entry})
        else: target.setdefault('constraints',{})[section]=entry
        counts[section]+=1
    section=None; stack=[]
    for i,s in enumerate(data['tree']):
        if s.startswith('LDNs containing '): section='paths'; continue
        if s.startswith('MO classes over '): section=None; continue
        if s.startswith('MO classes under '): section='tree'; stack=['ComTop.ManagedElement']; continue
        if ' '.join(s.split())=='MO Class Attribute References': section='refs'; continue
        if section=='paths' and re.match(r'^\w+\[',s): model.setdefault('ldn_paths',[]).append({'raw':s,'source':loc('tree',i)})
        elif section=='tree':
            m=re.fullmatch(r'( *)([\w.]+)\[([^]]*)\](?:\s+\(systemCreated\))?',s)
            if m:
                indent,n,card=m.groups(); depth=len(indent)//10
                if depth>=len(stack): issues.append({'tree_depth':loc('tree',i)}); continue
                model['containment'].append({'parent':stack[depth],'child':n,'cardinality_raw':card,'system_created':'(systemCreated)' in s,'source':loc('tree',i)})
                stack=stack[:depth+1]+[n]
        elif section=='refs' and re.match(r'^\w+\.\w+\s{2,}',s):
            f=fields(s)
            if len(f)!=3: issues.append({'reference_unparsed':loc('tree',i)}); continue
            targets=[{'class':m.group(1),'cardinality_raw':m.group(2)} for m in re.finditer(r'([\w.]+)\[([^]]*)\]',f[2])]
            model['relationships'].append({'class':f[0],'attribute_raw':f[1],'targets':targets,'raw':f[2],'source':loc('tree',i)})
    model['sources']=sources
    def save(n,v): (out/n).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
    save('model.json',model)
    attrs=[a for c in model['classes'].values() for a in c['attributes'].values()]
    report={'release':model['release'],'counts':dict(counts),'unique_classes':len(model['classes']),'unique_attributes':len(attrs),'unique_actions':sum(len(c['actions']) for c in model['classes'].values()),'unique_enums':len(model['enums']),'unique_structs':len(model['structs']),'unique_derived_types':len(model['derived_types']),'containment_edges':len(model['containment']),'relationship_rows':len(model['relationships']),'ldn_paths':len(model.get('ldn_paths',[])),'unmatched_constraints':len(model.get('unmatched_constraints',[])),'issues':issues,'attribute_constraint_coverage':dict(Counter(k for a in attrs for k in a.get('constraints',{})))}
    # Cross-source coverage checks; unresolved names are preserved, never synthesized.
    report['summary_member_gaps']=[{'class':n,'members':sorted(set(c['summary']['members_raw'].split(','))-set(c['attributes'])-set(c['actions']))} for n,c in model['classes'].items() if 'summary' in c and set(c['summary']['members_raw'].split(','))-set(c['attributes'])-set(c['actions'])]
    report['unresolved_containment_classes']=sorted({x[k] for x in model['containment'] for k in ('parent','child') if x[k] not in model['classes']})
    report['unresolved_reference_classes']=sorted({t['class'] for r in model['relationships'] for t in r['targets'] if t['class'] not in model['classes']})
    report['flag_mismatches']=sum(set(a['flags'])!=set(x['flags']) for a in attrs for x in a.get('constraints',{}).values())
    report['unresolved_enum_types']=sorted({a['type'].split('enumRef:')[-1] for a in attrs if 'enumRef:' in a['type'] and a['type'].split('enumRef:')[-1] not in model['enums']})
    report['source_encoding']='cp1252 with replacement; original source hashes retained'
    report['replacement_characters']={k:sum(s.count('\ufffd') for s in v) for k,v in data.items()}
    save('validation_report.json',report); return report
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('source',type=Path); p.add_argument('--out',type=Path,default=Path(__file__).parent/'knowledge'); a=p.parse_args(); print(json.dumps(build(a.source,a.out),indent=2))
