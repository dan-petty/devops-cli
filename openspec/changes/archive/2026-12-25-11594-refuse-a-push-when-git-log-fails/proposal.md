# Proposal: The domain hook refuses a push when a git log of its texts fails

## Why

At a push, the hook `gitleaks-domain` reads the commit messages, the names of the added files and the merge resolutions with three `git log` calls. It did not check their exit codes. When one of them ended early, the hook scanned a shorter text, found nothing and let the push pass, although a message or a file name can hold the configured domain. The requirement in `ci-gitleaks` says that the hook refuses a push when git fails.

## What Changes

- `.pre-commit-config.yaml`: the three calls run in one group that stops at the first failure and ends with a line of its own. The hook lets a push pass only when the texts end with that line.
- `openspec/specs/ci-gitleaks/spec.md`: a scenario names this case.

## Capabilities

### Modified Capabilities

- `ci-gitleaks`: a scenario for a `git log` that ends early.

## Impact

A push whose `git log` fails is refused with the message that the scan failed. Each other push has the same result as before. The time limits of the push hooks do not change. No code of `src/` changes.

## Existing Tool Considered

`&&` of the shell keeps the exit code of each call. `set -o pipefail` is not an option, because each POSIX `sh` does not have it. gitleaks scans the diffs of a git range, but not the messages and the file names. The change adds no dependency.
