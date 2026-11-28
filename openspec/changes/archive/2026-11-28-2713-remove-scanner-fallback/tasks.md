# Tasks

## 1. Remove scanner fallback machinery (other)

- [x] 1.1 Remove `_has_builtin_patterns`, `has_builtin_patterns`, `fallback_scan`, and all `"built-in patterns"` statuses and branches from `src/devops_cli/security/base.py`, the eleven scanner adapters, `src/devops_cli/config/constants.py`, `src/devops_cli/security/pipeline.py`, `src/devops_cli/security/sarif.py`, `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/ai/review/runner.py`, and `src/devops_cli/ai/review/profile.py`.
  - Verification: `$ ! rg -n "fallback_scan|has_builtin_patterns|_has_builtin_patterns|built-in patterns|built-in fallback" src/devops_cli/`
- [x] 1.2 Adapt scanner contract, base, gating, SARIF, and review report tests to assert the absence of `has_builtin_patterns` and `fallback_scan` and verify `unavailable`/`failed` behavior.
  - Verification: `$ uv run devops ci test tests/security/test_scanner_contract.py tests/security/test_scanner_base_and_registry.py tests/commands/test_scan_outcomes_and_gating.py tests/security/test_scan_gate.py tests/security/test_sarif_emission.py tests/ai/review/test_review_path_routing.py tests/ai/review/test_review_report_summary.py tests/ai/review/test_review_report_integrity.py tests/commands/test_review_pr_post.py`

## 2. Documents (documents)

- [x] 2.1 Remove `"built-in patterns"` references from `docs/SDLC.md` and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md` and run `devops ci docs`.
  - Verification: `$ uv run devops ci docs`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
