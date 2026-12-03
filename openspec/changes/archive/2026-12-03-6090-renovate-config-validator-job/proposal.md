# Proposal: #6090

## Why

No hook, make target or workflow of this repository runs `renovate-config-validator` on `.github/renovate.json`. A plan that changes the Renovate config has no validator to name as its proof (#6080). The issue asked for a `devops ci` row. The owner decided on 2026-12-01 that pre-commit and make targets replace `devops ci`, and #8042 deletes it. The shared workflow library already holds the validator, so a new row is the wrong design.

## What Changes

- `.github/workflows/ci.yml` gains the job `Workflows`. It calls `lint.yml` of `dan-petty/github-workflows` at the commit of release v0.8.9.
- `lint.yml` runs `renovate-config-validator --strict` on `.github/renovate.json`. It runs `actionlint` and `zizmor` too.
- `docs/TESTING.md` names the job as the proof of a Renovate config change.
- The job skips the schedule run and the release pull request, as the other jobs do.
- The change adds no `devops ci` row, no hook and no `npx` install.

## Capabilities

None. The change adds no `devops` command, option or message, so it has no spec delta.

## Impact

- A pull request that changes `.github/renovate.json` fails the job `Workflows` when the config is invalid.
- Each pull request runs one more job. It takes about one minute, and it runs on its own runner in parallel with the other jobs.
- The `actionlint` and `zizmor` steps repeat the hooks of `make lint` on the same files. The repeat costs seconds and keeps one lint for all repositories of the library.
- Renovate updates the pin with the pins of the other calls to the library.
- The job is no required check. No repository setting changes.

## Feasibility

- `git grep -n renovate-config-validator` finds no line in `.pre-commit-config.yaml`, `Makefile` or `.github/workflows/`.
- `lint.yml` at v0.8.9 (commit 24182da92e500bf2ddc7182eb0595e43ed4412c7) runs `suzuki-shunsuke/github-action-renovate-config-validator` v2.4.1 when `.github/renovate.json` exists. The tag is a commit, not an annotated tag object.
- `dan-petty/infra` calls the same workflow at v0.8.8 in the job `workflows`. The brief named v0.8.5. The latest release is v0.8.9, so the pin uses it.
- The validator reads no preset, so the job needs no network step.
- #8042 is open and deletes `devops ci`. A job in `ci.yml` stays valid after that change.

## Existing Tool Considered

`renovate-config-validator` through the shared workflow `lint.yml` covers the need. The change builds nothing: it adds one call of 16 lines, about 15k tokens and 30 minutes. The ADR 0010 install path (an `npx` row) is not used.
