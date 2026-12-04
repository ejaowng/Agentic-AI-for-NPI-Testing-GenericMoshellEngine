"""Telecom Execution Engine facade (S2 minimum): knowledge -> reasoning -> command generation -> transport -> parse.
Read-only. Reuses M1 Knowledge, M2/M3 Generator unchanged. M6-M8 are intentionally not wired until S6.
A transport is any object with: live(bool), open() -> {'release','root'}, run(command) -> raw text, close().
"""
import re
from command_generator import Generator
from reasoning import Reasoner
from query_knowledge import Knowledge
import moshell_parser as P

MAX_INSTANCES = 50          # safety cap on instances read per request
MAX_ATTRS = 50


class Engine:
    def __init__(self, transport=None, generator=None, replay_release_override=False, store=None, log=None):
        self.g = generator or Generator(); self.k = self.g.r.k; self.t = transport
        self.override = replay_release_override   # only for offline replay of a different MOM release
        self.store = store; self.log = log; self._models = {}; self.model_info = None; self.on_raw = None

    # ---------- knowledge ----------
    def _prep(self):
        """With a live transport + store, bind to the node's exact-release model before answering knowledge queries."""
        if self.store is None or self.t is None or self.override or self.model_info: return
        try: self.t.open(); self._use_model(self.t.release)
        except Exception: pass
        finally:
            try: self.t.close()
            except Exception: pass

    def find_mo(self, term): self._prep(); return {'matches': self.k.search(term)}

    def describe_mo(self, mo):
        self._prep()
        n = self.k.resolve(mo); c = self.k.model['classes'][n]
        return {'class': n, 'description': (c.get('summary') or {}).get('description', ''),
                'attribute_count': len(c['attributes']), 'action_count': len(c['actions']),
                'actions': sorted(c['actions']), 'addressable': bool(self._paths(n)),
                'ldn_paths': [p for p in self._paths(n)]}

    def list_attributes(self, mo):
        self._prep()
        n = self.k.resolve(mo); a = self.k.model['classes'][n]['attributes']
        return {'class': n, 'attributes': [{'name': x, 'type': d['type'], 'flags': d.get('flags', [])} for x, d in sorted(a.items())]}

    def list_children(self, mo):
        self._prep()
        n = self.k.resolve(mo)
        return {'class': n, 'children': sorted({x['child'] for x in self.k.model['containment'] if x['parent'] == n}),
                'parents': sorted({x['parent'] for x in self.k.model['containment'] if x['child'] == n})}

    def get_attribute(self, mo, attribute): self._prep(); return self.k.attribute(mo, attribute)

    def _paths(self, cls):
        leaf = cls.rsplit('.', 1)[-1]; out = []
        for p in self.k.model['ldn_paths']:
            path = re.findall(r'([A-Za-z][A-Za-z0-9_]*)\[', p['raw'].split('   ')[0])
            if path and path[-1] == leaf: out.append(','.join(path))
        return out

    # ---------- execution (read-only) ----------
    def _use_model(self, release):
        """Select (or build, read-only) the knowledge model for this exact release. Raises PermissionError if none."""
        if release not in self._models:
            try: path, how = self.store.ensure(release, self.t, self.log)
            except Exception as ex: raise PermissionError('No valid knowledge model for node release (%s: %s)' % (type(ex).__name__, ex))
            self._models[release] = (Generator(Reasoner(Knowledge(path))), how)
        self.g, how = self._models[release]; self.k = self.g.r.k; self.model_info = {'release': release, 'how': how}
        return how

    def _session(self, out):
        info = self.t.open()
        if self.store is not None and not self.override:
            try: out['model'] = self._use_model(info['release'])
            except PermissionError: self.t.close(); raise
        out['node_release'] = info['release']; out['model_release'] = self.k.model['release']
        if info['release'] != self.k.model['release']:
            if not self.override: raise PermissionError('Node MOM release differs from model release; blocked')
            out['warning'] = 'REPLAY ONLY: node capture release differs from model release; not valid for live use'
        return info

    def _run(self, out, command):
        if command.split()[0] not in ('lt', 'pr', 'lpr', 'lget', 'lst'): raise PermissionError('Command not read-only')
        text = self.t.run(command)
        out['commands'].append(command)
        if self.on_raw: self.on_raw(command, text)
        if P.has_error(text): raise RuntimeError('Moshell error output for: ' + command)
        return text

    def _blocked(self, out, reason, status='BLOCKED'): out.update(status=status, reason=reason); return out

    def discover_instances(self, mo, name_filter=None):
        out = {'operation': 'discover', 'commands': [], 'live': bool(getattr(self.t, 'live', False)), 'status': 'BLOCKED'}
        if self.t is None: return self._blocked(out, 'No transport configured')
        p = self.g.generate('discover', mo)
        if p['status'] != 'PROPOSED': return self._blocked(out, p.get('reason', 'rejected'))
        out['class'] = p['class']; leaf = p['class'].rsplit('.', 1)[-1]
        try:
            info = self._session(out)
            self._run(out, p['commands'][0]); ldns = P.parse_pr(self._run(out, p['commands'][1]))
            # exact class check by last RDN; names are case-insensitive in Moshell so compare case-sensitively here
            ldns = [l for l in ldns if l.split(',')[-1].split('=')[0] == leaf]
            if name_filter: ldns = [l for l in ldns if name_filter.casefold() in l.casefold()]
            out.update(status='SUCCESS', total=len(ldns), instances=ldns[:MAX_INSTANCES], truncated=len(ldns) > MAX_INSTANCES, root=info['root'])
        except PermissionError as e: return self._blocked(out, str(e))
        except Exception as e: return self._blocked(out, '%s: %s' % (type(e).__name__, e), 'ERROR')
        finally:
            try: self.t.close()
            except Exception: pass
        return out

    def read_one(self, out, mo, t, root, a, check_unique=True):
        """Verified single read inside an open session. t = LDN without the ManagedElement root. Raises ValueError if unverified."""
        full = t if t == root else root + ',' + t
        p = self.g.generate('read', mo, full, a)       # M1/M2/M3 validation + command (full LDN, as Moshell anchors on it)
        if p['status'] != 'PROPOSED': raise PermissionError('%s: %s' % (a, p.get('reason', 'rejected')))
        if check_unique and P.parse_pr(self._run(out, p['commands'][1])) != [t]: raise ValueError('Target not uniquely verified: ' + t)
        rows = P.parse_get_table(self._run(out, p['commands'][-1]))
        if len(rows) != 1 or rows[0]['mo'] != t.split(',')[-1] or rows[0]['attribute'] != a: raise ValueError('Unverified read result for %s %s' % (t, a))
        return {k: v for k, v in rows[0].items() if k not in ('mo', 'attribute')}

    def read_attributes(self, mo, attributes, ldn=None, name_filter=None):
        """Read one or more attributes. Without ldn: discover instances of the class first (generic)."""
        out = {'operation': 'read', 'commands': [], 'live': bool(getattr(self.t, 'live', False)), 'status': 'BLOCKED'}
        if self.t is None: return self._blocked(out, 'No transport configured')
        if not isinstance(attributes, list) or not attributes or len(attributes) > MAX_ATTRS: return self._blocked(out, 'attributes must be a list of 1..%d names' % MAX_ATTRS)
        try:
            info = self._session(out); root = info['root']
            if ldn is None:
                d = self.g.generate('discover', mo)
                if d['status'] != 'PROPOSED': return self._blocked(out, d.get('reason', 'rejected'))
                leaf = d['class'].rsplit('.', 1)[-1]; self._run(out, d['commands'][0])
                ldns = [l for l in P.parse_pr(self._run(out, d['commands'][1])) if l.split(',')[-1].split('=')[0] == leaf]
                if name_filter: ldns = [l for l in ldns if name_filter.casefold() in l.casefold()]
                out['total_instances'] = len(ldns); targets = ldns[:MAX_INSTANCES]; out['truncated'] = len(ldns) > MAX_INSTANCES
            else:
                d = self.g.generate('discover', mo)                      # load this class's MOs first (Moshell only knows loaded MOs)
                if d['status'] != 'PROPOSED': return self._blocked(out, d.get('reason', 'rejected'))
                self._run(out, d['commands'][0])
                targets = [ldn.split(',', 1)[1] if ldn.startswith('ManagedElement=') and ldn.split(',')[0] == root else ldn]
                if ldn.startswith('ManagedElement=') and ldn.split(',')[0] != root: return self._blocked(out, 'ManagedElement identity mismatch')
            if not targets: return self._blocked(out, 'No matching instance found')
            results = []
            for t in targets:
                row = {'ldn': t, 'attributes': {}}
                for i, a in enumerate(attributes): row['attributes'][a] = self.read_one(out, mo, t, root, a, check_unique=(ldn is not None or i == 0))
                results.append(row)
            out.update(status='SUCCESS', reason='Read-only operation completed', class_=self.k.resolve(mo), results=results)
            out['class'] = out.pop('class_')
        except PermissionError as e: return self._blocked(out, str(e))
        except Exception as e: return self._blocked(out, '%s: %s' % (type(e).__name__, e), 'ERROR')
        finally:
            try: self.t.close()
            except Exception: pass
        return out
