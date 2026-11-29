# Design: #5239

## Architecture
- `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` is authored within MADR 4 bounds (<= 1,000 body words, <= 10 title words, <= 60 slug chars) and within the token budget freed by superseding ADR 0019 and ADR 0020.
- `docs/roadmap/decision-points.md` serves as the reviewed catalogue listing each point in `decision_registry.REGISTRY` (and planned future points) with resolver chain, evidence, bands, cuts path, and bar written before the data.
- `tests/roadmap/test_roadmap_decision_table.py` parses `src/devops_cli/roadmap/**/*.py` with Python `ast` to reject any module-level `Cut`/`Thresholds` or registered-point cut constant, and validates every `REGISTRY.names` entry appears with a non-empty bar in `docs/roadmap/decision-points.md`.
- Every live citation of ADR 0019 or ADR 0020 outside history (`docs/adr/`, `CHANGELOG.md`, archived changes, synthetic fixtures) is updated to `ADR 0044`.
