# Design

## Decisions
- Organize `src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md` into six top-level rule sections (`Question Design`, `Thresholds`, `Window`, `Option Order`, `Score Levels`, and `Several Questions`), each quoting and citing the upstream TypeSafe Jev, PydanticAI, or OpenRouter source URL.
- Link [ADR 0044](../../../../docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md) (`#5239`, the record in force that supersedes the older records) instead of citing superseded record numbers inside `src/`, satisfying `tests/invariants/test_adr_superseded_citations.py`.
- Replace only the `score` example levels and add the KB link line across all three `ask-jev/SKILL.md` copies so the copies remain byte-identical without touching unrelated skill lines.

## Rejected alternatives
- **Unstructured prose without section sources**: Rejected because readers and verification tests cannot trace individual rule constraints back to their primary URLs.
- **Citing superseded ADR numbers inside `src/`**: Rejected because `tests/invariants/test_adr_superseded_citations.py` forbids references to superseded ADRs in `src/`.
- **Keeping degree-only `--level` examples (`Trivial`, `Normal`, `Hard`)**: Rejected because decision models receive only the level description strings, not level identifiers.
