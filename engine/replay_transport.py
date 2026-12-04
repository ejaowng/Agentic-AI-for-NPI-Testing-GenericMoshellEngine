"""Offline replay transport: answers read-only Moshell commands from a real `get .` capture (raw text out).
Not a Moshell emulator: supports only lt, pr, lpr, lget in the exact shapes the engine generates."""
import re
import moshell_parser as P


class ReplayTransport:
    live = False

    def __init__(self, capture_path, release=None):
        t = open(capture_path, encoding='cp1252', errors='replace', newline='').read()
        m = re.search(r'(MSRBS_NODE_MODEL_\S+)', t[t.index('get .'):]); self.release = release or m.group(1)
        self.mos = {x['ldn']: x for x in P.parse_get(t[t.index('get .'):])}
        root = next(l for l in self.mos if ',' not in l and l.startswith('ManagedElement='))
        self.root = root; self.log = []

    def open(self): return {'release': self.release, 'root': self.root}
    def close(self): pass

    def run(self, command):
        self.log.append(command); parts = command.split()
        if parts[0] == 'lt': return '\n'.join(['Loaded MOs'])
        if parts[0] == 'pr':                                   # pr ^Class=
            pat = re.compile(parts[1].replace('^', '', 1), re.I)
            return '\n'.join('%d %s' % (i, l) for i, l in enumerate(self.mos) if re.search(r'(^|,)' + pat.pattern, l, re.I)) + '\n'
        if parts[0] in ('lpr', 'lget'):
            ldn = parts[1].strip('^$')
            ldn = ldn.split(',', 1)[1] if ldn.startswith('ManagedElement=') else ldn
            mo = self.mos.get(ldn)
            if mo is None: return ''
            if parts[0] == 'lpr': return '%d %s\n' % (mo['proxy'], ldn)
            attrs = parts[2].strip('^$') if len(parts) > 2 else None
            sel = {k: v for k, v in mo['attributes'].items() if attrs is None or k.casefold() == attrs.casefold()}
            bar = '=' * 100; lines = [bar, '%d %s' % (mo['proxy'], ldn), bar]
            for k, v in sel.items():
                lines.append('%-36s %s' % (k, v['raw']))
                lines += [' >>> ' + i for i in v.get('items', [])]
            return '\n'.join(lines) + '\n'
        raise ValueError('Unsupported replay command: ' + command)
