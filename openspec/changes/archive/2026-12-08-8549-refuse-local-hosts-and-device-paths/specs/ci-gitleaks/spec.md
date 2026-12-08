## ADDED Requirements

### Requirement: Refuse .local hosts and device paths in commits
`.gitleaks.toml` SHALL define `local-network-name`, `local-network-name-python`, and `device-path` so `gitleaks` refuses staged or PR-range `.local` hosts and hardware device paths with redacted output while allowlisting `cluster.local`, Python `.local` attributes, Linux pseudo-devices, Bash socket prefixes, `CHANGELOG.md`, `tests/`, and `.gitleaks.toml`.

#### Scenario: Staged synthetic .local and hardware paths fail with redacted values
- **WHEN** a scratch clone stages a Markdown `.local` URL, a Python quoted `.local` host, a Python `.local` URL, or a hardware block device path under `/dev/` and runs `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`
- **THEN** each scan exits 1, names its rule ID, and redacts the matched value

#### Scenario: Allowlisted constructs and paths pass
- **WHEN** a scratch clone stages `threading.local()`, `self.local`, `TrialReason.LOCAL`, `svc.cluster.local`, pseudo-devices, Bash socket paths, `CHANGELOG.md`, a file under `tests/`, or the updated `.gitleaks.toml`
- **THEN** `gitleaks` exits 0 with no findings

#### Scenario: Rule 8 in SECURITY.md names the gitleaks rules
- **WHEN** `SECURITY.md` is searched for `local-network-name` and `device-path`
- **THEN** both rule names appear in rule 8 and the old unqualified person-review phrase is absent
