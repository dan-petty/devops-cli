# Design

## Decisions
- **Recursive detail truncation in `DevOpsCLIError.__init__`**: `_sanitize_exception_details` runs `mask_dict_secrets(details)` first, then recursively truncates every `str` value inside nested dicts and lists/tuples to `CONST_MAX_ERROR_DETAIL_LENGTH` (256 chars) so secrets are masked before truncation and no substring leaks past the bound.
- **`UnexpectedError` and CLI boundary in `src/devops_cli/main.py`**: `_delegate` catches `Exception` on command execution; it re-raises `typer.Exit` unchanged so normal CLI exits keep their status without double logging, logs the full traceback on unexpected non-domain errors, wraps non-`DevOpsCLIError` failures into `UnexpectedError(f"{UnexpectedError.error_code}: {exc}")`, prints `err.message`, and exits with `CONST_EXIT_FAILURE` (`err.exit_code`).
- **Domain exception conversion with dual inheritance where needed**: Existing dual-inherited subclasses (`ValidationError`, `ConfigurationError`, `GitOperationError`, `GitHubOperationError`, `ToolExecutionError`, `LLMInferenceError`, `HarnessValidationError`, `SandboxValidationError`, `KubernetesContextError`, etc.) satisfy both `DevOpsCLIError` and `except ValueError` / `except RuntimeError` callers. Narrow `TypeError` or framework callback contracts that cannot change exception type either use a dual-inherited subclass or explicit ast-grep suppression naming `no-bare-builtin-raise` with justification.
- **`ast-grep` rule scoped to `src/**` excluding `*validator` decorators**: Enforced at `severity: error` via `.ast-grep/rules/no-bare-builtin-raise.yml`, verified by `.ast-grep/rule-tests/no-bare-builtin-raise-test.yml`, keeping `tests/` free to raise `TypeError` per `docs/TESTING.md`.
- **Single PR**: Implements the base bound, manual slice removal, CLI boundary handler, raise conversion, `ast-grep` rule, and doc updates in one coherent change.

## Rejected alternatives
- **Use Ruff `TRY002`**: Ruff `TRY002` only flags `raise Exception`, not bare `ValueError`, `RuntimeError`, or `TypeError`.
- **Scan `tests/` in `no-bare-builtin-raise`**: `docs/TESTING.md` requires test builders to raise `TypeError`.
- **Ship rule at warning severity**: Warnings fail to block regressions and violate `.pre-commit-config.yaml` policy.
