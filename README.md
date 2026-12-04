# Mini Telecom Execution Engine (PoC)

Metadata-driven engine: Kiro agent -> MCP server -> Execution Engine -> Moshell transport -> Lab node.

## Layout
- `input/`   original reference material (read-only, not versioned; contains mission.env credentials)
- `source/`  original M1-M8 delivery (read-only, not versioned)
- `tempSave/` earlier chat notes and M8 zip (not versioned)
- `engine/`  ACTIVE implementation, baseline = source/ (M8 cumulative, byte-identical copy). Edit only here.
- `runtime/` local runtime evidence (not versioned)
- `docs/`    project documentation (S1 report)

## Offline check
    cd engine && python3 -B -m unittest

Status: PoC closed after S7. Live read and controlled write/verify/restore validated on a real CRGNB.
Operation procedure, architecture and limitations: docs/S7_Final_Closure.md
Start: kiro-cli chat --agent telecom-engine  (from this directory; writes disabled by default)
