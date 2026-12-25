# Proposal: #11417

## Why

A job of `.github/workflows/ghcr-retention.yml` runs the external action `dataaxiom/ghcr-cleanup-action` in this repository (#11417). By the owner decision of 2026-12-01, such a job lives in dan-petty/github-workflows, also with one caller. That repository has the same action at the same commit in a reusable workflow since v0.14.0 (dan-petty/github-workflows#167).

The triage answers of 2026-12-04 and 2026-12-07 on #4816 decide this move and two corrections. The workflow landed on 2026-12-07 without them:

- `delete-tags: sha256-*` has no effect. The attestation of an image has the tag `sha256-<digest>`, and the action keeps or deletes it with that image. All 17 runs from 2026-12-08 to 2026-12-24 print `no matching tags found` for each of the four packages.
- The requirement "An attestation outlives its registry tag" checks the attestation store of GitHub after a deletion that does not occur.

## What Changes

- The job calls `dan-petty/github-workflows/.github/workflows/ghcr-retention.yml` at the commit of v0.22.16. The daily schedule, the input `dry_run`, the four packages, the 30 days and the tags to keep stay as they are.
- The call sets no `delete-tags`. The job grants only `packages: write`, the one permission that the README of the action asks for.
- The spec names the call, holds no rule for `sha256-*` tags and loses the requirement on the attestation store. Its purpose no longer says that each package stays bounded, because each release tag stays.
- Two other files name the workflow or its action, and both stay right: the spec `ci-openssf-scorecard`, for `permissions: {}`, and the census of 2026-11-11 in `tests/fixtures/roadmap/`. No other test and no document names them.

## Capabilities

- Modified: `ghcr-retention` (the call of the shared workflow, what a run deletes, the attestation store).

## Impact

- The attestations of the kept releases stay, as today. The owner decision of 2026-11-19 on #4816 asked to delete their tags after 30 days, and the rule never did.
- The time limit goes from 10 to 15 minutes. The shared job sets it, and a call cannot set its own. The 17 runs took 165 s to 424 s, and the last one was the longest. The four packages held 13,636 versions on 2026-12-08 and 22,724 on 2026-12-24.
- The job shows as `Prune GHCR Images / GHCR retention`. The ruleset of `main` does not require it.
- After the merge, an agent starts the workflow once with `dry_run` set to true, before the next daily run at 04:00 UTC. `tasks.md` holds the command.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- A comparison of the inputs that the action gets today and from the call shows one difference, `delete-tags`. The result is the same for the daily run and for a manual run with `dry_run` true and false.
- With an empty `delete-tags` the action skips the rule: `src/cleanup-orchestrator.ts:129` of the action at that commit.
- `actionlint` and `zizmor --offline .github` report no finding.
- `actionlint` does not read a workflow of another repository. So it also ran on the call next to a local copy of the shared file of v0.22.16, and it found no error. In a counter-check it found a wrong input name and a missing permission.
- Not checked: a run of the new workflow on GitHub, and the full test suite.

## Existing Tool Considered

The reusable workflow of dan-petty/github-workflows covers the need. The change deletes the step with the external action and its pin, and adds no code.
