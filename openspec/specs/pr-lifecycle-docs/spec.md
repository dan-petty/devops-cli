# pr-lifecycle-docs Specification

## Purpose

Define the single-source ownership, cross-links, and formatting invariants for the agent pull request life cycle documentation.

## Requirements

### Requirement: Single canonical pull request life cycle document
`CONTRIBUTING.md` SHALL own the full pull request life cycle section with explicit one-sentence Done and Final Report definitions, while `AGENTS.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, and all three synchronized copies of `devops-pr-ci/SKILL.md` SHALL link to `CONTRIBUTING.md#pull-request-life-cycle`, and `docs/SDLC.md` Phase 6 SHALL drop cancelled Copilot Gate text and keep list items concise.

#### Scenario: Invariants and docs checks pass after consolidation
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files && uv run pre-commit run openspec-validate --all-files` and `pytest tests/invariants` run against the consolidated documentation
- **THEN** docs validation, OpenSpec validation, skill-parity checks, and PR life cycle invariant assertions all pass.

### Requirement: The body guidance keeps a reference out of a Refs footer

`CONTRIBUTING.md` SHALL tell an author to name an issue that the pull request does not deliver in a sentence of the body, and never in a `Refs #` footer line of the final paragraph, and it SHALL say that `devops pr check-readiness` refuses such a line.

#### Scenario: The guide passes the documentation check

- **WHEN** a contributor runs `uv run devops docs check` on the tree that holds the change of the guide
- **THEN** the command exits 0 and reports no documentation error
