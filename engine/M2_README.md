# M2 — Offline formal reasoning PoC
Python 3.10+, standard library. M1 model and builder retained unchanged. No network, command generation, or execution.

```
python3 reasoning.py update NRCellRelation sCellCandidate ALLOWED
python3 reasoning.py update NRCellRelation sCellCandidate 500
python3 reasoning.py read NRCellDU operationalState
python3 -m unittest -v
```
Python API: `Reasoner().evaluate('update', 'NRCellDU', 'cellBarred', 'BARRED', release=None)`. Supply the exact model release when known; omitted release means no live release check. `VALID` means supported static checks passed only; `REJECT` means a known violation or unresolved name; `UNKNOWN` means unsupported or insufficient metadata. Every result has write_authorized=false and operational_preconditions_verified=false. No output is an execution authorization.

Rules: unique MO resolution, exact attribute names, reject readOnly/restricted/key updates, defer preliminary attributes, normalize enum labels and numbers, check integer base bounds, booleans and strings, resolve scalar derived types, evaluate inclusive ranges and disjoint sets including open endpoints, check string lengths represented as ranges. Preserve source provenance and operational notes. Complex types, explicit length fields, text patterns, nulls, actions, cross-attribute dependencies and runtime conditions are deferred. Operational notes are heuristic excerpts, not exhaustive executable rules. No automatic default substitution. Range coverage counts syntax parsing only, not semantic correctness or full attribute coverage. Unicode string length uses Python character count, not verified node encoding semantics. No formal proof of correctness. M3 must not treat static VALID as authorization; live release, exact instance, operational constraints and explicit approval remain required.

`knowledge/m2_report.json` contains measured range syntax coverage and example results. `m2_test_results.txt` records executed M1 and M2 tests. Original M1 README remains applicable.
