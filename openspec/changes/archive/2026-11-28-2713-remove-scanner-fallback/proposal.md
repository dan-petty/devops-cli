# Proposal: #2713

## Why
Issue #2713 notes that after #2427, every scanner in the registry runs its pinned binary and no scanner overrides `fallback_scan` or sets `has_builtin_patterns = True`. However, `BaseSecurityScanner` in `src/devops_cli/security/base.py`, eleven scanner adapters, `CONST_SCAN_STATUS_PRECEDENCE`, `security/pipeline.py`, `ai/review/pipeline.py`, `ai/review/runner.py`, `ai/review/profile.py`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md`, and tests still carry the dead fallback machinery and the unreachable `"built-in patterns"` status.

## What Changes
- Remove `_has_builtin_patterns`, `BaseSecurityScanner.has_builtin_patterns`, `BaseSecurityScanner.fallback_scan`, and all fallback branches and reason suffixes from `src/devops_cli/security/base.py` (dropping the `fallen_back` parameter of `_failed_run`).
- Remove `has_builtin_patterns: ClassVar[bool] = False` from all eleven adapters (`bandit`, `gitleaks`, `golangci_lint`, `kubelinter`, `mypy`, `osv_scanner`, `pluto`, `popeye`, `ruff`, `semgrep`, `trivy`).
- Remove `"built-in patterns"` from `CONST_SCAN_STATUS_PRECEDENCE` in `src/devops_cli/config/constants.py`, `_RAN_STATUSES` in `src/devops_cli/security/pipeline.py`, and the `"built-in patterns"` state and handling (`ANALYZER_BUILTIN_PATTERNS`, `_ANALYZERS_WITH_BUILTIN_PATTERNS`) in `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/profile.py`, and `src/devops_cli/security/sarif.py` comments.
- Update `docs/SDLC.md` and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md` to remove mentions of `"built-in patterns"`.
- Update `tests/security/test_scanner_contract.py`, `tests/security/test_scanner_base_and_registry.py`, `tests/commands/test_scan_outcomes_and_gating.py`, `tests/security/test_scan_gate.py`, `tests/security/test_sarif_emission.py`, `tests/ai/review/test_review_path_routing.py`, `tests/ai/review/test_review_report_summary.py`, `tests/ai/review/test_review_report_integrity.py`, `tests/ai/review/test_review_static_analyzers.py`, and `tests/commands/test_review_pr_post.py`.

## Capabilities
- `scanner-adapters`: enforce that `BaseSecurityScanner` and all registered adapters expose neither `has_builtin_patterns` nor `fallback_scan`, and that missing binaries, non-zero exits, timeouts, and execution errors return `unavailable` or `failed`.

## Impact
- Fits in one pull request.
- Pure dead-code removal with no shims; simplifies scanner outcomes and removes an unreachable report state.

## Feasibility
Confirmed against the codebase on `origin/main`:
- `rg -n "has_builtin_patterns|fallback_scan" src/devops_cli/` finds only `BaseSecurityScanner` (`src/devops_cli/security/base.py:43,532,640`) and `has_builtin_patterns: ClassVar[bool] = False` across 11 adapters (`bandit.py:95`, `gitleaks.py:132`, `golangci_lint.py:121`, `kubelinter.py:114`, `mypy.py:101`, `osv_scanner.py:296`, `pluto.py:69`, `popeye.py:69`, `ruff.py:233`, `semgrep.py:251`, `trivy.py:147`), with zero `True` values or `fallback_scan` overrides.
- `"built-in patterns"` appears in `src/devops_cli/config/constants.py:716`, `src/devops_cli/security/pipeline.py:203`, `src/devops_cli/ai/review/pipeline.py:926`, `src/devops_cli/ai/review/runner.py:218`, `src/devops_cli/ai/review/profile.py:150`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md:60`, and `docs/SDLC.md:296`.

## Existing Tool Considered
None adopted. The open dead-code tool `vulture` was previously evaluated and rejected (`CHANGELOG.md:2374`, leaving 720 findings on `src`), and cannot see base-class calls to `fallback_scan`, `getattr` reads of `has_builtin_patterns`, or unreachable status strings in constants and docs. Deleting by hand removes roughly 150 lines across `src/devops_cli/` and tests.
