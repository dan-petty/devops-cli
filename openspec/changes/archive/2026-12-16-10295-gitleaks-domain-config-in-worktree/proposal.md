# Proposal: The domain hook finds its config in a linked worktree

## Why

The hook `gitleaks-domain` reads `.data/gitleaks/domain.toml` of the checkout that commits (#10295). Git ignores this file and `devops devcontainer post-start` writes it in the main checkout only. A linked worktree has no such file, so the hook warns and exits 0 there. The domain check does not run, unless the person sets `GITLEAKS_DOMAIN_CONFIG` by hand. Agents and people commit in linked worktrees under `.data/agent/`.

## What Changes

- `.pre-commit-config.yaml`: the script of the hook `gitleaks-domain` falls back to `.data/gitleaks/domain.toml` of the main checkout when the variable is unset and the checkout has no own file.
- `openspec/specs/ci-gitleaks/spec.md`: one added requirement with one scenario.

## Capabilities

- Modified: `ci-gitleaks`.

## Impact

A commit in a linked worktree now runs the domain check with the private config of the main checkout. A commit in the main checkout and a commit with the variable set behave as before. No code of `src/` changes.

## Feasibility

The premise was confirmed with command output on 2026-12-16. A commit in the worktree `.data/agent/wt-10226` printed "The hook gitleaks-domain cannot read the private config at .data/gitleaks/domain.toml", and `git rev-parse --path-format=absolute --git-common-dir` printed the `.git` folder of the main checkout there.

## Existing Tool Considered

`pre-commit` and `gitleaks` have no option to find a config through the main checkout. `git rev-parse --git-common-dir` gives the main checkout with no new code. Copying the file into each worktree needs a step for each worktree and leaves a second copy of a private file. The change adds no dependency and about 4 lines of shell.
