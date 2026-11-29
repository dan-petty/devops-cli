# Proposal: #5285

## Why
Agents read `src/devops_cli/ai/knowledge_base/` to learn project libraries, yet no knowledge base page documents TypeSafe Jev and System One decision-model rules. The three `ask-jev` skill copies also used degree-only `--level` labels (`Trivial`, `Normal`, `Hard`) instead of situation descriptions and lacked a direct link to decision-model rules.

## What Changes
- Add `src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md` with six sourced rule sections (`Question Design`, `Thresholds`, `Window`, `Option Order`, `Score Levels`, and `Several Questions`) and links to ADR 0044 (`#5239`) and decision-point docs.
- Add `decision_models.md` to `src/devops_cli/ai/knowledge_base/README.md` and link it from `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pydantic_ai.md`.
- Update `.agents/skills/ask-jev/SKILL.md`, `.claude/skills/ask-jev/SKILL.md`, and `.kilocode/skills/ask-jev/SKILL.md` with situation-based `--level` descriptions and a relative link to `decision_models.md`.
- Regenerate `docs/KNOWLEDGE_BASE.md` with `uv run devops docs generate`.
- Add invariant and knowledge base tests in `tests/ai/test_kb.py` and `tests/invariants/test_skills.py`.

## Capabilities
- Agents reading the bundled knowledge base or `ask-jev` skills receive the sourced decision-model design rules and situation-based score examples.

## Impact
Documentation, bundled KB catalog (`docs/KNOWLEDGE_BASE.md`), agent skill copies (`ask-jev`), and test coverage under `tests/ai/` and `tests/invariants/`.

## Feasibility
Confirmed against `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` (`#5239` closed), `src/devops_cli/ai/knowledge_base/README.md`, `tests/ai/test_kb.py`, `tests/invariants/test_skills.py`, and `tests/invariants/test_adr_superseded_citations.py`.

## Existing Tool Considered
The project knowledge base (`src/devops_cli/ai/kb.py`) and `ask-jev` skill copies; writing and registering the markdown guide directly has zero new library dependency.
