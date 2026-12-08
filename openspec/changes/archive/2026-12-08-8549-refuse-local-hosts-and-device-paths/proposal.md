# Proposal: #8549

## Why
Rule 8 of `SECURITY.md` forbids `.local` internal host names and device paths in committed files, while `tests/invariants/test_committed_addresses.py` checks only RFC 1918 addresses and `.lan` hosts. Without gitleaks rules covering `.local` hosts and device paths, reviewers must catch both by hand.

## What Changes
- Add `local-network-name`, `local-network-name-python`, and `device-path` rules with narrow allowlists to `.gitleaks.toml`.
- Allowlist `cluster.local`, Python attributes (`threading.local()`, `self.local`, `TrialReason.LOCAL`), pseudo-devices, Bash `/dev/tcp/` and `/dev/udp/` socket paths, `CHANGELOG.md`, `tests/`, archived OpenSpec changes, and `.gitleaks.toml`.
- Update rule 8 in `SECURITY.md` to name `local-network-name` and `device-path` and remove `.local` hosts and device paths from manual review.

## Capabilities
### Modified Capabilities
- `ci-gitleaks`: Enforce `.local` host and device-path rules in staged commits and pull request ranges.

## Impact
- Config and policy docs only: `.gitleaks.toml` and `SECURITY.md`.

## Feasibility
Verified against `gitleaks` 8.30.1 in a scratch git repository using runtime-constructed synthetic inputs so no forbidden literal appears in committed files.

## Existing Tool Considered
`gitleaks` 8.30.1 already runs in pre-commit and CI (`Static Analysis`) with `--config .gitleaks.toml`. Reusing its regex and per-rule allowlist configuration avoids extra scan workflows or bespoke Python scanners and takes zero new code.
