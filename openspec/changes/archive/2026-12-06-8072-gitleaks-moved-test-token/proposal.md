# Proposal: #8072

## Why

In `#8072`, `devops scan report --sarif` calls Gitleaks with the resolved absolute directory path of the scanned tree and no `--config` flag, causing Gitleaks to emit absolute file paths that never match the `^tests/` allowlist in `.gitleaks.toml`. Moving or editing lines above synthetic test tokens under `tests/` therefore raises false-positive "new" code-scanning alerts.

## What Changes

- Update `build_gitleaks_cmd` in `src/devops_cli/config/commands.py` to accept optional `config_path` and append `--config <config_path>` when provided.
- Update `GitleaksScanner.scan` and `GitleaksScanner.build_command` in `src/devops_cli/security/gitleaks.py` so non-isolated directory scans (used by `devops scan report`) pass target `.` from the resolved tree `cwd` and pass `--config <tree>/.gitleaks.toml` when that file exists, while isolated review scans continue using `CONST_REVIEW_SCAN_GITLEAKS_CONFIG` and empty `--gitleaks-ignore-path`.
- Add offline tests in `tests/security/test_security_gitleaks.py` for directory report scans with and without `.gitleaks.toml`.

## Capabilities

### Modified Capabilities

- `ci-gitleaks`: `devops scan report` invokes Gitleaks from the scanned tree root with `.` and the tree's `.gitleaks.toml` when present, while untrusted review scans keep isolation configuration.

## Impact

- Modified source: `src/devops_cli/config/commands.py`, `src/devops_cli/security/gitleaks.py`.
- Modified tests: `tests/security/test_security_gitleaks.py`.

Does this change fit one pull request? Yes, all edits concern Gitleaks command invocation for non-isolated directory scans.

## Feasibility

Confirmed in source and `gitleaks version` (8.30.1):
- `BaseSecurityScanner._resolve_cwd` resolves a directory target to its root on disk (`src/devops_cli/security/base.py:668`).
- `GitleaksScanner.build_command` previously kept `target_path` unchanged for single `Path` arguments (`src/devops_cli/security/gitleaks.py:202`), sending an absolute path instead of `.`.
- `.gitleaks.toml` holds `^tests/` under `[allowlist].paths`.

## Existing Tool Considered

Uses the already-installed `gitleaks` binary (v8.30.1, MIT) with its `--config` flag and relative path targeting rather than post-filtering findings or maintaining duplicate allowlist config.
