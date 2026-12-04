"""Offline conditional plans; no execution or authorization. Rules supplied by trusted local code only."""
import argparse,json
from command_generator import Generator

class Planner:
    def __init__(self,generator=None,rules=None):
        self.g=generator or Generator(); self.rules=dict(rules or {})
    def plan(self,operation,mo,ldn=None,attribute=None,value=None,release=None):
        p=self.g.generate(operation,mo,ldn,attribute,value,release)
        out={'status':p['status'],'reason':p['reason'],'proposal':p,'steps':[],'execution_authorized':False,'live':False}
        if p['status']!='PROPOSED': return out
        def step(name,command=None,**kw):
            out['steps'].append(dict(name=name,**({'command':command} if command else {}),**kw))
        if operation in ('discover','read','state'):
            out['template']='READ'
            step('verify_session_and_release')
            for i,c in enumerate(p['commands']): step('read_only_command',c,require='successful response and exact target identity where applicable')
            out['status']='PLANNED'; return out
        if operation!='update':
            out.update(status='BLOCKED',reason='Standalone lifecycle operations require separate policy'); return out
        key=(p['model_release'],p['class'],attribute)
        rule=self.rules.get(key)
        if not isinstance(rule,dict) or rule.get('template') not in ('UPDATE_DIRECT','UPDATE_WITH_LOCK') or not isinstance(rule.get('source'),str) or not rule['source'].strip() or rule.get('reviewed') is not True:
            out.update(status='BLOCKED',reason='No reviewed release-specific operational rule'); return out
        template=rule['template']; out.update(template=template,rule_source=rule['source'],status='PLANNED',reason='Conditional offline plan; execution disabled')
        load,target,read,write,verify=p['commands']
        state=None
        if template=='UPDATE_WITH_LOCK':
            state=self.g.generate('read',mo,ldn,'administrativeState',release=release)
            lock=self.g.generate('lock',mo,ldn,release=release); unlock=self.g.generate('unlock',mo,ldn,release=release)
            if any(x['status']!='PROPOSED' for x in (state,lock,unlock)):
                out.update(status='BLOCKED',reason='Lifecycle commands unavailable'); return out
            a=self.g.r.k.model['classes'][p['class']]['attributes']['administrativeState']; e=self.g.r.k.model['enums'].get(a['type'].removeprefix('enumRef:'),{}).get('values',{})
            if not {'LOCKED','UNLOCKED'} <= set(e.values()) or len(set(e.values())) != len(e):
                out.update(status='BLOCKED',reason='Administrative state mapping not supported'); return out
            out['state_mapping']=e
        step('verify_session_release_and_authorization'); step('load',load); step('identify_exact_target',target,require='exactly one matching identity'); step('evaluate_reviewed_preconditions',require='all known and satisfied'); step('capture_original_value',read,save='original_value',require='value is recoverable and rollback validated');
        if state:
            step('capture_original_state',state['commands'][-1],save='original_state',require='LOCKED or UNLOCKED'); step('lock_if_needed',lock['commands'][-2],when='original_state == UNLOCKED and change needed'); step('verify_locked',state['commands'][-1],when='change needed',require='LOCKED')
        step('modify',write,when='original_value differs from requested value'); step('verify_value',verify,require='requested normalized value')
        if state:
            step('restore_original_state',unlock['commands'][-2],when='original_state == UNLOCKED and this plan locked target'); step('verify_original_state',state['commands'][-1],require='original_state')
        out['recovery']={'on_failure':'stop forward execution; reconcile actual state; restore original value and state only through validated recovery; verify or report unresolved','implemented':False}
        return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation');p.add_argument('mo');p.add_argument('--ldn');p.add_argument('--attribute');p.add_argument('--value');p.add_argument('--release');print(json.dumps(Planner().plan(**vars(p.parse_args())),indent=2))
