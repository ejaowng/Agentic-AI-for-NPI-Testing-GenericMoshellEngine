# M1 — Automatic Telecom Knowledge Model Construction

Offline learning PoC, Python 3.10+, standard library only. No network access, command execution, MCP or production integration. The generated model is scoped to the exact 27.Q1 MOM release in the four HPGNR09 inputs. Do not apply it to other releases without validation.

## Quick start

```bash
python3 query_knowledge.py search NRCell
python3 query_knowledge.py attribute NRCellRelation sCellCandidate
python3 query_knowledge.py describe NRSectorCarrier
python3 query_knowledge.py relations NRCellDU
python3 -m unittest -v
```

Rebuild: `python3 build_knowledge.py /path/to/original/input/files`. The builder expects the supplied filenames (mom.txt and logs containing 143619, 143646, 143712); adapt the filename mapping for future collections. Parsing logic is generic across MO classes, not across arbitrary Moshell output versions. The original files are not duplicated in this package. Source hashes and one-based line references are stored in model.json.

## Files
- build_knowledge.py: generic offline parser and builder
- query_knowledge.py: read-only Python API and CLI; ambiguous class names rejected
- knowledge/model.json: unified model, with classes, attributes, actions, structs, enums, derived types, containment, LDN paths, references, constraints and provenance
- knowledge/validation_report.json: counts and cross-source gaps
- knowledge/example_query.json: actual query output
- test_knowledge.py and test_results.txt: eight executed checks

## Design decisions and limitations
- Unified JSON instead of multiple redundant files. Raw range/default/length expressions are retained; they are NOT executable validation rules. Enum numeric-to-symbolic mappings are parsed. Descriptions retain operational restrictions as text; no automatic lock/restart inference.
- Full names preserve namespaces. Missing metadata is not inferred; absence of a flag does not authorize a write. Nine containment class names and nine reference target names are unresolved (overlap exists); preserved in report. Zero detected malformed/duplicate records does not establish exhaustive parser correctness.
- Four MOM files share the same release. DL15 snapshot is 26.Q3 and BS1216 is 26.Q1; intentionally excluded from authoritative model and runtime construction. Runtime discovery is a later milestone. User guide and architecture proposal inform later command grammar and engine work, not schema extraction.
- Source text decoded CP1252; no replacement characters detected. Original source hashes retained. Descriptions may contain internal engineering information; keep within authorized environment.
- Validation: summary member names covered, attribute constraint flags agree, enum references resolve for extracted attributes, representative queries work. No live node or Kiro testing. Further review of complex constraints, reference aliases, action parameters, struct and derived-type resolution is needed before use in a write-capable engine.
