# Design: Run gitleaks in the commit hook and in CI

## Context

Issue #7221 adds secret detection with `gitleaks` to both local commits (`.pre-commit-config.yaml`) and CI pull request validation (`.github/workflows/ci.yml`).

## Decisions

1. **System pre-commit hook reading the staged index**:
   - Chosen: A `repo: local` hook with `id: gitleaks`, `language: system`, `stages: [pre-commit]`, `pass_filenames: false`, and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml`. The devtools image provides `/usr/local/bin/gitleaks` with no Go toolchain build step, and `--staged` scans only committed changes while ignoring untracked scratch files under `.data/agent/`.
   - Rejected: Upstream `gitleaks/gitleaks` Go hook (requires Go toolchain at install time) or scanning working trees (flags gitignored/scratch files).
2. **Shared `.gitleaks.toml` allowlist extending default rules**:
   - Chosen: `[extend] useDefault = true` with path allowlists for `tests/` (unit tests and fixtures using synthetic tokens), archived OpenSpec changes/masking spec examples, and the Grafana tool KB example.
   - Rejected: `.gitleaksignore` fingerprints (brittle when test lines move) or CLI flags unsupported by `gitleaks git --staged`.
3. **Required step in `Static Analysis` job of `.github/workflows/ci.yml`**:
   - Chosen: Copy `gitleaks` from `./.github/actions/devtools-commands` (matching `.github/workflows/copilot-setup-steps.yml`) and run `gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose --config .gitleaks.toml` when `github.event_name == 'pull_request'`. `Static Analysis` is a required check and fails the PR when any secret is detected.
   - Rejected: Relying on the non-blocking SARIF `Security Scan` step or adding a separate workflow.
