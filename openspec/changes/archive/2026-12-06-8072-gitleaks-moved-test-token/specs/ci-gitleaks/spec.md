## ADDED Requirements

### Requirement: Report scan runs Gitleaks from tree root with tree config
Non-isolated directory scans in `GitleaksScanner` (as invoked by `devops scan report`) SHALL pass `.` as the target path from the scanned tree root as `cwd`, and SHALL pass `--config <tree>/.gitleaks.toml` when that file exists and omit `--config` when it does not. Isolated review scans MUST continue using `CONST_REVIEW_SCAN_GITLEAKS_CONFIG` and an empty `--gitleaks-ignore-path`.

#### Scenario: Directory report scan with and without tree config
- **WHEN** `devops scan report --sarif` runs `gitleaks` on a tree with `.gitleaks.toml`, on a tree without `.gitleaks.toml`, and when an untrusted review runs in isolated mode
- **THEN** the tree with `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and `--config <tree>/.gitleaks.toml`; the tree without `.gitleaks.toml` invokes `gitleaks` with `cwd` at tree root, target `.`, and no `--config`; and the isolated review keeps `CONST_REVIEW_SCAN_GITLEAKS_CONFIG`
