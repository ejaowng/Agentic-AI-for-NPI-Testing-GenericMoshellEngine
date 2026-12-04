"""MCP stdio launcher. TELECOM_MODE=live uses the live read-only Moshell transport (release gate enforced, no override);
default is offline replay (DL15 capture, explicit release override, never valid for live)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import Engine
from engine_mcp import EngineServer, main
here = os.path.dirname(os.path.abspath(__file__))
if os.environ.get('TELECOM_MODE') == 'live':
    from live_transport import LiveTransport
    from model_store import ModelStore
    eng = Engine(LiveTransport(), store=ModelStore(os.environ.get('TELECOM_MODEL_DIR') or os.path.join(here, '..', 'runtime', 'models')), log=lambda m: print(m, file=sys.stderr, flush=True))
else:
    from replay_transport import ReplayTransport
    eng = Engine(ReplayTransport(os.environ.get('TELECOM_REPLAY_CAPTURE') or os.path.join(here, '..', 'input', 'DL15.txt')), replay_release_override=True)
srv = EngineServer(eng)
if os.environ.get('TELECOM_MCP_LOG'):      # opt-in: raw MCP request/response evidence (JSONL)
    import json, time
    _h = srv.handle
    def handle(m, _h=_h, path=os.environ['TELECOM_MCP_LOG']):
        r = _h(m)
        with open(path, 'a') as f: f.write(json.dumps({'ts': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'request': m, 'response': r}) + '\n')
        return r
    srv.handle = handle
main(srv)
