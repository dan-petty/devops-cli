# Proposal: The domain hook scans the commits of a push

## Why

The hook `gitleaks-domain` runs only at a commit and reads only the staged changes (#11480). git runs no `pre-commit` hook for a rebase, a cherry-pick, an `am` and a merge with no conflict. Such a commit reaches the public repository with no scan, and the step of `ci.yml` finds the domain after the push.

## What Changes

- `.pre-commit-config.yaml`: the hook `gitleaks-domain` also runs at the stage `pre-push`, after `branch-current`, and scans the pushed commits. The limit of `zizmor` goes from 10 s to 5 s, and the new hook gets these 5 s.
- `docs/SDLC.md`, `CONTRIBUTING.md` and rule 8 of `SECURITY.md`: the text on the push hooks names the scan.

The change fits one pull request, with the change that finds the config of a workspace, because both edit the same hook.

## Capabilities

### Modified Capabilities

- `ci-gitleaks`: two ADDED requirements with six scenarios.

## Impact

A push of a commit that names the configured domain exits 1 and sends nothing. A person with no private config sees the warning at a push and the push goes on. No code of `src/` changes.

## Feasibility

The premise was confirmed with command output on 2026-12-25 with gitleaks 8.30.1 and git 2.55.0: in a scratch repository, a commit from `git cherry-pick`, `git rebase`, `git merge --no-ff` and `git am` that names a synthetic domain passed each local hook, and `git push` sent it.

## Existing Tool Considered

`gitleaks git` scans the diffs of a range and `gitleaks stdin` scans text. `pre-commit` gives the pushed commit in `PRE_COMMIT_TO_REF`. gitleaks has no option that scans commit messages or file names. The change adds no dependency.
