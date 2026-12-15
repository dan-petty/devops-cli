# Proposal: #10067

## Why
Live plan runs of `roadmap-docs-audit` (#5161) fell below the 90% precision gate on `claims` (52.6%), `links` (0%), and `markdown-lint` (0%) because path claims flagged negative/absence requirements, OpenSpec scenario fixtures, glob patterns, cross-repo paths, and frozen accepted ADRs, while `rumdl` audited frozen ADRs and archived agent docs excluded by `.pre-commit-config.yaml`.

## What Changes
- Skip `missing-path-claim` in `src/devops_cli/roadmap/steps/docs_audit_claims.py` for frozen accepted ADRs (`docs/adr/NNNN-*.md`), glob patterns (`*`/`?`), OpenSpec `#### Scenario:` lines, negative/absence/deletion clauses, and cross-repo/caller-repo/upstream paths.
- Mirror `.pre-commit-config.yaml` `rumdl-check` exclusions into `.rumdl.toml` and filter frozen ADRs, `docs/agent/archive/`, `openspec/changes/`, `tests/fixtures/`, `node_modules/`, `.rumdl.toml` `exclude` globs, and `.pre-commit-config.yaml` `rumdl-check` `exclude` regexes in `src/devops_cli/roadmap/steps/docs_audit.py`.

## Capabilities
- `docs-audit-claims`: skip non-actionable path claims (frozen ADRs, globs, OpenSpec scenarios, negative clauses, cross-repo paths).
- `roadmap-docs-audit`: honor frozen-ADR, archive, and repository `rumdl` exclusions during `docs-audit`.

## Impact
- `.rumdl.toml`, `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`.
- Closes #10067 and #10068, unblocking #5161.

## Feasibility
Confirmed against live `collect_claim_groups` and `rumdl check` on `dan-petty/devops-cli`: `rumdl` groups dropped from 4 false positives to 0, and `claims` dropped from 79 groups (227 findings) to 6 groups (8 findings).

## Existing Tool Considered
`rumdl` is already used for Markdown link/lint checks and now carries the shared `exclude` list in `.rumdl.toml`; filtering explicit file lists passed to `rumdl` and skipping false-positive path-claim classes in `docs_audit_claims.py` takes about 10k tokens and 1 hour.
