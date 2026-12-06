# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/security/test_security_gitleaks.py` asserting `devops scan report` passes `cwd` at tree root, target `.`, and `--config <tree>/.gitleaks.toml` only when `.gitleaks.toml` exists
  - Verification: `$ uv run pytest -n 0 -q tests/security/test_security_gitleaks.py tests/review/test_review_untrusted_tree.py`
- [x] 1.2 Update `build_gitleaks_cmd` (`src/devops_cli/config/commands.py`) and `GitleaksScanner` (`src/devops_cli/security/gitleaks.py`)
  - Verification: `$ uv run pytest -n 0 -q tests/security/test_security_gitleaks.py tests/security/test_scan_report.py tests/review/test_review_untrusted_tree.py`

## 2. Verification

- [x] 2.1 Verify live report scan reports zero findings under `tests/` and static checks pass
  - Verification: `$ uv run devops scan report --sarif /tmp/report-8072.sarif --scanner gitleaks && uv run devops docs check && make lint`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
