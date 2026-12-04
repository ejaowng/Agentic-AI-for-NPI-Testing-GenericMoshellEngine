# S9.4 Final Capability Assessment: Mini Telecom Execution Engine

Date: 2026-12-04. Status: **project closed** (S8 development, S9 evaluation). Writes are disabled; no engine MCP server is running.

"Demonstrated" means it was observed on the real PLGNR02 node or in replay through Kiro and MCP. "Offline" means unit tests or fixtures only. "Theoretical" means model-wide coverage counted by script and not executed.

## 1. Milestones and acceptance

| Stage | Result | Accepted |
|---|---|---|
| M1–M8 (source/) | MOM knowledge, M2 reasoning, M3 commands, M4–M8 planner, runtime, recovery fixtures | baseline |
| S1–S7 | Engine facade, MCP, replay and live transport, model store, plan/apply/restore, live boolean write and restore, live hang recovery | yes (S7 closure) |
| S8.1–S8.3 | Investigation; generic planning refactor (lifecycle and keyword blocks removed, partial plans); correctness review (`Class::attr` fix) | yes, 135/135 |
| S8.4 | Categorized findings, predicate evaluation in both directions, finding-based authorization, live revalidation, conservative string serialization | yes, 149/149 |
| S9.1 | 16 natural-language requests through Kiro and MCP on replay | yes, 16/16 correct |
| S9.2 | Real Lab read-only: identity, release, discovery, planning, parsing | yes, 0 write commands sent |
| S9.3 | Real Lab write and restore: integer `dlDmrsMuxSinrThresh` 0→1→0 and enum `robustUeCapEnquiryMode` 0→1→0 | yes, both PASS; Test 3 skipped |

## 2. Architecture

```
User (natural language)
  └─ Kiro agent `telecom-engine`   (.kiro/agents/telecom-engine.json: engine tools only, no shell; apply/restore not auto-approved)
       └─ MCP stdio server          engine/serve.py → engine_mcp.EngineServer (13 tools)
            ├─ Engine facade        engine.py: discovery, reads, release gate, model selection
            ├─ ConfigEngine         config_engine.py: plan → (approval) → apply (revalidate, verify) → restore; recovery
            ├─ Knowledge (M1)       build_knowledge.py, model_store.py (exact-release build/reuse), query_knowledge.py
            ├─ Reasoning (M2)       reasoning.py (types, ranges, enums, flags) + findings.py + predicates.py
            ├─ Commands (M3)        command_generator.py (discover/read/update proposals; safe token strings)
            ├─ Parser               moshell_parser.py (lget table/blocks, pr listings, write pattern)
            └─ Transport            live_transport.py (SSH→Moshell; read allowlist; guarded lset + confirmation check)
                                    replay_transport.py (offline DL15 capture, simulated writes and faults)
```

There are 33 Python files, about 2,400 lines including tests. Nothing in the planning, reasoning or command-generation code names an MO class or an attribute, and a test enforces this. The original M6/M7 modules still contain their NRCellDU logic, but the live path does not use them.

## 3. Generic capabilities

- **Knowledge.** The MOM is built automatically per exact release from `mom`, `momrf` and `momt`, or an existing build is reused. It covers 855–862 classes, about 7,500 attributes, enums, structs, derived types, containment and references. Automatic build for an unseen release was demonstrated live (S7: 862 classes, 7,499 attributes, 0 issues).
- **Reasoning.**
  - **Validation:** flags, base and derived types, numeric ranges, string length ranges and enum label/value mapping.
  - **Findings:** MOM text is turned into findings (impact, prerequisite, applicability, usage), including references in unlabelled text.
  - **Predicates:** a small grammar handles conditions on attributes of the same class ("can only be changed if X is V", "A must be set for B to change to X", "must be X if …", "less than Y"). These are evaluated on live values for both change and restore, including constraints that other attributes place on the target.
- **Commands.**
  - Discovery: `lt`, `pr`.
  - Exact-target reads: `lpr`, `lget`.
  - Writes: `lset ^<full LDN>$ <attr> <int|bool|enum value|safe string token>`. Every write gets a generated restore command.
  - Nothing outside these templates is ever produced.
- **Plans.**
  - Plans are bound to node and release, and protected by a content hash and a 30-minute expiry.
  - Each item records validity, current value, commands, findings, evaluations, capability gaps and a disposition: EXECUTABLE, NO_CHANGE, PLAN_ONLY or INVALID.
  - A PARTIAL plan is kept for review but is never executed.
- **Safety around execution.**
  - Writes are off by default and need an explicit allowlist of nodes.
  - Before writing: drift check, live recheck of prerequisites, and regeneration of each command, which must match the plan exactly.
  - Evidence is recorded before each command is sent.
  - The confirmation dialogue must name exactly 1 MO, the exact LDN and the same attribute, with no warnings; otherwise the engine answers `n`.
  - Every write is verified by readback.
  - Recovery runs in a fresh session and reads each value before deciding whether to restore it.

## 4. Validation results

| Level | Demonstrated |
|---|---|
| Offline | 149/149 unit tests: parser, reasoning, generator, findings, predicates, config, recovery (ignored, corrupt, error and hang writes, mid-plan failure, unresolved), drift, tampering, authorization, strings |
| Replay through Kiro and MCP (S9.1) | 16/16 correct: boolean, integer, enum and string requests, multi-MO plans, nested LDNs, invalid values and ranges, unsupported types, delete refused, NO_CHANGE, approval gate held |
| Real Lab read-only (S9.2) | Identity `ManagedElement=1687302_CGNB_PLGNR02`, release matches (`27.Q1_272602…5eab_LN`), 12 cells discovered, 7 plans with correct live values, parsing of moRef sequences, integer sequences, structs and empty values |
| Real Lab writes | Boolean (S6/S7): 2 attributes applied and restored, plus a real hang reported FAILED_UNRESOLVED with the node unchanged. Integer and enum (S9.3): applied and restored, confirmation dialogue checked, two independent reads each. |

**Theoretical coverage (HPGNR09 model, scripted, not executed).** Model-wide (5,200 writable, addressable attributes):

| Level | Attributes |
|---|---|
| Offline command generation | 3,983 of 5,200 |
| Executable as complete plans against the DL15 replay | 861 |
| Authorized at once with no decision | 610 of those 861 |

Of the 861, 97 are waiting only on an impact decision, and 154 are blocked by a prerequisite.

Live-validated attribute types: boolean, integer and enum, 4 attributes in total. String writes have never been executed live.

## 5. Supported and unsupported operations

| Supported | Unsupported |
|---|---|
| MO search, describe, attributes, containment, relations (offline) | Create and delete MOs, actions |
| Live discovery and reads of any attribute (raw value for complex types) | Writes to sequences, structs and moRefs (plan-only with an explicit gap) |
| Single-attribute writes of boolean, integer and enum values, and strings that are one safe token, on up to 10 items per plan | Strings with spaces, `;`, `,`, `=` or quotes, or with an empty or unsafe original value (no safe restore) |
| Lifecycle attributes such as `administrativeState` as ordinary writes, gated on their findings | Ordered multi-step plans (lock, change, unlock); `lbl`/`ldeb` |
| Restoring applied plans; automatic recovery | Partial or subset execution; bulk or pattern targets |

## 6. Limitations and safety risks

- **Prerequisites are not fully understood.** Only about 8% of prerequisite sentences can be machine-checked. Unresolved ones block execution, which is safe but narrows what can run. Findings come from MOM text only, so there is no knowledge of features, licences, other classes or the network.
- **Impact decisions are policy.** An `accept_impact` entry in `runtime/rules.json` is an operator decision and should be reviewed and controlled like a change ticket.
- **Approval gate in non-interactive runs.** The gate is Kiro's per-tool prompt plus the plan id. Running with `--trust-tools` for `apply_plan` or `restore_plan` removes the prompt; I did that in S9.3 only after your explicit approval in chat.
- **Shared Lab.** The engine cannot see other users or ongoing tests, so the operator must confirm the node is free.
- **Recovery edges.**
  - A timeout during the restore write leaves FAILED_UNRESOLVED, which needs manual reconciliation (S7 §2.13).
  - The restore response omits readback values; they are in the evidence files.
  - Recovery is not gated on prerequisites, by design, because restoring the original is the safety action.
- **Environment.**
  - The VPN is required; without it the engine reports `SSH connect failed: TimeoutError`.
  - `input/mission.env` holds the password in plain text.
  - The parser is validated on Moshell 26.0k against this node type only.
- **Release mismatch.** Replay is accepted only with a warning when the capture release differs from the model. Apply is always refused on mismatch.

## 7. Value compared with Kiro interpreting Moshell directly

Kiro on its own can write a plausible Moshell command, but nothing checks it against the node's actual MOM release. This engine adds:

| Concern | Kiro interpreting Moshell directly | Engine |
|---|---|---|
| Names, types, ranges, enum values | Guessed or remembered | Checked against the exact-release MOM |
| Target | Pattern-based, possibly several MOs | Exact LDN, verified unique on the node |
| Current value and restore command | Not captured | Captured, with the restore command generated before any write |
| MOM prerequisites and impacts | Not systematically considered | Extracted, evaluated on live values, gating execution |
| Confirmation prompts | Answered blindly | Strictly checked against the target before answering |
| Verification | Optional | Mandatory readback, final verification, recovery |
| Evidence | Chat transcript | JSONL per command, written before each command is sent |
| Raw shell freedom | Yes | None: only templates, and the transport enforces the allowlist |

In S9.1 and S9.2, the agent's natural-language mapping was correct in every case, and the engine produced every command. The value lies in the correctness and safety around execution, not in better language understanding.

## 8. Recommended integration with your original AI testing system

1. Use the engine as a separate MCP service. Don't merge its code: the test agents (planner, coder, executor) call `plan_changes`, `read_attributes` and `discover_instances` as tools.
2. Keep execution in the hands of a human or a ticket. Only a dedicated executor step may call `apply_plan` or `restore_plan`, and only with an approved plan id. Store the plan id in the test case and the test report.
3. Wire test steps into the engine:
   - Pre-conditions are reads.
   - A configuration step is a plan plus approval plus apply.
   - Teardown is `restore_plan`.
   - The evidence JSONL is attached to the test report.
4. Keep policy as data. Version-control `accept_impact` and `predicate` decisions per release, with an owner. Don't add code rules for individual MOs or attributes.
5. Further engine work, each step separate and live-validated before the next:
   - Ordered multi-step plans (lock, change, unlock) with a recheck after each step.
   - Readback values included in the restore response.
   - Moshell quoting for strings, confirmed on the Lab first.
   - Complex type writes.

## 9. Manual use through Kiro

Detailed steps are in `docs/S7_Final_Closure.md` §2; S8/S9 changes are noted here.

1. **Connect** the Lab VPN. From WSL, run the reachability check in S7 §2.2.
2. **Start** from the project directory: `kiro-cli chat --agent telecom-engine`. It runs live and read-only.
3. **Read and plan:** ask in plain language, for example "Set robustUeCapEnquiryMode to SPLIT_ONLY on NRCellCU 1687302_3001_0001_10". Review:
   - status, `plan_id` and expiry;
   - per item: disposition, current and requested values, write, readback and restore commands;
   - findings by category, prerequisite evaluations (change and restore), `authorization_blockers` and capability gaps.

   A PARTIAL plan cannot run.
4. **Resolve blockers**, if any:
   - **Impact:** the operator adds `{"<release>|<finding_id>": {"decision": "accept_impact", "source": "<ticket/owner>"}}` to `runtime/rules.json`.
   - **Prerequisite:** it must evaluate SATISFIED or NOT_APPLICABLE on the node. A `predicate` decision may formalize the sentence, but it is still evaluated live.
   - Acknowledging in chat never unblocks anything.
5. **Enable writes** for one node: `/quit` Kiro, then run the S7 §2.8 snippet with the plan's `node` value, then restart Kiro.
6. **Apply:** say "I approve plan `<id>`. Apply it." and answer `y` to Kiro's `apply_plan` prompt only for that id. Expect SUCCESS, BLOCKED (nothing written), FAILED_RECOVERED or FAILED_UNRESOLVED. For FAILED_UNRESOLVED, stop and reconcile manually (S7 §2.13, evidence and troubleshooting).
7. **Restore:** say "Restore plan `<id>`" and answer `y` to `restore_plan`. Check independently with "Read `<attr>` of `<MO>`".
8. **Disable writes** (always): `/quit`, then copy back `runtime/evidence/s9_3_live_write/telecom-engine.pre_write.json` to `.kiro/agents/telecom-engine.json` (the S7 `git checkout` step would revert the S8 prompt, because S8 is not committed). Then confirm `grep -c TELECOM_WRITE .kiro/agents/telecom-engine.json` returns 0.

## 10. Locations

| Item | Location |
|---|---|
| Engine source and tests | `engine/` (S8–S9 changes in the local working tree, not committed; last commit `ca1c60d` is S7) |
| Agent config | `.kiro/agents/telecom-engine.json` (S8 prompt; no write variables) |
| Knowledge models | `engine/knowledge/model.json` (HPGNR09); `runtime/models/<release>/` (PLGNR02 and others) |
| Plans | `runtime/plans/` (S6/S7: 3; S9.3: `1560d156b582d9c1` RESTORED, `f2ca4efef1399c6d` RESTORED) |
| Decisions | `runtime/rules.json` (not present; no decisions recorded) |
| Evidence | `runtime/evidence/`: `s6_demo/`, S7 plan folders, `s9_1_replay_eval/`, `s9_2_live_readonly/`, `s9_3_live_write/`, per-plan `1560d156b582d9c1/` and `f2ca4efef1399c6d/` |
| Documentation | `docs/S1_report.md`, `docs/S7_Final_Closure.md` (operation procedure), `docs/CHECKPOINT_S8.md`, this file |
| Original material (untouched) | `input/`, `source/` |

## 11. Remaining limitations (consolidated at closure)

**Capability**
1. No create, delete or action operations. No ordered multi-step plans, so a plan cannot lock, change and unlock; `lbl`/`ldeb` are not used.
2. No writes for sequences, structs or moRefs: 1,004 attributes are plan-only. 145 preliminary attributes and 68 attributes with text-pattern constraints are also plan-only.
3. Strings are written only as one safe token `[A-Za-z0-9_.:/@+-]{1,128}`. An empty or unsafe original value means no restore, so the item is plan-only. String writes have never been executed live, and no suitable live candidate exists on PLGNR02.
4. Capacity limits: at most 10 changes per plan, a 30-minute plan expiry, and at most 50 instances and 50 attributes per read. Instances must be named exactly.
5. 38 short class names are ambiguous (use the qualified name). 6 classes have no LDN path, and the root `ManagedElement` attributes cannot be read.

**Reasoning and knowledge**
6. Only about 8% of prerequisite sentences can be machine-checked, and only for attributes of the same class. Feature, licence, band, cross-class and uniqueness conditions stay UNRESOLVED, which blocks execution but never planning.
7. Findings come from MOM text only. There is no feature, licence or band model; for example, "Mid-Band" was an operator judgement in S9.3. Extraction is automatic and not proof of completeness.
8. Prerequisites are checked on the node's current state. A step within the same plan cannot satisfy another step's prerequisite.
9. The original M6/M7 modules (`operational_planner.py`, `runtime_reasoner.py`) still contain their NRCellDU-specific logic. They are fixture-only and not wired into the live path.

**Validation coverage**
10. Live-validated writes cover 4 attributes on 1 node type and release: 2 boolean (S6/S7), 1 integer and 1 enum (S9.3). Model-wide figures are theoretical script counts.
11. The parser has been validated only on Moshell 26.0k output from this CRGNB type.
12. Live recovery was demonstrated for a hang only (FAILED_UNRESOLVED, node unchanged). The other failure modes were tested offline only.

**Safety and operation**
13. The approval gate is Kiro's per-tool prompt plus the plan id. Running with `--trust-tools` for `apply_plan` or `restore_plan` bypasses the prompt; in S9.3 this was done only after explicit approval in chat.
14. `accept_impact` decisions are operator policy and have no workflow or audit beyond the `source` field.
15. The engine cannot see other Lab users or running tests. The operator must confirm the node is free.
16. A timeout during a restore write leaves FAILED_UNRESOLVED, which needs manual reconciliation. Restore responses omit readback values; they are in the evidence files (S7 known issue 1).
17. Writes are enabled by editing the agent config and restarting Kiro. Forgetting to revert it leaves writes enabled for that node.
18. The VPN is required. `input/mission.env` holds credentials in plain text and must stay out of version control (it is git-ignored).
19. When a replay capture's release differs from the model, it can be planned only with a warning; apply is always refused.

**Repository**
20. The S8–S9 implementation and documentation are preserved in the local working tree only and are **not committed** (last commit `ca1c60d` = S7; the user chose no Git operations at closure). Runtime data (`runtime/`: models, plans, evidence, node data) is git-ignored and must be backed up manually. `1_cli_BuildUpMCPMoshellServer.txt` (pre-S8 CLI transcript) is left as is and has not been reviewed.
