# Proposal: #12203

## Why

Nine requirements of the living specifications state only that something was removed (#12203). The removal is complete, so each one describes no behavior. A plan that reads such a requirement has a reason to write a test that looks for the absence of a name, and `docs/TESTING.md` refuses such a test.

`roadmap-intake-jev` also describes the counter `devops_cli_roadmap_intake_jev_fields_total`, which intake does not send. A plan that reads it builds on a false fact.

## What Changes

- The nine requirements go. Eight state no behavior. The ninth, "Schedule comment removed", also says that no schedule starts the CI workflow. `check-definitions` now states which events start it.
- `python-minor-source` no longer names the deleted constants. The floor of the review and the scan for a copied Python minor stay.
- The two requirements on the counter of the Jev fields become one requirement on the decision record that mode `shadow` writes.
- Two more statements named the outcomes of that counter. "Jev fails in shadow" now states the decision record, and the fallback of mode `on` states the warning in the log and the count `fallbacks` of the result line.
- The Purpose of `ci-freshness`, `review-group-thread-pool` and `web-ui-bundle` no longer names a removal.
- The change deletes no internal code. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-task-prompts`, `devcontainer-init-options`, `review-group-thread-pool`, `rumdl-link-check`, `security-scan-surface`, `web-ui-bundle`: one requirement goes.
- `ci-freshness`: two requirements go.
- `check-definitions`: one requirement goes, and one requirement on the events of the CI workflow is new.
- `python-minor-source`: two requirements lose the names of deleted constants.
- `roadmap-intake-jev`: two requirements go, one is new and two change.

## Impact

- Changed: `openspec/specs/` only.
- No code, test, setting, metric, workflow or document of `docs/` changes.

## Feasibility

**Premise verdict:** holds

At e5cafd31b:

- `git grep -nE 'jev_error|jev_fields' -- src docs k8s` prints nothing. `ShadowIntakeModel.observation` in `src/devops_cli/roadmap/intake/intake_jev_shadow.py` writes one decision record for each candidate, with the resolver `model` or `fallback`.
- `JevIntakeModel.propose` in `src/devops_cli/roadmap/intake/intake_jev.py` logs a warning on a fallback and sends no metric. It counts the fallback, and `intake.py` writes the count into `fallbacks` of the result line of the intake job.
- `git grep` finds none of the deleted names of the nine requirements in `src/`, `web/` or `.github/`.
- `uv run devops docs check` refused a trial edit of `docs/DEVCONTAINER_USAGE.md` that named `devops devcontainer init --published`, a deleted subcommand of `devops scan` and the deleted option `--suppress`. So a check covers the two requirements on the text of the documents.
- `devops gh run list -w ci.yml -L 200 --json event` gave 126 runs of `pull_request` and 74 of `push` on 2026-12-30.

## Existing Tool Considered

`openspec validate --all --strict` checks the form of the delta and of the living specifications. It cannot tell if a requirement states a behavior, and the change builds no check for that. A review of the plan does it.
