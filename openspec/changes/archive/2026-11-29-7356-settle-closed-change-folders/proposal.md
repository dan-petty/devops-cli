# Proposal: #7356

## Why
`openspec/changes/` on `main` holds five active change folders of closed items with no archive. `devops roadmap plan-recheck` reports `cleanup` for all five folders. Two delivered changes (`3077-an-agent-that-needs-a-decision` and `3447-read-named-pull-request-files`) keep 15 requirements outside `openspec/specs/`. Three folders (`1327-infra-commands-edge-fakes`, `2176-use-mutation-to-merge-or-delete`, and `3782-the-placement-rule-fits-the-nvme`) represent superseded or unbuilt plans that look like active work.

## What Changes
- Verify the test suites of `3077-an-agent-that-needs-a-decision` and `3447-read-named-pull-request-files` and archive both changes into `openspec/specs/`.
- Verify `k8s/README.md` holds `## Local-Path Volume Placement` from `3782-the-placement-rule-fits-the-nvme` and remove the `3782` folder.
- Verify `src/devops_cli/commands/tf.py` still holds `_resolve_tf_binary`, remove `openspec/changes/1327-infra-commands-edge-fakes/`, and record the unbuilt plan tasks on `#1327`.
- Remove `openspec/changes/2176-use-mutation-to-merge-or-delete/` and record all nine unbuilt task groups (17 campaign rows) on `#2176` and continuing open issue `#6420`.

## Capabilities
- `roadmap-inbox`, `roadmap-owner-question`, and `roadmap-stage/verification` receive the 15 archived requirements from `3077` and `3447`.
- This change itself sets `skip_specs: true` because it writes no new product behavior beyond archiving those delivered specs and removing stale folders.

## Impact
- Moves `3077-an-agent-that-needs-a-decision` and `3447-read-named-pull-request-files` under `openspec/changes/archive/`.
- Removes the three unbuilt or replaced folders from `openspec/changes/`.
- Brings `devops roadmap plan-recheck` to zero `cleanup` results.

## Feasibility
Confirmed against `uv run devops roadmap plan-recheck`, targeted `pytest` runs (`86 passed` across the test suites of `3077` and `3447`), `k8s/README.md`, and `src/devops_cli/commands/tf.py`.

## Existing Tool Considered
Alternatives check recorded `not-applicable` for this chore. Uses the existing `devops openspec archive`, `openspec validate --all --strict`, and `devops roadmap plan-recheck` commands with zero custom build cost.
