"""Offline runtime path selection from trusted synthetic evidence; never executes writes."""
from operational_planner import Planner
from command_generator import LDN

class RuntimeReasoner:
    def __init__(self, planner=None): self.planner=planner or Planner()
    def evaluate(self, request, evidence):
        p=self.planner.plan(**request)
        out=dict(status='BLOCKED',reason='',steps=[],execution_authorized=False,live=False)
        def stop(reason): out['reason']=reason; return out
        if p['status']!='PLANNED': return stop(p['reason'])
        if p['template']=='READ': return stop('Use M4 read coordinator for read operations')
        q=p['proposal']; e=evidence
        if not isinstance(e,dict) or e.get('live') is not False or e.get('release')!=q['model_release'] or e.get('ldn')!=q['target_ldn'] or e.get('class')!=q['class'] or e.get('unique') is not True or not isinstance(e.get('session_id'),str) or not e['session_id']: return stop('Missing or inconsistent synthetic target evidence')
        if e.get('preconditions_satisfied') is not True: return stop('Reviewed preconditions not established')
        attr=request['attribute']; old=e.get('original_value'); g=self.planner.g
        if attr=='administrativeState': return stop('Lifecycle attribute updates require separate policy')
        rollback=g.generate('update',request['mo'],request['ldn'],attr,old,request.get('release'))
        if rollback['status']!='PROPOSED': return stop('Original value not recoverable')
        old=rollback['reasoning']['normalized_value']; new=q['reasoning']['normalized_value']; changed=old!=new
        state=None
        if p['template']=='UPDATE_WITH_LOCK':
            raw=e.get('administrative_state'); mapping=p['state_mapping']; hits=[v for k,v in mapping.items() if type(raw) in (int,str) and str(raw) in (k,v)]
            if len(hits)!=1 or hits[0] not in ('LOCKED','UNLOCKED'): return stop('Unknown or transitional administrative state')
            state=hits[0]
            if changed and state=='UNLOCKED':
                if q['class']!='GNBDU.NRCellDU': return stop('Unlock dependency policy not implemented for class')
                refs=e.get('nRSectorCarrierRef'); targets=e.get('reference_targets')
                if not isinstance(refs,list) or not refs: return stop('Required nRSectorCarrierRef missing')
                if len(refs)!=1: return stop('Multiple carrier dependencies not supported')
                ref=refs[0]
                if not isinstance(ref,str) or not LDN.fullmatch(ref) or ref.split(',')[-1].split('=')[0]!='NRSectorCarrier': return stop('Invalid carrier reference')
                rp=g.generate('state','NRSectorCarrier',ref,release=q['model_release'])
                if rp['status']!='PROPOSED': return stop('Carrier reference path invalid')
                if not isinstance(targets,list) or len(targets)!=1 or targets[0]!=dict(ldn=ref,**{'class':'GNBDU.NRSectorCarrier'},session_id=e['session_id'],unique=True): return stop('Referenced carrier existence not established')
        skip=set()
        if not changed: skip.update(('lock_if_needed','verify_locked','modify','restore_original_state'))
        elif state=='LOCKED': skip.update(('lock_if_needed','restore_original_state'))
        out.update(status='NO_CHANGE' if not changed else 'PATH_SELECTED',reason='Synthetic evidence only; no execution authorized',steps=[s for s in p['steps'] if s['name'] not in skip],original_value=old,requested_value=new,original_state=state,recovery_proposal=rollback,session_id=e['session_id'])
        return out
