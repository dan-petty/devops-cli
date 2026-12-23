# Proposal: #11113

## Why
The hooks `bandit-src` and `bandit-tests` run only in the manual stage, so a security finding shows in CI and not at commit. Together they take about 57 seconds (18 s `src` + 39 s `tests`) locally and add ~48 seconds to the Static Analysis CI job. Ruff is already in use at commit time and implements the same rules under group `S`.

## What Changes
- Enable Ruff `S` rules in `pyproject.toml`, plus explicit preview import rules `S401`–`S403`, `S405`–`S409`, `S411`–`S413`, and `S415` (`explicit-preview-rules = true` stays on). Remove the redundant standalone `S110` and `S112` entries from `select`.
- Ignore `S404` and `S603` repo-wide (matching `.bandit` `B404` and `B603`), `S105` in `src/devops_cli/lang/en/*.py` (English UI text keys, not credentials), and Bandit's low-severity rules (`S101`, `S105`, `S106`, `S107`, `S311`, `S607`) in `tests/**`.
- Add targeted `# noqa: SXXX` markers with reasons on the 61 pre-existing sites in `src/` and `tests/` while keeping existing `# nosec` markers so `devops scan report` continues to honor them.
- Remove the `bandit-src` and `bandit-tests` hooks from `.pre-commit-config.yaml`, `k8s/devops/configmap-branch-gate.yaml`, and `src/devops_cli/roadmap/runner_tools.py`.
- Keep `.bandit` intact for `devops scan report`.
- Update `docs/SDLC.md`, `docs/TESTING.md`, `docs/ROUTINE_TASKS.md`, `k8s/README.md`, `CONTRIBUTING.md`, knowledge-base notes, `tests/commands/test_security_bandit.py`, and `tests/roadmap/test_roadmap_runner_tools.py`.

## Capabilities
- Modified: `ci-security-gate` — Ruff `S` rules replace the `bandit-src` and `bandit-tests` hooks; `.bandit` and `# nosec` remain for `devops scan report`.
- Modified: `uv-malware-check` — remove `bandit-src` and `bandit-tests` from the list of pre-commit hooks checked for `UV_MALWARE_CHECK=0`.

## Impact
- Security findings (`S102`–`S108`, `S310`, `S602`, `S608`, and all other `S` rules) now fail at commit time in `ruff-check` instead of waiting for CI.
- CI Static Analysis and branch gate no longer run Bandit.
- `devops scan report` is unchanged and still uses `.bandit` and `# nosec`.

## Feasibility
Verified against Ruff 0.17.8 and Bandit 1.9.4 in this workspace:
- `ruff check --select S` runs over the entire repo in under 1 second.
- `bandit-src` took 18 s and `bandit-tests` took 39 s locally; both exited 0.
- `S401`–`S415` (except `S410`, which is stable) are preview rules in Ruff 0.17.8 and report 0 hits across `src/` and `tests/`.

## Existing Tool Considered
Ruff (`S` rule group, flake8-bandit) is already installed and runs in the `pre-commit` stage.
