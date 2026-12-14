## 1. Implementation
- [x] Extract shared `_evaluate_pr_readiness` helper in `src/devops_cli/commands/pr.py`
- [x] Implement read-only merge-check criteria in `src/devops_cli/github/merge_check.py`
- [x] Add `devops pr merge-check` command with `@dry_run_class("request-plan")` in `src/devops_cli/commands/pr.py`

## 2. Tests and Documentation
- [x] Add end-to-end CLI tests for all criteria, read-only guard, single `reviewThreads` query, fail-closed `ClusterJobError`, `draft_readiness` refusal, and 73-char title in `tests/commands/test_pr_merge_check.py`
- [x] Register `pr merge-check` in `tests/commands/test_pr_dry_run.py`
- [x] Regenerate CLI documentation with `uv run devops docs generate`
- [x] Validate OpenSpec and quality gates
