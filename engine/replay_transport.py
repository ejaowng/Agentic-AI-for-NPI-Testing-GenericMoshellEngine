"""Offline replay transport: answers read-only Moshell commands from a real `get .` capture (raw text out).
Not a Moshell emulator: supports only lt, pr, lpr, lget in the exact shapes the engine generates."""
import re
import moshell_parser as P


class ReplayTransport:
    live = False

    def __init__(self, capture_path, release=None, writable=False, faults=None):
        self.writable = writable; self.faults = faults or {}; self.nwrites = 0
        t = open(capture_path, encoding='cp1252', errors='replace', newline='').read()
        m = re.search(r'(MSRBS_NODE_MODEL_\S+)', t[t.index('get .'):]); self.release = release or m.group(1)
        self.mos = {x['ldn']: x for x in P.parse_get(t[t.index('get .'):])}
        root = next(l for l in self.mos if ',' not in l and l.startswith('ManagedElement='))
        self.root = root; self.log = []; self.loaded = set()   # like Moshell: lpr/lget only see MOs of classes loaded with lt

    def open(self): self.tainted = False; self.opens = getattr(self, 'opens', 0) + 1; return {'release': self.release, 'root': self.root}
    def close(self): pass
    def can_write(self, root): return self.writable

    def write(self, command, timeout=None):
        if not self.writable: raise PermissionError('Writes disabled')
        m = P.WRITE_RE.fullmatch(command)
        if not m: raise PermissionError('Not a permitted write command')
        ldn, attr, tok = m.groups(); ldn = ldn.split(',', 1)[1] if ldn.startswith('ManagedElement=') else ldn
        mo = self.mos.get(ldn); self.log.append(command)
        if mo is None or attr not in mo['attributes']: return 'ERROR: MO or attribute not found\n'
        f = self.faults; mode = f.get('mode') if f and self.nwrites >= f.get('skip', 0) and (f.get('times') is None or self.nwrites < f['times']) else None; self.nwrites += 1
        if mode == 'error': raise RuntimeError('simulated transport failure')
        if mode == 'hang': self.tainted = True; raise TimeoutError('simulated: no prompt')       # value unknown to caller; node unchanged
        if mode == 'ignore': return 'Set 1 MOs\n'
        if mode == 'corrupt': tok = str(int(tok) + 1) if re.fullmatch(r'-?\d+', tok) else ('false' if tok == 'true' else 'true')
        mo['attributes'][attr] = P.parse_value(tok)
        return 'Set 1 MOs\n'

    def run(self, command, timeout=None):
        if getattr(self, 'tainted', False): raise RuntimeError('session tainted')
        self.log.append(command); parts = command.split()
        if parts[0] == 'lt': self.loaded.add(parts[1].strip('^$')); return 'Loaded MOs\n'
        if parts[0] == 'pr':                                   # pr ^Class=
            pat = re.compile(parts[1].replace('^', '', 1), re.I)
            return '\n'.join('%d %s' % (i, l) for i, l in enumerate(self.mos) if re.search(r'(^|,)' + pat.pattern, l, re.I)) + '\n'
        if parts[0] in ('lpr', 'lget'):
            ldn = parts[1].strip('^$')
            ldn = ldn.split(',', 1)[1] if ldn.startswith('ManagedElement=') else ldn      # live Moshell anchors on the full LDN
            mo = self.mos.get(ldn)
            if mo is not None and ldn.split(',')[-1].split('=')[0] not in self.loaded: mo = None
            bar = '=' * 100
            if parts[0] == 'lpr': return '%s\nProxy  MO\n%s\n' % (bar, bar) + ('%5d  %s\n' % (mo['proxy'], ldn) if mo else '')
            if mo is None: return '%s\nMO  Attribute  Value\n%s\n%s\nTotal: 0 MOs\n' % (bar, bar, bar)
            attr = parts[2].strip('^$'); lines = [bar, 'MO                                                      Attribute         Value', bar]
            for k, v in mo['attributes'].items():
                if k.casefold() == attr.casefold():
                    lines.append('%-55s  %-30s  %s' % (ldn.split(',')[-1], k, v['raw'])); lines += [' >>> ' + i for i in v.get('items', [])]
            return '\n'.join(lines + [bar, 'Total: 1 MOs']) + '\n'
        raise ValueError('Unsupported replay command: ' + command)
