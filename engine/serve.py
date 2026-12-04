"""MCP stdio launcher. TELECOM_MODE=live uses the live read-only Moshell transport (release gate enforced, no override);
default is offline replay (DL15 capture, explicit release override, never valid for live)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import Engine
from engine_mcp import EngineServer, main
here = os.path.dirname(os.path.abspath(__file__))
if os.environ.get('TELECOM_MODE') == 'live':
    from live_transport import LiveTransport
    eng = Engine(LiveTransport())
else:
    from replay_transport import ReplayTransport
    eng = Engine(ReplayTransport(os.environ.get('TELECOM_REPLAY_CAPTURE') or os.path.join(here, '..', 'input', 'DL15.txt')), replay_release_override=True)
main(EngineServer(eng))
