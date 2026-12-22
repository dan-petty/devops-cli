# Proposal: #11039

## Why
The check `UI Bundle` of #10939 fails when the packaged UI bundle is not the build of its sources. #11039 shows that it does not hold a Renovate pull request. Renovate turns on the auto-merge of GitHub, which waits only for the checks that the ruleset of `main` requires. `UI Bundle` is not one of them. Thus an update of a package of the bundle merges while the check fails, and `main` holds a stale bundle. The next pull request that changes `web/` then fails for a cause that is not its own.

## What Changes
The owner chose option 1 of #11039 on 2026-12-22: the bundle check runs inside a required check on each pull request.

- The job `semantic-title` of `.github/workflows/pr-checks.yml`, which makes the required check `Semantic PR title`, gets a last step `Check the Packaged UI Bundle`. The step runs `make web-ui-check` with the packages that the job installs already. On a failure it writes an annotation that names the bundle as the cause and the two build commands.
- The workflow `.github/workflows/web-ui-bundle.yml` goes, so one check owns the rule.
- `tests/invariants/test_workflow_contracts.py` pins the step: after the install, with no condition, no soft failure and no path filter, and with no second workflow.
- `docs/SDLC.md` and `CONTRIBUTING.md` state the way.

The change adds no install to a workflow, changes no rule of the ruleset and does not change `.github/renovate.json`. The requirement `CI runs the bundle check` of the capability `web-ui-bundle` names the workflow file that goes, so the change has a spec delta. The change fits one pull request.

Internal code that the change deletes: the workflow `web-ui-bundle.yml` (68 lines).

## Capabilities
- `web-ui-bundle` (modified): the requirements `CI runs the bundle check` and `Renovate PR gets build instruction` name the required check.

## Impact
Each pull request into `main` builds the bundle in `Semantic PR title`, which adds about 2 seconds to a job of about 43 seconds. A pull request with a stale bundle cannot merge: the required check fails, also on a Renovate pull request with auto-merge on. A pull request that changes an input of the bundle no longer starts the job `UI Bundle`, which took 67 seconds in the devtools container. A reader of a failed `Semantic PR title` must read the annotation or the name of the failed step to see that the bundle is the cause.

## Feasibility
- The ruleset: `devops gh api repos/dan-petty/devops-cli/rulesets/21466414` gives the required checks `OpenSpec`, `Semantic PR title`, `Static Analysis` and `Tests & Coverage`, with `strict_required_status_checks_policy: false`. `UI Bundle` is not in the list.
- Renovate: `renovate/base.json` of dan-petty/github-workflows holds `"platformAutomerge": true` (lines 18, 42 and 143, read on 2026-12-22). `.github/renovate.json` extends it.
- The job `semantic-title` holds Node and the packages already: `.github/workflows/pr-checks.yml:46-52` runs `actions/setup-node` with `.node-version` (24.24.0) and `npm ci --ignore-scripts`. `rg -n "npm ci|setup-node" .github/workflows` finds these steps only in `pr-checks.yml` and `web-ui-bundle.yml`.
- The job runs on each pull request into `main`, the release pull request also: it has no `if` and no path filter. `test_required_pull_request_checks_never_skip` pins the first, and the new bundle test pins the second.
- The cost of the step: `make web-ui-check` took 0.96 s in a worktree at `origin/main` (27af31958) after `npm ci --ignore-scripts` (3.9 s), and exit 0. The step `Check the Packaged UI Bundle` of run 51070625102 took 1 s. The job `Semantic PR title` of run 51074524147 took 43 s, of which `npm ci` took 5 s.
- The runner host has `make`, git and `python3`, which the target uses: the job `Static Analysis` runs `make lint` on the same runner image `ubuntu-26.04` (`.github/workflows/ci.yml:45,116`).
- The spec `renovate-service` and `test_renovate_config_enables_automerge_without_approval_gates` stay true: the change does not touch `.github/renovate.json`.

## Existing Tool Considered
- The required checks of a GitHub ruleset with GitHub auto-merge are the standard way to hold a merge. The change puts the check under a name that the ruleset requires already, and adds no code that holds a merge.
- `make web-ui-check` (#10939) is the check: Vite builds, and `git diff --exit-code` compares. The change adds no comparison code.
- Renovate `postUpgradeTasks` is option 2 of #11039, which the owner did not choose.
