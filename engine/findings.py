"""Structured planning findings extracted from MOM description text (offline, generic, no class/attribute names).

Labelled blocks ("Dependencies:", "Precondition:", "Disturbances:", "Change takes effect:") and unlabelled sentences that mention
other model attributes/classes become findings {id, kind, category, text, source, mentions}.

Categories (they never block planning; only `prerequisite` and `impact` matter for execution authorization):
  impact        - operational consequence of a change (Disturbances)
  prerequisite  - condition the change depends on (Precondition / Dependencies sentences not recognised as another category)
  applicability - when the value has an effect at all ("Only applicable if ...", "Only takes effect when ...")
  usage         - effect timing, cross-references, interpretation hints
Classification is sentence-level and conservative: an unrecognised dependency sentence stays `prerequisite` (unresolved).
Extraction is automatic and is NOT proof that a prerequisite holds or is complete.
"""
import hashlib, re

LABEL = re.compile(r'^([A-Z][A-Za-z ]{1,40}):(?!:)\s*(.*)$')  # "Label: text"; not "Class::attribute" references
VALUE_LINE = re.compile(r'^\w+=')                            # "Default=...", "MinLength=..." end a block
KINDS = {'dependencies': 'dependency', 'disturbances': 'disturbance', 'precondition': 'precondition',
         'preconditions': 'precondition', 'change takes effect': 'effect_timing'}
SENTENCE = re.compile(r'(?<=[.;])\s+(?=[A-Z])')
APPLICABILITY = re.compile(r'^(?:Attribute (?:is )?)?(?:Only (?:applicable|relevant|used|valid|takes effect|has effect)|Applicable only|Relevant only|Used only|'
                           r'Takes effect only|Has no effect|No effect)\b')
USAGE = re.compile(r'^(?:See also|Otherwise|Overrides|Is overridden|If not set|If empty|If unset)\b')
WORD = re.compile(r'\b(?:([A-Z]\w*)::)?([A-Za-z_]\w*)\b')
MAX_TEXT = 1000


def _id(kind, category, text):
    return hashlib.sha256(('%s|%s|%s' % (kind, category, ' '.join(text.split()))).encode()).hexdigest()[:16]


def _mentions(text, attrs, classes, self_attr):
    a, c = [], []
    for m in WORD.finditer(text):
        q, w = m.groups()
        if q and q in classes and q not in c: c.append(q)
        if w in attrs and w != self_attr and w not in a and (q is None or q in classes): a.append(w)
        elif not q and w in classes and w not in c: c.append(w)
    return {'attributes': a, 'classes': c}


def _finding(kind, category, text, source, ctx):
    text = text[:MAX_TEXT]
    return {'id': _id(kind, category, text), 'kind': kind, 'category': category, 'text': text, 'source': source,
            'mentions': _mentions(text, *ctx)}


def categorize(kind, sentence):
    if kind == 'disturbance': return 'impact'
    if kind in ('effect_timing', 'reference'): return 'usage'
    if APPLICABILITY.match(sentence): return 'applicability'
    if USAGE.match(sentence): return 'usage'
    return 'prerequisite'


def extract_findings(description, source=None, attrs=(), classes=(), self_attr=None):
    """Return findings. attrs/classes: exact model names of the same class's attributes and of MO class leaf names (for mentions
    and for unlabelled references). A labelled block runs until the next label, value line or blank line."""
    ctx = (set(attrs), set(classes), self_attr); blocks, free, cur = [], [], None
    for line in (description or '').splitlines():
        s = line.strip(); m = LABEL.match(s)
        if m:
            kind = KINDS.get(m.group(1).lower())
            cur = [kind, m.group(2).strip()] if kind else None
            if cur: blocks.append(cur)
        elif cur is not None and s and not VALUE_LINE.match(s): cur[1] = (cur[1] + ' ' + s).strip()
        else:
            cur = None
            if s and not VALUE_LINE.match(s): free.append(s)
    out = []
    for kind, text in blocks:
        if kind in ('dependency', 'precondition'):                     # one finding per sentence: classified and parsed separately
            for s in SENTENCE.split(text):
                if s.strip(): out.append(_finding(kind, categorize(kind, s.strip()), s.strip(), source, ctx))
        elif text: out.append(_finding(kind, categorize(kind, text), text, source, ctx))
    for s in (x.strip() for t in free for x in SENTENCE.split(t)):     # unlabelled text: kept only if it names model attributes/classes
        if not s: continue
        f = _finding('reference', 'usage', s, source, ctx)
        if APPLICABILITY.match(s): f['category'] = 'applicability'; f['id'] = _id('reference', 'applicability', f['text'])
        if f['mentions']['attributes'] or f['mentions']['classes']: out.append(f)
    return out
