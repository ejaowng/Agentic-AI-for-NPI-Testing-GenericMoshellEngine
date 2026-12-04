"""Minimum generic predicate extraction and evaluation for MOM prerequisite sentences (offline parse, runtime evaluation).

Only short, unambiguous sentence shapes are parsed; everything else stays UNRESOLVED. No class or attribute names are built in:
references must be exact attribute names of the SAME class (optionally qualified with the same class leaf "Leaf::attr"), and
literals must be valid for the referenced attribute's model type (enum label, boolean, integer, set/empty).

Predicate forms (dict, JSON-serializable, stored in plans):
  applies    {'form':'applies','when_after':None,'cond':[atom..]}           the value has an effect only if cond holds (informational)
  requires   {'form':'requires','when_after':LIT|None,'cond':[atom..]}       the change is allowed only if cond holds
  constraint {'form':'constraint','cond':[atom..]|[],'check':atom}          if cond holds, the owner's resulting value must satisfy check
  atom       {'ref':attr,'op':'is'|'is_not'|'lt'|'le'|'gt'|'ge','lit':str|None,'ref2':attr|None}
Evaluation statuses: SATISFIED | VIOLATED | NOT_APPLICABLE | UNRESOLVED.
"""
import re

LIT = r'(?:true|false|set|empty|non-empty|[A-Z][A-Z0-9_]*|-?\d+)'
REF = r'(?:attribute\s+)?(?:(?P<q{n}>[A-Z]\w*)::)?(?P<r{n}>[a-z]\w*)'
ATOM = re.compile(r'^' + REF.format(n=1) + r'\s+(?P<op>is not|is|equals|==|=|!=)\s+(?P<lit>' + LIT + r')$')
CHANGE = r'(?:changed|set|modified|updated)'
SENT = [
    ('applies', re.compile(r'^(?:Attribute (?:is )?)?(?:Only (?:applicable|relevant|used|valid|takes effect|has effect)|Applicable only|Relevant only|Used only|Takes effect only) (?:if|when|while) (?P<cond>.+)$', re.I)),
    ('requires', re.compile(r'^(?:(?:the\s+)?value|attribute|it|this attribute)?\s*(?:can|may) only be ' + CHANGE + r' (?:if|when|while) (?P<cond>.+)$', re.I)),
    ('requires_to', re.compile(r'^(?:(?:the\s+)?value|attribute|it)?\s*(?:can|may) only be ' + CHANGE + r' to (?P<to>' + LIT + r') (?:if|when|while) (?P<cond>.+)$', re.I)),
    ('requires_for', re.compile(r'^Attribute (?P<ref>[a-z]\w*) must be (?P<lit>set|empty|non-empty|true|false|[A-Z][A-Z0-9_]*) for (?P<self>[a-z]\w*) to (?:change|be ' + CHANGE + r') to (?P<to>' + LIT + r')$')),
    ('constraint', re.compile(r'^(?:(?:the\s+)?value\s+)?must be (?P<check>.+?)(?: (?:if|when|while) (?P<cond>.+))?$', re.I)),
]
CHECK_LIT = re.compile(r'^(?P<lit>' + LIT + r')$')
CHECK_CMP = re.compile(r'^(?P<cmp>less|lower|greater|higher) than(?P<eq> or equal to)? ' + REF.format(n=2) + r'$|^equal to ' + REF.format(n=3) + r'$')


def _atom(text, leaf):
    m = ATOM.match(text.strip())
    if not m or (m.group('q1') and m.group('q1') != leaf): return None
    op = 'is_not' if m.group('op') in ('is not', '!=') else 'is'
    lit = m.group('lit')
    if lit == 'non-empty': lit, op = 'empty', ('is' if op == 'is_not' else 'is_not')
    if lit == 'set': lit, op = 'empty', ('is_not' if op == 'is' else 'is')
    return {'ref': m.group('r1'), 'op': op, 'lit': lit, 'ref2': None}


def _cond(text, leaf):
    """Conjunction of atoms joined by ' and '; any other connective or punctuation leaves it unparsed."""
    if re.search(r'\bor\b|[,;()]|\bunless\b|\bnot\b(?! set| empty)', text.replace('is not', 'is_not')): return None
    atoms = [_atom(x, leaf) for x in re.split(r'\s+and\s+', text.strip())]
    return atoms if atoms and all(atoms) else None


def _check(text, owner, leaf):
    m = CHECK_LIT.match(text.strip())
    if m: return _atom('%s is %s' % (owner, m.group('lit')), leaf)
    m = CHECK_CMP.match(text.strip())
    if not m: return None
    if m.group('r3'):
        if m.group('q3') and m.group('q3') != leaf: return None
        return {'ref': owner, 'op': 'eq', 'lit': None, 'ref2': m.group('r3')}
    if m.group('q2') and m.group('q2') != leaf: return None
    op = ('l' if m.group('cmp') in ('less', 'lower') else 'g') + ('e' if m.group('eq') else 't')
    return {'ref': owner, 'op': op, 'lit': None, 'ref2': m.group('r2')}


def parse(sentence, owner, leaf, attrs):
    """Return a predicate dict or None (unparsed). attrs: exact attribute names of the owner's class."""
    s = sentence.strip().rstrip('.').strip()
    p = None
    for form, rx in SENT:
        m = rx.match(s)
        if not m: continue
        if form == 'applies':
            c = _cond(m.group('cond'), leaf); p = c and {'form': 'applies', 'when_after': None, 'cond': c}
        elif form == 'requires':
            if re.match(r'^' + LIT + r' ', m.group('cond')) and ' to ' in s: continue
            c = _cond(m.group('cond'), leaf); p = c and {'form': 'requires', 'when_after': None, 'cond': c}
        elif form == 'requires_to':
            c = _cond(m.group('cond'), leaf); p = c and {'form': 'requires', 'when_after': m.group('to'), 'cond': c}
        elif form == 'requires_for':
            if m.group('self') != owner: return None
            a = _atom('%s is %s' % (m.group('ref'), m.group('lit')), leaf); p = a and {'form': 'requires', 'when_after': m.group('to'), 'cond': [a]}
        else:
            chk = _check(m.group('check'), owner, leaf)
            c = _cond(m.group('cond'), leaf) if m.group('cond') else []
            p = chk and c is not None and {'form': 'constraint', 'cond': c, 'check': chk}
        break
    if not p: return None
    atoms = p['cond'] + ([p['check']] if p['form'] == 'constraint' else [])
    names = {x['ref'] for x in atoms} | {x['ref2'] for x in atoms if x['ref2']}
    return p if names <= set(attrs) else None


def refs(p):
    atoms = p['cond'] + ([p['check']] if p['form'] == 'constraint' else [])
    return sorted({x['ref'] for x in atoms} | {x['ref2'] for x in atoms if x['ref2']})


# ---------------- evaluation ----------------
def kind_of(attr_def, model):
    t = attr_def['type']
    if t.startswith('derivedRef:'): t = (model['derived_types'].get(t.split(':', 1)[1]) or {}).get('type', t)
    if t.startswith('enumRef:'): return 'enum', {int(k): v for k, v in (model['enums'].get(t.split(':', 1)[1]) or {}).get('values', {}).items()}
    if t == 'boolean': return 'boolean', None
    if re.fullmatch(r'u?int\d+', t): return 'int', None
    return 'other', None


def _empty(v):
    raw = (v.get('raw') or '').strip()
    if v.get('items'): return False
    return raw == '' or bool(re.fullmatch(r'\w?\[0\]\s*=?', raw)) or raw.endswith('=')


def _is(v, lit, kind):
    """True/False/None (None = literal not typable for this attribute or value unknown)."""
    if v is None: return None
    k, labels = kind
    if lit == 'empty': return _empty(v)
    if lit in ('true', 'false'): return (v.get('value') is (lit == 'true')) if k == 'boolean' and type(v.get('value')) is bool else None
    if re.fullmatch(r'-?\d+', lit): return (v.get('value') == int(lit)) if k in ('int', 'enum') and type(v.get('value')) is int else None
    if k == 'enum' and lit in (labels or {}).values():
        label = v.get('label') or (labels.get(v.get('value')) if type(v.get('value')) is int else None)
        return None if label is None else label == lit
    return None


def _atom_eval(a, values, kinds):
    v = values.get(a['ref'])
    if a['ref2']:
        w = values.get(a['ref2'])
        if not (v and w and kinds[a['ref']][0] == 'int' == kinds[a['ref2']][0] and type(v.get('value')) is int and type(w.get('value')) is int): return None
        x, y = v['value'], w['value']
        return {'lt': x < y, 'le': x <= y, 'gt': x > y, 'ge': x >= y, 'eq': x == y}[a['op']]
    r = _is(v, a['lit'], kinds[a['ref']])
    return None if r is None else (r if a['op'] == 'is' else not r)


def evaluate(p, owner, values, kinds, after=None):
    """values: name -> {'raw','value','label'?,'items'?} as on the node at the moment of the operation (owner's PREVIOUS value
    for conditions); after: owner's resulting value (for when_after and constraint checks). Returns (status, detail)."""
    if p['form'] in ('requires', 'applies') and p['when_after'] is not None:
        hit = _is(after, p['when_after'], kinds[owner])
        if hit is None: return 'UNRESOLVED', 'resulting value not comparable with %s' % p['when_after']
        if not hit: return 'NOT_APPLICABLE', 'only for change to %s' % p['when_after']
    res = [_atom_eval(a, values, kinds) for a in p['cond']]
    if p['form'] in ('requires', 'applies'):
        if any(r is False for r in res): return 'VIOLATED', 'condition false'
        if any(r is None for r in res): return 'UNRESOLVED', 'condition not evaluable'
        return 'SATISFIED', 'condition true'
    if any(r is False for r in res): return 'NOT_APPLICABLE', 'condition false'
    if any(r is None for r in res): return 'UNRESOLVED', 'condition not evaluable'
    r = _atom_eval(p['check'], dict(values, **{owner: after}) if after is not None else values, kinds)
    if r is None: return 'UNRESOLVED', 'check not evaluable'
    return ('SATISFIED', 'check true') if r else ('VIOLATED', 'check false')
