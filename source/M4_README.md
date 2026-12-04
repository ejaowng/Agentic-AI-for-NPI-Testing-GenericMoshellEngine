# M4 — offline execution coordinator

Run `python3 execution_adapter.py` for a synthetic read demonstration and `python3 -m unittest -v` for regression checks. No VPN or dependencies required. M1–M3 files are unchanged.

## Local integration contract (not implemented)
Trusted local Python code must inject a transport with `live`, `open(node, timeout) -> Session`, `run(session, command, timeout) -> dict`, and `close(session)`. The transport must independently observe node identity, exact MOM release, ManagedElement root and stable session ID. It must enforce deadlines, terminate failed sessions, detect command errors, parse actual output, and return `ok=True` only on confirmed success. No caller-supplied identity or guessed release. Each response must include `session_id`; discovery/target responses include `matches` (list of exact `ldn` and qualified `class` dictionaries); read responses include `ldn`, `class`, `attribute`, `value`; state responses include `ldn`, `class`, `state` dictionary. Class identity must be established from live model context, not assumed from requested class. The adapter trusts this transport; timeout enforcement and raw output parsing are not implemented here.

The coordinator regenerates commands internally, allows one configured node and only discover/read/state, checks release and session, verifies exact target uniqueness before reading, and closes the session on failure. It strips the ManagedElement prefix only when matching the independently observed root. This convention is motivated by the DL15 snapshot, not validated on HPGNR09. Root-only and other LDN conventions require local verification. No raw command API, credentials, live subprocess or write execution is supplied. Fixture responses are synthetic, not a real node replay.

## Kiro handoff
1. Investigate existing authorized Moshell interface and authentication without changing the existing project or configuration.
2. Implement the transport contract using the existing local execution mechanism; verify actual output parsing, timeouts and cleanup. Keep all secrets local. Do not use Kiro recursively as a transport.
3. On one authorized node with the matching MOM release, verify identity, LDN conventions, class discovery and one attribute read. Capture sanitized output and report any mismatch; stop rather than weakening checks.
4. Do not enable writes, lock/unlock, or automatic rollback in M4. Stop after read-only live validation.

Offline acceptance: 52 tests (38 previous + 14 new). Live acceptance pending. No claim of real network execution.
