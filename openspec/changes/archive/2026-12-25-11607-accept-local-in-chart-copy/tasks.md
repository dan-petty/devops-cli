# Tasks

## 1. The allowlist (other)

- [x] 1.1 Add the allowlist of the copy of Chart.js to the rule `local-network-name` in `.gitleaks.toml`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_gate.py`
- [x] 1.2 In a scratch repository, stage the copy of Chart.js 4.6.4, then the text `e.local()` in another file, and a synthetic token in the copy, and run `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` for each
  - Verification: the first scan exits 0, and the others exit 1 with the rules `local-network-name` and `github-pat`
