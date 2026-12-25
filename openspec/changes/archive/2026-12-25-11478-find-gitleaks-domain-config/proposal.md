# Proposal: The domain hook finds the config of an enclosing workspace

## Why

The hook `gitleaks-domain` reads `.data/gitleaks/domain.toml` of the checkout and of its main checkout (#10295). `devops devcontainer post-start` writes the file in the workspace folder. A clone under the `repos/` folder of a workspace has no such file, so the hook warns, scans nothing and exits 0 (#11478).

## What Changes

- `.pre-commit-config.yaml`: the script of the hook goes up from the main checkout and uses the nearest `.data/gitleaks/domain.toml` that the same user owns.
- `docs/SDLC.md` and rule 8 of `SECURITY.md`: the text on the hook names the folders.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `ci-gitleaks`: one ADDED requirement with three scenarios.

## Impact

A commit in a clone below a workspace now runs the domain check. A person with no config sees the same warning and the same exit status 0. No code of `src/` changes.

## Feasibility

The premise was confirmed with command output on 2026-12-25: in a linked worktree of a clone below a workspace, `pre-commit run gitleaks-domain` printed "The hook gitleaks-domain cannot read the private config" and passed, while the workspace held the file.

## Existing Tool Considered

`gitleaks` and `pre-commit` have no option that looks for a config in the folders above. The change adds no dependency and about 6 lines of shell.
