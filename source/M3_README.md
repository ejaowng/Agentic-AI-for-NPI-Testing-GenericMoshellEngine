# M3 — Offline Moshell command proposals

Run `python3 -m unittest -v` from this directory. No third-party packages needed.

Examples (illustrative LDNs, not confirmed live instances):

```
python3 command_generator.py discover NRCellDU
python3 command_generator.py read NRCellDU --ldn ManagedElement=1,GNBDUFunction=1,NRCellDU=1 --attribute administrativeState
python3 command_generator.py update NRCellRelation --ldn ManagedElement=1,GNBCUCPFunction=1,NRCellCU=1,NRCellRelation=2 --attribute sCellCandidate --value ALLOWED
python3 command_generator.py state NRCellDU --ldn ManagedElement=1,GNBDUFunction=1,NRCellDU=1
```

Python API: `Generator().generate(operation, mo, ldn=None, attribute=None, value=None, release=None)`.

`PROPOSED` is an offline preview, not authorization. `REJECT` and `UNKNOWN` return no commands. Never batch-execute the commands array. A future adapter must enforce the runtime requirements, including same-session target identity and uniqueness, release match, authorization, operational prerequisites and recovery. All mutation proposals are blocked from execution by contract; no execution capability exists here. The release argument is optional for offline previews only.

Grammar basis: supplied Moshell User Guide sections 3.2–3.3, 4.1.2, 4.1.9, 4.1.13, 4.1.19, 4.1.23, 4.1.26–27. `l` variants use LDN filters. Case-insensitive matching makes live uniqueness checks essential. Full LDN path is checked against extracted MOM paths, not live instances. Only simple ASCII identifiers and scalar integer/enum/boolean writes are supported. String serialization, complex values, multi-MO transactions, operational planning and recovery are deferred. Lock/unlock proposals require an administrativeState definition but this does not prove the operation is supported on a particular instance. No live syntax or execution verification performed.

M1/M2 source and model preserved. 15 new unit tests plus 23 existing tests. See m3_test_results.txt.
