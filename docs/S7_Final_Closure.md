# Mini Telecom Execution Engine (PoC): Final Closure and Operation Procedure

Project root: `/mnt/c/Users/ejaowng/workspace/test-automation-team_2` (called `$P` below).
Status: PoC closed after S7. Live-validated on CRGNB PLGNR02, MOM release `MSRBS_NODE_MODEL_27.Q1_272602.689.16015057_5eab_LN`.

---

## 1. Architecture

```
User (natural language)
  -> Kiro dedicated agent "telecom-engine"   (.kiro/agents/telecom-engine.json; only tool: @telecom_engine MCP)
  -> MCP server, stdio JSON-RPC              (engine/serve.py -> engine_mcp.EngineServer -> mcp_server.Server [M5])
  -> Telecom Execution Engine
       engine.Engine           read facade: discovery, verified reads, per-release model selection
       config_engine.ConfigEngine   plan -> approve -> apply/verify -> restore (S6)
       M1 query_knowledge.Knowledge      class/attribute/enum/struct/derived-type lookup
       M2 reasoning.Reasoner             type, range, enum and permission validation
       M3 command_generator.Generator    the ONLY source of Moshell commands (lt/pr/lpr/lget/lst/lset)
       model_store.ModelStore            knowledge models keyed by exact MOM release; auto-build via M1 builder
       moshell_parser                    raw Moshell text -> structured results
  -> Transport
       live_transport.LiveTransport      SSH (paramiko) to the Moshell server, interactive `moshell <NODE_IP>`
       replay_transport.ReplayTransport  offline replay of a capture (tests and demos only)
  -> Ericsson CRGNB
```

How the M1–M8 components are used:

| M | Component | File | Role in the final engine |
|---|---|---|---|
| M1 | Knowledge model construction | `build_knowledge.py` (`build`, `build_files`), `query_knowledge.py` | Builds a model from `mom . .`, `momrf . .`, `momt` and `mom .`. Used automatically for new releases. |
| M2 | Formal reasoning | `reasoning.py` | Validates every read and write (writability, scalar type, range, enum). |
| M3 | Command generator | `command_generator.py` | Generates every read, write and restore command. |
| M4 | Execution adapter | `execution_adapter.py` | Original fixture-based adapter. Superseded by `engine.py` plus `live_transport.py`, but kept with its tests. |
| M5 | MCP server | `mcp_server.py` | JSON-RPC core, unchanged. `engine_mcp.py` adds 8 tools to its 5, for 13 in total. |
| M6 | Operational planner | `operational_planner.py` | Not wired in. Its plan shape (capture, modify, verify, restore) is implemented live in `config_engine.py`. |
| M7 | Runtime reasoner | `runtime_reasoner.py` | Not wired in (fixture-only). Its lifecycle-attribute policy is reused in `config_engine.py`. |
| M8 | Recovery | `recovery.py` | Not wired in (fixture-only). Its sequence (verify, reconcile, restore, verify) is implemented live in `config_engine.py`. |

Safety controls in the implementation:
- **Release gate.** The node's exact MOM release must have a valid model. If no valid model can be established, the request is blocked.
- **Read-only command allow-list.** The transport accepts only `lt`, `pr`, `lpr`, `lget`, `lst`, `mom`, `momrf` and `momt`, with a strict character allow-list.
- **Writes are off by default.** A write needs `TELECOM_WRITE_ENABLED=1` and the node root in `TELECOM_WRITE_NODES`. The only accepted write form is `lset ^<full LDN>$ <attr> <int|bool>`, inside the authorized node's own tree.
- **Confirmation handling.** The transport answers `y` only to the documented Moshell `Set … on following 1 MOs ? … Are you Sure [y/n] ?` dialogue, for the same attribute and the exact target LDN with no warning lines. A mismatch gets `n`. An unknown question is never answered: the transport times out and marks the session as tainted.
- **Plans.** A plan is hash-identified, single-use and expires after 30 minutes. Before writing, the engine re-checks drift and regenerates each command through M3, which must match the plan exactly.
- **Verification and recovery.** Every write is read back, followed by a final verification pass. On failure, recovery opens a fresh session, reads the current values, and restores only values that match the requested state. The result is reported as `FAILED_RECOVERED` or `FAILED_UNRESOLVED`.
- **Operational prerequisites.** An attribute is blocked when its MOM description contains operational notes (lock, restart, "must", dependency text) and there is no reviewed rule in `runtime/rules.json`. Lifecycle (`administrativeState`) changes are always blocked.
- **Approval gate in Kiro.** `apply_plan` and `restore_plan` are not in the agent's `allowedTools`, so Kiro asks you before each call.

---

## 2. Manual operation procedure

### 2.1 After a laptop reboot
```bash
# Windows: open the WSL terminal (Ubuntu). Kiro runs natively in WSL.
cd /mnt/c/Users/ejaowng/workspace/test-automation-team_2
git status                                  # expect: clean tree
python3 -c "import paramiko; print('paramiko', paramiko.__version__)"   # required by the live transport
(cd engine && python3 -B -m unittest 2>&1 | tail -2; rm -rf __pycache__)  # optional offline check: 127 tests, OK
```

### 2.2 Connect the VPN
Connect the Lab VPN with your usual Windows VPN client. Then check from WSL that the Moshell server is reachable. This check reads `mission.env` internally and prints no secrets:
```bash
python3 - <<'E'
import socket
d = dict(l.strip().split('=', 1) for l in open('input/mission.env') if '=' in l and not l.lstrip().startswith('#'))
socket.create_connection((d['MOSHELL_HOST'].strip('"\''), 22), 8).close(); print('Moshell server reachable')
E
```
A `TimeoutError` means the VPN is not connected yet, or is still coming up. Wait and retry.

### 2.3 Configure mission.env for the target CRGNB
The engine reads `input/mission.env` and uses four keys from it:
| Key | Meaning |
|---|---|
| `MOSHELL_HOST` | Moshell server, reached over SSH on port 22 |
| `MOSHELL_USER`, `MOSHELL_PASSWORD` | Moshell server login |
| `NODE_IP` | Target CRGNB. The transport runs `moshell <NODE_IP>` on the server. |

The other keys (RDT, iPerf and so on) are not used. Keep a backup before editing, because `input/` holds your originals:
```bash
cp input/mission.env runtime/mission.env.bak.$(date +%Y%m%d%H%M%S)
nano input/mission.env          # change NODE_IP (and the server keys if they differ)
```
Never commit or print this file. `input/` and `runtime/` are git-ignored.

### 2.4 Start the dedicated Kiro agent
```bash
cd /mnt/c/Users/ejaowng/workspace/test-automation-team_2   # the agent is workspace-local: start from here
kiro-cli chat --agent telecom-engine
```
Inside Kiro you can use these checks:
- `/mcp` should show `telecom_engine` as running.
- `/tools` should list 13 `@telecom_engine/*` tools, with `apply_plan` and `restore_plan` shown as requiring approval.

The agent always starts in LIVE mode with writes disabled. On the first contact with a release that has no stored model, the engine builds one automatically from the node's MOM, using read-only `mom`/`momrf`/`momt` commands. This takes about 10–60 s and stores about 10 MB in `runtime/models/<release>/`.

### 2.5 Read requests
Type the request in plain language. The agent resolves classes and attributes through `find_mo`, `describe_mo` and `list_attributes`, and reads through `discover_instances` and `read_attributes`. Every result reports `live`, `model` (`reused` or `built`), `node_release`/`model_release`, the exact commands and the values. See section 3 for examples.

### 2.6 Multi-MO configuration requests
Describe every change in one request, with the MO class, instance id, attribute and value. Only writable enum, integer and boolean attributes are supported. The agent calls `plan_changes` once, which is read-only. If any single change is uncertain or unsupported, the whole plan is BLOCKED and the reasons are listed.

### 2.7 Review and approve the plan
The agent presents the following for each change:
- Target LDN, attribute and type.
- Original live value and requested value.
- Prerequisite assessment and the target's `administrativeState`.
- The exact `write_command`, `readback_command` and `restore_command`.
- The plan id and its expiry (30 minutes).

Approve by naming the plan id explicitly, for example "I approve plan 1decd51a519e5fde". If the plan expired, ask for a new plan.

### 2.8 Enable authorized writes (temporary, one node)
Exit Kiro first (`/quit`), because the MCP environment is read only when Kiro starts. The `TELECOM_WRITE_NODES` value is the node's root as Moshell reports it (`ManagedElement=<id>`), and appears in every engine result as `node`.
```bash
cd /mnt/c/Users/ejaowng/workspace/test-automation-team_2
NODE_ROOT='ManagedElement=1687302_CGNB_PLGNR02'          # <- the plan's "node" field
python3 - "$NODE_ROOT" <<'E'
import json, sys
p = '.kiro/agents/telecom-engine.json'; a = json.load(open(p)); env = a['mcpServers']['telecom_engine']['env']
env['TELECOM_WRITE_ENABLED'] = '1'; env['TELECOM_WRITE_NODES'] = sys.argv[1]
env['TELECOM_MCP_LOG'] = '/mnt/c/Users/ejaowng/workspace/test-automation-team_2/runtime/evidence/mcp_session.jsonl'   # raw MCP evidence
json.dump(a, open(p, 'w'), indent=2); print('writes ENABLED for', sys.argv[1])
E
kiro-cli chat --agent telecom-engine
```

### 2.9 Apply and verify
In the new Kiro session, write something like "I approve plan <id>. Apply it." Kiro asks for permission to run `apply_plan`. Answer `y` only if the plan id is the one you approved.

The engine then:
1. Re-checks the release, root and write authorization.
2. Re-checks for drift and regenerates each command through M3.
3. For each change: sends the write, validates the confirmation dialogue, answers `y`, and reads the value back.
4. Runs a final verification pass.

Possible outcomes:
- `SUCCESS`: all changes are applied and verified, and they stay applied.
- `BLOCKED`: nothing was written (drift, expiry, plan already used, writes disabled, or a regenerated command differing from the plan).
- `FAILED_RECOVERED`: something failed, the originals were restored and verified, and execution stopped.
- `FAILED_UNRESOLVED`: the state could not be verified. Stop and reconcile manually (see 2.13).

### 2.10 Keep or restore
- **Keep:** do nothing. Changes remain on the node, and the plan state is `APPLIED`.
- **Restore:** write something like "Restore plan <id>", and Kiro asks for permission to run `restore_plan`. The engine reads the current values first, restores the originals in reverse order, and verifies each one. If a value is neither the original nor the requested one, the engine does not touch it and reports `FAILED_UNRESOLVED`. You can restore an `APPLIED` plan later, as long as writes are enabled in that session.

### 2.11 Disable writes (always do this afterwards)
```bash
/quit                                                          # in Kiro
cd /mnt/c/Users/ejaowng/workspace/test-automation-team_2
git checkout -- .kiro/agents/telecom-engine.json               # restores the committed config (no write vars)
grep -c TELECOM_WRITE .kiro/agents/telecom-engine.json         # expect 0
pgrep -af engine/serve.py                                      # expect none from this project's sessions
```

### 2.12 Switch to another CRGNB or software release
1. Edit `NODE_IP` in `input/mission.env` (see 2.3).
2. Start the agent (2.4) and ask any read question.
3. The engine detects the exact MOM release:
   - If `runtime/models/<release>/model.json` exists and is valid, it is reused (`model: reused`).
   - Otherwise it is built from the node and validated (`model: built`). If the build fails validation, every request is BLOCKED.
4. For writes, use the new node's root in `TELECOM_WRITE_NODES`. Plans are bound to one node and one release.
5. To force a rebuild, run `rm -r runtime/models/<release>`. Do not delete the seeded HPGNR09 model (`…268597.668…_0f1c_LN`).

Reviewed operational rules, which can unblock attributes that have operational notes, are optional and kept per release in `runtime/rules.json`:
```json
{ "<exact release>|<qualified class>|<attribute>": { "reviewed": true, "source": "who/what reviewed it" } }
```

### 2.13 Evidence and troubleshooting
| Location | Content |
|---|---|
| `runtime/plans/<plan_id>.json` | The plan as approved, plus its state: `PLANNED`, `APPLYING`, `APPLIED`, `RESTORED`, `FAILED_RECOVERED` or `FAILED_UNRESOLVED`, with recovery details |
| `runtime/evidence/<plan_id>/apply_*.jsonl`, `restore_*.jsonl` | Every read (command plus raw output). For each write: `write_intent` (logged before sending), `send`, `confirmation_prompt` (raw dialogue), `answer`, `output`, and `timeout_partial` if it timed out |
| `runtime/evidence/*.jsonl` set by `TELECOM_MCP_LOG` | Raw MCP requests and responses |
| `runtime/models/<release>/` | `model.json`, `validation_report.json`, and `raw/` (the collected MOM text) |
| `runtime/evidence/moshell_guide.txt` | Text extracted from the Moshell user guide |

To view an evidence file quickly:
```bash
python3 -c "import json,sys;[print(d['event'],'|',d['command'][-70:]) for d in map(json.loads,open(sys.argv[1]))]" runtime/evidence/<plan_id>/apply_<ts>.jsonl
```

| Symptom | Likely cause | Action |
|---|---|---|
| `SSH connect failed: TimeoutError` | VPN down, or still coming up | Reconnect the VPN and run the check in 2.2 |
| `No valid knowledge model for node release` | The model build failed validation, or the transport can't collect | Check `runtime/models/<release>/validation_report.json`. Do not bypass the gate. |
| `Moshell started but release/root not identified` | Unexpected Moshell banner, or the node is unreachable from the server | Run `moshell <NODE_IP>` manually on the Moshell server to check |
| `Target not uniquely verified` / `Unverified read result` | Instance missing, name mismatch, or an unexpected output format | Use `discover_instances` and pass the exact instance id |
| Plan `BLOCKED` (operational notes, lifecycle, type, range, enum, unknown attribute) | The engine safety rules | Intended behaviour. Change the request, or add a reviewed rule. |
| `Write not enabled/authorized for this node` | Write variables missing, or the wrong `TELECOM_WRITE_NODES` | Follow 2.8 and restart Kiro |
| `Unrecognized/mismatched confirmation; answered n` | The Moshell dialogue differed (warning line, other MO or count) | Read `confirmation_prompt` in the evidence. Nothing was set. |
| `No Moshell prompt within 60s` → `FAILED_*` | The node or Moshell hung, or an unknown question appeared | Check `timeout_partial` in the evidence |
| `FAILED_UNRESOLVED` | The final state could not be verified | Stop all changes. Read the current values (`read_attributes`). If needed, `restore_plan` once the session is healthy. Otherwise reconcile manually. |
| `/mcp` shows `telecom_engine` not running | The server failed to start | Run `cd engine && printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}' \| TELECOM_MODE=live python3 -B serve.py` |

---

## 3. Natural-language examples

**Read**
- "Which NRCellDU cells exist on the node? Give cellBarred, administrativeState and operationalState for each."
- "Read configuredMaxTxPower of all NRSectorCarrier instances."
- "Show administrativeState and operationalState of the FieldReplaceableUnit named RRU-110."
- "List the attributes of NRCellCU that contain 'Rrm' and give their types and flags."
- "Read gNBId and userLabel of the GNBDUFunction."

**Configuration (plan only)**
- "On NRCellDU 1687302_3001_0001_11 set limitUlQualMonSinrMaxFilterEnabled to false, and on NRCellCU 1687302_3001_0001_11 set relaxedRrmMeasEnabled to true. Build the plan and show it in full. Do not apply."
- "Prepare a plan: on GNBCUCPFunction 1 set caDepHEnabled to false; on GNBDUFunction <id> set dynTACConfigEnabled to true. Show original values and the restore commands."
- Enum values may be given by label or number, for example "set cellBarred to BARRED on NRCellDU <id>". The engine then applies its rules: an attribute with operational notes is blocked unless it has a reviewed rule.

**Apply, keep or restore**
- "I approve plan <plan_id> exactly as presented. Apply it and report the readback values."
- "Keep the changes." (No action is needed.)
- "Restore plan <plan_id> and verify the original values."
- "Read limitUlQualMonSinrMaxFilterEnabled on NRCellDU 1687302_3001_0001_11 to confirm the restoration."

---

## 4. Component inventory

| Path | Entry point or purpose |
|---|---|
| `engine/serve.py` | MCP stdio launcher. `TELECOM_MODE=live` selects live mode; the default is replay. Also reads `TELECOM_MODEL_DIR` and `TELECOM_MCP_LOG`. |
| `engine/engine_mcp.py` | `EngineServer`: the 13 MCP tools |
| `engine/engine.py` | `Engine`: discovery, verified reads, model selection |
| `engine/config_engine.py` | `ConfigEngine.plan_changes / apply_plan / restore_plan` |
| `engine/live_transport.py` | `LiveTransport`: SSH plus Moshell, read allow-list, guarded `write()`. Reads `TELECOM_WRITE_ENABLED` and `TELECOM_WRITE_NODES`. |
| `engine/replay_transport.py` | `ReplayTransport`: offline replay with simulated writes and faults |
| `engine/model_store.py` | `ModelStore.select / ensure` |
| `engine/moshell_parser.py` | `parse_get`, `parse_get_table`, `parse_pr`, `WRITE_RE` |
| `engine/build_knowledge.py`, `query_knowledge.py`, `reasoning.py`, `command_generator.py` | M1–M3 (CLI entry points kept) |
| `engine/execution_adapter.py`, `mcp_server.py`, `operational_planner.py`, `runtime_reasoner.py`, `recovery.py` | M4–M8 (M5 used; the others kept with their tests) |
| `engine/test_*.py` | 127 regression tests: `cd engine && python3 -B -m unittest` |
| `engine/demo_offline.py` | Offline replay demo |
| `engine/knowledge/` | Original M1 model (HPGNR09, 27.Q1 `…268597.668…`) and the M1–M8 example outputs |
| `.kiro/agents/telecom-engine.json` | Dedicated workspace-local Kiro agent (committed version: live, writes disabled) |
| `runtime/models/` | Knowledge models by exact release (git-ignored) |
| `runtime/plans/`, `runtime/evidence/` | Plans and execution evidence (git-ignored) |
| `input/`, `source/`, `tempSave/` | Original materials, unchanged (git-ignored) |
| `docs/` | S1 report and this document |

The MCP tools are:
- **Original five:** `search_mo`, `get_attribute`, `get_relations`, `propose_command`, `execute_read` (`execute_read` always returns BLOCKED).
- **Read tools:** `describe_mo`, `list_attributes`, `list_children`, `discover_instances`, `read_attributes`.
- **Configuration tools:** `plan_changes`, `apply_plan` (write), `restore_plan` (write).

---

## 5. Capabilities and limitations

**Live-validated on PLGNR02 (real CRGNB)**
- SSH and Moshell connectivity through the engine, and detection of the exact MOM release.
- Automatic model build for an unseen release (862 classes, 7,499 attributes, 0 issues), then reuse by exact release.
- Natural language through Kiro and MCP only, with generic discovery and reads across `NRCellDU`, `NRCellCU`, `NRSectorCarrier`, `FieldReplaceableUnit`, `GNBDUFunction` and `GNBCUCPFunction`.
- A multi-MO plan (2 classes), with the approval gate, apply, the real confirmation dialogue validated and answered, readback verification, restore, and a verified restoration. This covered **boolean** attributes only.
- Safe failure behaviour on a real hang: `FAILED_UNRESOLVED` was reported and the node was verified unchanged (plan `2d08d0f1d4ea0810`).

**Offline-only (replay or fixtures)**
- **Enum and integer writes:** M2/M3 validation and the write, verify and restore path are tested offline only, not live.
- **Recovery paths:** ignored, corrupted, failed and hung writes, mid-plan failure, unresolved recovery, drift, tampered plans, a mismatched confirmation answered `n`, an unknown question never answered, and a tainted-session guard.
- **Reviewed-rule unblocking.**
- **M4, M6, M7 and M8 original modules:** fixture tests only.

**Limitations**
- **Prerequisites are heuristic.** Operational notes are matched on keywords in the MOM description, and absent notes are not proof of safety. There is no dependency or feature model; M7's unlock policy covers only `NRCellDU` and is not wired in.
- **Unsupported writes:** string, sequence, struct, moRef and other complex types; lifecycle (`administrativeState`) changes; create, delete and actions.
- **Capacity limits:** at most 10 changes per plan, and at most 50 instances and 50 attributes per read. Instances must be named exactly; there is no fuzzy matching.
- **Model limits:** 38 short class names are ambiguous (use qualified names) and 13 classes have no LDN path and cannot be addressed. The root `ManagedElement` attributes cannot be read.
- **Release and parser scope:** exact-release only. The parser was validated on Moshell 26.0k output from this node type only.
- **Approval-gate bypass:** your approval is enforced by Kiro's per-tool prompt and the plan id. Non-interactive runs with `--trust-tools` bypass the prompt.
- **Credentials:** `input/mission.env` is read in plain text, and a password is required for the SSH login.
- **Moshell version:** Moshell 26.0k on the server is flagged by Moshell itself as more than 24 weeks old.

---

## 6. Preserved artefacts
- **Code, tests and agent:** git `main` holds every implementation and test file plus the agent config. Run `git log --oneline` for the S1–S6 history.
- **Knowledge models:**
  - `engine/knowledge/model.json` (original M1, HPGNR09) is tracked in git.
  - `runtime/models/` holds both releases and is not versioned.
- **Plans:** `1c45aff203eb1f67` (PLANNED, unused and expired), `2d08d0f1d4ea0810` (FAILED_UNRESOLVED, no node change) and `1decd51a519e5fde` (RESTORED).
- **Evidence:** `runtime/evidence/1decd51a519e5fde/`, `runtime/evidence/2d08d0f1d4ea0810/` and `runtime/evidence/s6_demo/`. The last holds the MCP logs for each stage plus the pre- and post-execution and post-failure read-only checks.
- **Back up `runtime/` manually if needed.** It is git-ignored because it contains node data, and may also hold your `mission.env` backups.

---

## 7. Known reporting issues (not fixed in S7)

1. **The restore response does not include readback values for restored items.** In `config_engine.ConfigEngine._recover`, an item that needed a restore write is reported only as `{'restored': True}`. Only "already original" items carry a `readback` field. The values were verified internally (`_set_and_verify` raises an error on a mismatch) and appear in the raw evidence `runtime/evidence/1decd51a519e5fde/restore_*.jsonl`, but the MCP response does not show them. In S6 the agent therefore could not quote them, and the independent post-check confirmed them instead. A fix would be to add the readback raw value to each recovery entry.

2. **The S6 closure report stated the pre-restore values incorrectly.** It said the restore "first read back the current values (`true` and `false`, as applied)". The raw restore evidence shows the actual pre-restore readback:
   - `NRCellCU … relaxedRrmMeasEnabled` = **`true`**
   - `NRCellDU … limitUlQualMonSinrMaxFilterEnabled` = **`false`**

   These are the applied (requested) values, as expected. The report listed them in the order of the original values, so they read as if swapped. The restoration itself was correct: `relaxedRrmMeasEnabled` went `true` → `false` and `limitUlQualMonSinrMaxFilterEnabled` went `false` → `true`, both confirmed by readback and the independent post-check.
