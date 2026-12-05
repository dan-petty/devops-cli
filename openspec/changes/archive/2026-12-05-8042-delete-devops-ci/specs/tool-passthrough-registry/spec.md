## MODIFIED Requirements

### Requirement: ADR records the pass-through rule in MADR 4 form
The project SHALL add the next free ADR (`0037`) in MADR 4 form under `docs/adr/`, recording the 2026-11-12 owner rule on #5223 that tool commands take the command names and options of the tool and pass arguments through, while API-based tool commands take API route names.

#### Scenario: ADR record and README index validate
- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both exit 0 and `docs/adr/README.md` indexes ADR `0037`
