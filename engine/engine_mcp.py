"""MCP server = existing M5 Server + generic engine tools. mcp_server.py is unchanged (its 5-tool tests still pass).
Default: no transport -> execution tools return BLOCKED. Replay/live transports are injected by trusted local code only.
"""
import os, sys
from mcp_server import Server, S, MO, ATTR, LDN, tool, valid, main
from engine import Engine
from config_engine import ConfigEngine

NAMES = {'type': 'array', 'items': {'type': 'string', 'minLength': 1, 'maxLength': 128}, 'minItems': 1, 'maxItems': 50}
NEW = [tool('describe_mo', 'Describe an MO class from the knowledge model; offline.', {'mo': MO}, ['mo']),
       tool('list_attributes', 'List all attributes (type, flags) of an MO class; offline.', {'mo': MO}, ['mo']),
       tool('list_children', 'List child and parent MO classes by containment; offline.', {'mo': MO}, ['mo']),
       tool('discover_instances', 'Discover MO instance LDNs of a class on the node (read-only).', {'mo': MO, 'name_filter': S('Optional substring of the LDN')}, ['mo']),
       tool('read_attributes', 'Read one or more attributes. Without ldn, discovers instances first (read-only).', {'mo': MO, 'attributes': NAMES, 'ldn': LDN, 'name_filter': S('Optional substring of the LDN')}, ['mo', 'attributes'])]

CHG = {'type': 'object', 'additionalProperties': False, 'required': ['mo', 'attribute', 'value'], 'properties': {
    'mo': MO, 'attribute': ATTR, 'value': {'anyOf': [{'type': 'string', 'maxLength': 128}, {'type': 'integer'}, {'type': 'boolean'}]},
    'instance': S('Exact instance id (the value after the last "=" in the LDN)'), 'ldn': LDN}}
PID = S('Plan id returned by plan_changes')
NEW += [tool('plan_changes', 'Plan configuration changes (read-only; changes nothing). Writable enum/integer/boolean attributes and strings that are a single safe token ([A-Za-z0-9_.:/@+-], 1..128). Every change becomes an item with validity, current/requested value, generated write/readback/restore command (or null + capability gap), MOM findings (impact|prerequisite|applicability|usage), prerequisite evaluations on live values for the change AND restore direction (SATISFIED|VIOLATED|NOT_APPLICABLE|UNRESOLVED), warnings, and a disposition EXECUTABLE|NO_CHANGE|PLAN_ONLY|INVALID. Status PLANNED | PARTIAL (kept for review, never executable) | NO_CHANGE | REJECT. Operational impact and unresolved prerequisites are WARNINGS for the operator; only blockers[] (a confirmed VIOLATED prerequisite) or INVALID/PLAN_ONLY items prevent execution.', {'changes': {'type': 'array', 'items': CHG, 'minItems': 1, 'maxItems': 10}}, ['changes']),
        tool('apply_plan', 'WRITE. Execute a complete PLANNED plan (all items, no subsets) with readback verification and automatic recovery. Call only after the operator has approved this plan_id and its warnings; no further authorization is required. Refused for PARTIAL/expired/used plans, on drift, or when a mandatory prerequisite is confirmed VIOLATED on live values.', {'plan_id': PID}, ['plan_id']),
        tool('restore_plan', 'WRITE. Restore original values of an applied plan and verify by readback. Only when the operator requests restoration.', {'plan_id': PID}, ['plan_id'])]


def _valid(v, s):
    if s.get('type') == 'object':
        return isinstance(v, dict) and set(s['required']) <= v.keys() and v.keys() <= s['properties'].keys() and all(_valid(x, s['properties'][k]) for k, x in v.items())
    if s.get('type') == 'array':
        return isinstance(v, list) and s['minItems'] <= len(v) <= s['maxItems'] and all(_valid(x, s['items']) for x in v)
    return valid(v, s)


class EngineServer(Server):
    def __init__(self, engine=None, runtime_dir=None):
        super().__init__(); self.engine = engine or Engine()
        self.config = ConfigEngine(self.engine, runtime_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'runtime'))

    def call(self, name, args):
        self.engine._prep(); self.g = self.engine.g; self.k = self.engine.k    # original tools use the node-matched model
        spec = next((t['inputSchema'] for t in NEW if t['name'] == name), None)
        if spec is None: return super().call(name, args)
        if not isinstance(args, dict) or not set(spec['required']) <= args.keys() or not args.keys() <= spec['properties'].keys() or any(not _valid(v, spec['properties'][k]) for k, v in args.items()): raise ValueError('Invalid tool arguments')
        e = self.engine
        if name in ('describe_mo', 'list_attributes', 'list_children'): return getattr(e, name)(**args)
        if name in ('plan_changes', 'apply_plan', 'restore_plan'): return getattr(self.config, name)(**args)
        return getattr(e, name)(**args)

    def handle(self, m):
        r = super().handle(m)
        if isinstance(r, dict) and 'result' in r and 'tools' in r['result']: r['result']['tools'] = r['result']['tools'] + NEW
        return r


if __name__ == '__main__':
    main(EngineServer())
