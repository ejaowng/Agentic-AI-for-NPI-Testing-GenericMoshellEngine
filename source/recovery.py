"""Synthetic-only transaction demonstration. No command transport or live writes."""
from runtime_reasoner import RuntimeReasoner

class FixtureNode:
    def __init__(self,evidence, faults=None):
        self.e=dict(evidence); self.value=evidence['original_value']; self.state=evidence.get('administrative_state'); self.faults=dict(faults or {}); self.events=[]
    def read(self,phase):
        if self.faults.get(phase)=='unavailable': raise RuntimeError('read unavailable')
        return self.value,self.state
    def change(self,phase,value=None,state=None):
        self.events.append(phase); fault=self.faults.get(phase)
        if fault=='before': raise RuntimeError(phase)
        if fault!='ignored':
            if value is not None: self.value=value
            if state is not None: self.state=state
        if fault=='after': raise RuntimeError(phase)

class RecoveryEngine:
    def __init__(self,reasoner=None): self.reasoner=reasoner or RuntimeReasoner()
    def run(self,request,node):
        if type(node) is not FixtureNode or node.e.get('live') is not False:
            return dict(status='BLOCKED',live=False,execution_authorized=False)
        p=self.reasoner.evaluate(request,node.e)
        out=dict(status='BLOCKED',live=False,execution_authorized=False,events=[],reason=p['reason'])
        if p['status'] not in ('PATH_SELECTED','NO_CHANGE'): return out
        old,new=p['original_value'],p['requested_value']; state=p['original_state']; orig={'LOCKED':0,'UNLOCKED':1}.get(state)
        # Fixture contract uses normalized numeric values and numeric lifecycle states.
        def verify(phase,value,admin):
            actual=node.read(phase)
            if actual!=(value,admin): raise RuntimeError('verification mismatch: '+phase)
        def finish(status,reason):
            out.update(status=status,reason=reason,events=list(node.events)); return out
        if orig is None: orig=node.e.get('administrative_state')
        try: verify('initial',old,orig)
        except RuntimeError as exc: return finish('BLOCKED',str(exc))
        if p['status']=='NO_CHANGE': return finish('NO_CHANGE','Initial value and state verified')
        lock=any(s['name']=='lock_if_needed' for s in p['steps']); locked=any(s['name']=='verify_locked' for s in p['steps']); workstate=0 if locked else orig
        try:
            if lock: node.change('lock',state=0)
            verify('before_modify',old,workstate)
            node.change('modify',value=new)
            verify('verify_value',new,workstate)
            if lock: node.change('restore_state',state=orig)
            verify('final',new,orig)
            return finish('SUCCESS','Desired value and original state verified')
        except RuntimeError as exc:
            failure=str(exc)
        try:
            value,admin=node.read('reconcile')
            if value not in (old,new) or admin not in (orig,workstate): raise RuntimeError('Unexpected state; manual reconciliation required')
            if value!=old:
                if locked and admin!=0: node.change('recovery_lock',state=0)
                verify('recovery_before_value',value,workstate)
                node.change('recovery_value',value=old)
                verify('recovery_verify_value',old,workstate)
            value,admin=node.read('recovery_state')
            if value!=old: raise RuntimeError('Original value not restored')
            if admin!=orig: node.change('recovery_restore_state',state=orig)
            verify('recovery_final',old,orig)
            return finish('FAILED_RECOVERED',failure)
        except RuntimeError as exc: return finish('FAILED_UNRESOLVED',failure+'; '+str(exc))
