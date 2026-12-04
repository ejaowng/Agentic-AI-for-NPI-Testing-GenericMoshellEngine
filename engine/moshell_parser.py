"""Minimal parser for raw Moshell text output (get/lget block format and pr/lpr listings).
Format evidence: input/DL15.txt (26.Q3 capture) and the Moshell user guide (pr/lpr "Proxy MO" tables).
Offline only; real-node output must still be confirmed in S4.
"""
import re

BAR = re.compile(r'={20,}$')
HEAD = re.compile(r'(\d+)\s+(\S+)$')
ATTR = re.compile(r'([A-Za-z_]\w*)(?:\s{2,}(.*))?$')
ENUM = re.compile(r'(-?\d+) \((\w+)\)$')
ERROR = re.compile(r'^(ERROR|Unknown command|Invalid|Syntax error)', re.I | re.M)


def has_error(text):
    return bool(ERROR.search(text))


def parse_value(raw):
    """Return {'raw','value','label'?}. Scalars are converted; structs/arrays are kept as raw lines."""
    raw = (raw or '').strip()
    out = {'raw': raw}
    m = ENUM.fullmatch(raw)
    if m: out.update(value=int(m.group(1)), label=m.group(2))
    elif re.fullmatch(r'-?\d+', raw): out['value'] = int(raw)
    elif raw in ('true', 'false'): out['value'] = raw == 'true'
    else: out['value'] = raw
    return out


def parse_get(text):
    """Parse get/lget block output -> list of {'proxy','ldn','attributes':{name:{raw,value,label?,items?}}}.
    Layout: bar, '<proxy> <ldn>', bar, attribute lines (continuations start with '>>>')."""
    mos, cur, last, state = [], None, None, 'start'   # start|head|attrs
    for line in text.replace('\r', '').split('\n'):
        if BAR.fullmatch(line):
            state = 'head' if state in ('start', 'attrs') else 'attrs'; continue
        if state == 'head':
            h = HEAD.fullmatch(line.strip())
            if h: cur = {'proxy': int(h.group(1)), 'ldn': h.group(2), 'attributes': {}}; mos.append(cur); last = None
            continue
        if state != 'attrs' or cur is None or not line.strip(): continue
        if line.lstrip().startswith('>>>'):
            if last: cur['attributes'][last].setdefault('items', []).append(line.strip()[3:].strip())
            continue
        m = ATTR.fullmatch(line.rstrip())
        if m and not line.startswith(' '):
            cur['attributes'][m.group(1)] = parse_value(m.group(2)); last = m.group(1)
    return mos


def parse_pr(text):
    """Parse pr/lpr listing -> list of LDN strings (lines '<proxy> <LDN>')."""
    out = []
    for line in text.replace('\r', '').split('\n'):
        m = re.fullmatch(r'\s*\d+\s+([A-Za-z]\w*=\S+)\s*', line)
        if m: out.append(m.group(1))
    return out


def parse_get_table(text):
    """Parse lget output with an attribute filter (live format): header 'MO  Attribute  Value', rows
    '<last RDN>  <attribute>  <value>' (value may be empty; continuation lines start with '>>>').
    Returns list of {'mo': last RDN, 'attribute', ...value fields}."""
    rows, state = [], 0
    for line in text.replace('\r', '').split('\n'):
        if BAR.fullmatch(line.strip()) or re.fullmatch(r'={20,}', line.strip()):
            state += 1; continue
        if state < 2: continue
        if line.lstrip().startswith('>>>'):
            if rows: rows[-1].setdefault('items', []).append(line.strip()[3:].strip())
            continue
        m = re.match(r'([A-Za-z]\w*=\S+)\s+([A-Za-z_]\w*)(?:\s+(.*))?$', line.strip())   # attribute names wider than the column are separated by one space
        if m: rows.append(dict(mo=m.group(1), attribute=m.group(2), **parse_value(m.group(3))))
    return rows


# The single write form the engine can emit (from M3 'update' proposals): lset ^<full LDN>$ <attribute> <int|bool|safe string token>
WRITE_RE = re.compile(r'lset \^([A-Za-z][\w=,.\-]*)\$ ([A-Za-z]\w*) (-?\d+|true|false|[A-Za-z0-9_.:/@+-]{1,128})', re.ASCII)
