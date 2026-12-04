"""Read-only execution coordinator. Transport is injected by trusted local code.
No live transport or credentials included. Never executes mutation proposals.
"""
from command_generator import Generator
from dataclasses import dataclass
import re, json, argparse

@dataclass(frozen=True)
class Session:
    node: str
    release: str
    session_id: str
    root: str

class Adapter:
    def __init__(self, transport, allowed_node, generator=None, timeout=30):
        self.transport=transport; self.allowed_node=allowed_node
        self.generator=generator or Generator(); self.timeout=timeout
    def execute(self,node,operation,mo,ldn=None,attribute=None,value=None):
        out={'status':'BLOCKED','node':node,'operation':operation,'events':[], 'live':False}
        def stop(reason,status='BLOCKED'):
            out.update(status=status,reason=reason); return out
        if node!=self.allowed_node: return stop('Node not allowlisted')
        if operation not in ('discover','read','state'): return stop('M4 read-only; mutations disabled')
        p=self.generator.generate(operation,mo,ldn,attribute,value)
        if p['status']!='PROPOSED': return stop(p.get('reason','Invalid proposal'))
        session=None
        try:
            session=self.transport.open(node,timeout=self.timeout)
            if not isinstance(session,Session) or session.node!=node or not session.session_id or session.release!=p['model_release']:
                return stop('Session identity or release mismatch')
            out['live']=bool(self.transport.live)
            # Only strip a root if it exactly matches the independently observed session root.
            target=ldn
            if ldn and ldn.startswith('ManagedElement='):
                root,sep,tail=ldn.partition(',')
                if root!=session.root: return stop('ManagedElement identity mismatch')
                target=tail if sep else root
            def run(command):
                if command.split()[0] not in ('lt','pr','lpr','lget','lst'): raise ValueError('Command not read-only')
                reply=self.transport.run(session,command,timeout=self.timeout)
                out['events'].append({'command':command,'ok':reply.get('ok') is True})
                if reply.get('session_id')!=session.session_id or reply.get('ok') is not True: raise ValueError('Command failure or session mismatch')
                return reply
            run(p['commands'][0]); leaf=p['class'].rsplit('.',1)[-1]
            if operation=='discover':
                r=run(p['commands'][1]); matches=r.get('matches')
                if not isinstance(matches,list) or any(not isinstance(m,dict) or m.get('class')!=p['class'] or not isinstance(m.get('ldn'),str) or m['ldn'].split(',')[-1].split('=')[0]!=leaf for m in matches): return stop('Unverified discovery output')
                if len({m['ldn'].casefold() for m in matches})!=len(matches): return stop('Ambiguous discovery output')
                out['matches']=matches
            else:
                r=run('lpr ^'+target+'$'); matches=r.get('matches')
                if not isinstance(matches,list) or len(matches)!=1 or matches[0]!={'ldn':target,'class':p['class']}: return stop('Target not uniquely verified')
                cmd=('lget ^'+target+'$ ^'+attribute+'$') if operation=='read' else ('lst ^'+target+'$')
                r=run(cmd)
                if r.get('ldn')!=target or r.get('class')!=p['class']: return stop('Read result identity mismatch')
                if operation=='read' and (r.get('attribute')!=attribute or 'value' not in r): return stop('Missing or mismatched attribute result')
                if operation=='state' and not isinstance(r.get('state'),dict): return stop('Missing state result')
                out['result']=r.get('value') if operation=='read' else r['state']
            out.update(status='SUCCESS',reason='Read-only operation completed')
            return out
        except Exception as exc:
            return stop(type(exc).__name__,'ERROR')
        finally:
            if session is not None:
                try: self.transport.close(session)
                except Exception: out.update(status='ERROR',reason='Session close failed')

class FixtureTransport:
    """Synthetic structured replies, not a Moshell emulator or raw-output parser."""
    live=False
    def __init__(self,session,replies): self.session=session; self.replies=list(replies); self.commands=[]; self.closed=False
    def open(self,node,timeout): return self.session
    def run(self,session,command,timeout):
        self.commands.append(command)
        expected,reply=self.replies.pop(0)
        if expected!=command: raise ValueError('Unexpected command')
        if isinstance(reply,Exception): raise reply
        return dict(reply)
    def close(self,session): self.closed=True

if __name__=='__main__':
    g=Generator(); release=g.r.k.model['release']; node='DEMO'; root='ManagedElement=1'; target='GNBDUFunction=1,NRCellDU=1'; cls=g.r.k.resolve('NRCellDU'); sid='fixture'
    def reply(**kw): return dict(ok=True,session_id=sid,**kw)
    t=FixtureTransport(Session(node,release,sid,root),[('lt ^NRCellDU$',reply()),('lpr ^'+target+'$',reply(matches=[dict(ldn=target,**{'class':cls})])),('lget ^'+target+'$ ^administrativeState$',reply(ldn=target,attribute='administrativeState',value=1,**{'class':cls}))])
    print(json.dumps(Adapter(t,node,g).execute(node,'read','NRCellDU',root+','+target,'administrativeState'),indent=2))
