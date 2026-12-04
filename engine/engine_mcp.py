"""MCP server = existing M5 Server + generic engine tools. mcp_server.py is unchanged (its 5-tool tests still pass).
Default: no transport -> execution tools return BLOCKED. Replay/live transports are injected by trusted local code only.
"""
import sys
from mcp_server import Server, S, MO, ATTR, LDN, tool, valid, main
from engine import Engine

NAMES = {'type': 'array', 'items': {'type': 'string', 'minLength': 1, 'maxLength': 128}, 'minItems': 1, 'maxItems': 50}
NEW = [tool('describe_mo', 'Describe an MO class from the knowledge model; offline.', {'mo': MO}, ['mo']),
       tool('list_attributes', 'List all attributes (type, flags) of an MO class; offline.', {'mo': MO}, ['mo']),
       tool('list_children', 'List child and parent MO classes by containment; offline.', {'mo': MO}, ['mo']),
       tool('discover_instances', 'Discover MO instance LDNs of a class on the node (read-only).', {'mo': MO, 'name_filter': S('Optional substring of the LDN')}, ['mo']),
       tool('read_attributes', 'Read one or more attributes. Without ldn, discovers instances first (read-only).', {'mo': MO, 'attributes': NAMES, 'ldn': LDN, 'name_filter': S('Optional substring of the LDN')}, ['mo', 'attributes'])]


def _valid(v, s):
    if s.get('type') == 'array':
        return isinstance(v, list) and s['minItems'] <= len(v) <= s['maxItems'] and all(valid(x, s['items']) for x in v)
    return valid(v, s)


class EngineServer(Server):
    def __init__(self, engine=None):
        super().__init__(); self.engine = engine or Engine()

    def call(self, name, args):
        self.engine._prep(); self.g = self.engine.g; self.k = self.engine.k    # original tools use the node-matched model
        spec = next((t['inputSchema'] for t in NEW if t['name'] == name), None)
        if spec is None: return super().call(name, args)
        if not isinstance(args, dict) or not set(spec['required']) <= args.keys() or not args.keys() <= spec['properties'].keys() or any(not _valid(v, spec['properties'][k]) for k, v in args.items()): raise ValueError('Invalid tool arguments')
        e = self.engine
        if name in ('describe_mo', 'list_attributes', 'list_children'): return getattr(e, name)(**args)
        return getattr(e, name)(**args)

    def handle(self, m):
        r = super().handle(m)
        if isinstance(r, dict) and 'result' in r and 'tools' in r['result']: r['result']['tools'] = r['result']['tools'] + NEW
        return r


if __name__ == '__main__':
    main(EngineServer())
