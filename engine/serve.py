"""MCP stdio launcher. S3: replay transport only (offline). Live transport arrives in S4.
Replay uses the DL15 capture (26.Q3) with an explicit release override; never valid for live use."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import Engine
from engine_mcp import EngineServer, main
from replay_transport import ReplayTransport
cap = os.environ.get('TELECOM_REPLAY_CAPTURE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'input', 'DL15.txt')
main(EngineServer(Engine(ReplayTransport(cap), replay_release_override=True)))
