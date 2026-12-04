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
            ldn = ldn.split(',', 1)[1] if ldn.startswith('ManagedElement=') else ldn      # live Moshell anchors on the full LDN
            mo = self.mos.get(ldn)
            bar = '=' * 100
            if parts[0] == 'lpr': return '%s\nProxy  MO\n%s\n' % (bar, bar) + ('%5d  %s\n' % (mo['proxy'], ldn) if mo else '')
            if mo is None: return '%s\nMO  Attribute  Value\n%s\n%s\nTotal: 0 MOs\n' % (bar, bar, bar)
            attr = parts[2].strip('^$'); lines = [bar, 'MO                                                      Attribute         Value', bar]
            for k, v in mo['attributes'].items():
                if k.casefold() == attr.casefold():
                    lines.append('%-55s  %-30s  %s' % (ldn.split(',')[-1], k, v['raw'])); lines += [' >>> ' + i for i in v.get('items', [])]
            return '\n'.join(lines + [bar, 'Total: 1 MOs']) + '\n'
        raise ValueError('Unsupported replay command: ' + command)
