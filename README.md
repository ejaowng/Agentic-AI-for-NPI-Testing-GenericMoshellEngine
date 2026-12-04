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

Status: S1 complete (offline). Live transport, Kiro agent integration and writes are NOT implemented/enabled.
Model scope: MSRBS_NODE_MODEL_27.Q1_268597.668.16015064_0f1c_LN only.
