# M5 — minimal MCP stdio server

Run `python3 -m unittest -v` from this directory. Run `python3 mcp_server.py` to start the server; it waits for newline-delimited JSON-RPC on stdin and emits replies on stdout. No dependencies. This is a minimal hand-written MCP tools subset, not an official SDK implementation. Supports initialization, ping, tools/list and tools/call; tested with a local JSON-RPC subprocess client, not Kiro or an official MCP client. Protocol negotiation supports 2024-11-05 and 2025-03-26. No HTTP, resources, prompts, cancellation or concurrent execution.

## Kiro handoff
Use a dedicated experimental agent and its MCP configuration, not the existing project. Example configuration (verify the installed Kiro version and configuration location):

```json
{"mcpServers":{"mini-telecom":{"command":"/usr/bin/python3","args":["/absolute/path/telecom-knowledge-model/mcp_server.py"]}}}
```

Verify tool discovery and ask: “Using mini-telecom only, retrieve the MOM definition of NRCellRelation.sCellCandidate and propose a command to discover NRCellDU instances. Do not execute commands.” Disable competing Moshell tools and unrestricted shell for this dedicated agent where supported. Do not grant automatic write approval. No changes to existing agent configuration are required.

Tools: search_mo(term), get_attribute(mo,attribute), get_relations(mo), propose_command(operation,mo,ldn?,attribute?,value?), execute_read(node,operation,mo,ldn?,attribute?). Proposals never authorize execution. execute_read is blocked by default. After M4 local transport validation, trusted local launcher code can instantiate Server(adapter=Adapter(...)) and pass it to main(server). Do not expose transport configuration or raw commands as tools. Do not enable writes. The default entry point remains offline.

Acceptance: 12 new tests plus 52 prior tests. Live transport, Kiro interoperability and natural language interpretation remain pending. No live network calls made.
