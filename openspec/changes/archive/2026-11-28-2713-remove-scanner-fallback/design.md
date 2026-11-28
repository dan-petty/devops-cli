# Design

## Decisions
- Delete `has_builtin_patterns`, `_has_builtin_patterns`, `fallback_scan`, and all fallback branches from `BaseSecurityScanner` (`src/devops_cli/security/base.py`) and the 11 adapters with no shim, matching `AGENTS.md` pre-1.0 rules and `docs/TESTING.md`.
- Keep `_failed_run(self, failed: str) -> ScanOutcome` in `src/devops_cli/security/base.py` without `target_path` or `fallen_back`, returning `ScanOutcome("failed", [], failed)` with its debug log line intact.
- Remove `ANALYZER_BUILTIN_PATTERNS`, `_ANALYZERS_WITH_BUILTIN_PATTERNS`, and all `"built-in patterns"` branches from `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/config/constants.py`, and `src/devops_cli/security/pipeline.py` so no dead state remains in `src/devops_cli/`.
- Update `tests/security/test_scanner_contract.py` to assert that no registered scanner class defines `has_builtin_patterns` or `fallback_scan`, alongside the existing check that missing binaries yield `unavailable` with no findings.

## Rejected alternatives
- **Keep a deprecated `fallback_scan` method or `ANALYZER_BUILTIN_PATTERNS` constant**: Rejected because `AGENTS.md` and `openspec/config.yaml` prohibit compatibility shims in pre-1.0 software, and keeping `"built-in patterns"` in `src/devops_cli/` fails the issue's acceptance criterion (`grep` finding nothing under `src/devops_cli`).
- **Inline `_failed_run` into `_run_scanner_command` and `_outcome_of`**: Rejected because keeping `_failed_run` preserves the shared `"Scanner '%s' failed: %s"` debug log in one place (`src/devops_cli/security/base.py:783-790`).
- **Delete the missing-binary contract test instead of adapting it**: Rejected because `tests/security/test_scanner_contract.py:86-103` protects against future adapters silently faking findings when binaries are absent.
