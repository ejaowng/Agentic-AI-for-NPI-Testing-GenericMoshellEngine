# M8 — Synthetic verification and recovery

Run `python3 -m unittest -v test_recovery` or `python3 -m unittest -v`.
RecoveryEngine consumes M7 decisions and accepts only FixtureNode, an in-memory simulation. It does not execute Moshell or accept a live transport. The tests use an illustrative lock-required rule, not an approved equipment procedure. Numeric fixture states 0/1 represent LOCKED/UNLOCKED for the demonstrated NRCellDU case. This is not a generic live transaction executor.

Forward steps verify initial state, lock if required, verify before modification, modify, verify value, restore administrative state, and verify final state. Failure stops forward execution; reconciliation checks current value/state, restores the original value if necessary and restores the original state. FAILED_RECOVERED means the requested operation failed but original simulated state was verified. FAILED_UNRESOLVED means recovery could not be verified; no blind retries. No-change and blocked outcomes are separate.

Remaining: live transport, trusted runtime evidence, reviewed operational rules, concurrency control, live timeout/ambiguous outcomes, durable recovery journal, MCP integration of M6–M8. Recovery is demonstrated only for a single scalar attribute and simulated state; no real writes are authorized. Existing M1–M7 files unchanged.
