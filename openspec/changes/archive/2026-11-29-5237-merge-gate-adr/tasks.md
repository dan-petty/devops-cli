# Tasks

## 1. Decision Records and Policy

- [x] 1.1 Write ADR 0043, mark ADR 0004 and ADR 0014 superseded, and add rule 18 to `SECURITY.md`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py`

## 2. Citations and Index

- [x] 2.1 Move workflow and live-doc citations to ADR 0043 and regenerate `docs/adr/README.md`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/invariants/test_adr_superseded_citations.py tests/invariants/test_workflow_contracts.py`
