# Proposal: #11050

## Why
A Renovate update of a package of the UI bundle reaches `main` with the type `chore`, so release-please makes no release and no changelog line for the new bundle. The bundle is runtime code. Pull request #11046 shows the cause. GitHub stores the squash title when Renovate turns on auto-merge. An agent changed the title from `chore(deps)` to `fix(deps)` 26 minutes later, and commit 9b8ceb54b still has `chore(deps)`.

## What Changes
- A rule of `.github/renovate.json` gives the eight packages that change the bytes of the bundle the prefix `fix(deps):`. The title is then correct before auto-merge turns on.
- `tests/invariants/test_workflow_contracts.py` compares the rule with `package.json`. A new package fails the test until it has the rule or a reason to be left out.
- `docs/SDLC.md` and `CONTRIBUTING.md` state the one step that is still necessary: build the bundle on the Renovate branch. They no longer tell an agent to change the title.

The change turns off no auto-merge, does not change the shared preset, and fits one pull request.

## Capabilities
- `release-concurrency-and-renovate` (modified): a new requirement gives the updates of the UI bundle the prefix of a release.
- `web-ui-bundle` (modified): a new requirement makes the build the one step on a Renovate branch.

## Impact
Each update of the eight packages makes a patch release. An update of Vite or its Vue plugin that leaves the bundle as it is also makes one.

## Feasibility
- The form `"commitMessagePrefix": "fix(deps):"` is the form of the other rules of the file. The preset sets `commitMessagePrefix`, and Renovate reads `semanticCommitType` only when no prefix is set (`compileCommitMessage` of `updates/generate.js`, Renovate 45.35.4). So the `semanticCommitType` of the issue has no effect.
- A local run of Renovate 45.35.4 (`--platform=local --dry-run=lookup`) with the previous release of each package gives the titles. Before the rule, all eight packages have `chore(deps):`. After it, they have `fix(deps):`, also in the group `tailwindcss monorepo`.

## Existing Tool Considered
- Renovate `packageRules` sets the title. The change adds no code that writes a title.
