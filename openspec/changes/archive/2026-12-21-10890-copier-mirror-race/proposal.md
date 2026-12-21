# Proposal: #10890

## Why
The `onboard` job of the Service renders the template once for each repository, on lanes that run at the same time. Copier refreshes one shared mirror with no lock, so after a new commit of the template all but one render fail, and each failed repository gets a false onboarding issue (dan-petty/infra#614).

## What Changes
`devops_cli.github.onboard.baseline._render` holds one process lock for the Copier run.

## Capabilities
- `repos-onboard/cli`: the renders of one process do not run at the same time.

## Impact
The renders of one process run one after another. A render takes a few seconds.

## Feasibility
Loki of `roadmap-service` shows one burst in 7 days: 4 renders failed on 2026-12-21 at 06:10:15 to 06:10:17 UTC with `fetching ref refs/heads/main failed: incorrect old value provided`, just after the release v0.22.12 of the template. In `copier/_vcs.py` of Copier 9.19.1, `_get_or_create_mirror` makes the first clone safe against a second process and refreshes an existing mirror with no lock. A new test with two renders failed before the change.

## Existing Tool Considered
`threading.Lock` of the standard library.
