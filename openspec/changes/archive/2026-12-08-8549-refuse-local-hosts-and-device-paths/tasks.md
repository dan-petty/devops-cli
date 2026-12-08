# Tasks

## 1. Behavior

- [x] 1.1 Verify in an isolated scratch clone that `.gitleaks.toml` rejects staged `.local` hosts and hardware device paths with redacted output while allowing Python attributes, `cluster.local`, pseudo-devices, socket paths, `CHANGELOG.md`, `tests/`, and `.gitleaks.toml`
  - Verification: `$ bash .data/agent/scratch/test_8549.sh`
- [x] 1.2 Add `local-network-name`, `local-network-name-python`, and `device-path` rules to `.gitleaks.toml`
  - Verification: `$ gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`

## 2. Documents

- [x] 2.1 Update rule 8 in `SECURITY.md` and run `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
