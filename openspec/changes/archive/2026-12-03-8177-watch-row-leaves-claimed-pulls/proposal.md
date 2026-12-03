# Proposal: #8177

## Why

The watch row starts a fix-checks Job on a pull request of the bot whose item holds an owner label of an agent or a person (#8177). The step `fix-checks` refuses a claimed item, so the Job always stops with the reason `Item holds an owner label`, and its result line counts as a failed attempt of `fix_checks`. Of the 9 `fix_checks` result lines of 7 days, read on 2026-12-03, 3 are of this kind.

ADR 0021, section 8, gives the selection rule of a fix unit: its item has no claim of an agent or a person. The due-step function does not apply this rule to a failed check.

## What Changes

- `_failed_steps` in `src/devops_cli/roadmap/steps/watch.py` gives no due step for a bot pull request that a person or an agent holds: the item holds a stop, or an owner label claims the item or the pull request. The claim of the Service is no such claim.
- `_failed_steps` and `_conflict_steps` read one predicate, `_owner_holds`, for this condition. `_conflict_steps` keeps its behavior.
- The change removes Job starts that always stop. It adds no gate on the work of an agent, and no cap, retry or screen of the step changes.
- `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md` say that a claimed bot pull request gets no fix-checks Job.

The change alters what `due_steps` returns, which the watch row shows as a Job start, so it has a spec delta.

The change fits one pull request.

## Capabilities

- `roadmap-watch-row`: MODIFIED requirement "The due_steps pure function routes pull request states".

## Impact

- A claimed bot pull request with a failed check gets no fix-checks Job and no result line. The claimant repairs it.
- A bot pull request with no claim gets the fix-checks Job as before.
- The step `fix-checks` keeps its own refusal of a claimed item, for a claim that a person or an agent sets after the row started the Job.

## Feasibility

The premise holds on `origin/main` at `ac9554081`:

- `src/devops_cli/roadmap/steps/watch.py:346` returns early only for `state.stopped`, and line 352 gives `fix_checks` for each other bot pull request whose failed check has a class of `FIX_CHECK_CLASSES`.
- `src/devops_cli/roadmap/steps/watch.py:359` (`_conflict_steps`) already leaves a claimed pull request: `if state.stopped or state.claimed or bool(claim_labels(state.labels))`.
- `src/devops_cli/roadmap/watch_row.py:478` sets `claimed` from the owner labels of the pull request and of the item, and `_delivery_draft` gives `False` for a claimed draft, so a claimed draft reaches line 352.
- `src/devops_cli/roadmap/steps/fix_checks.py:283` gives `FixChecksResult.STOPPED` with the reason `Item holds an owner label`.
- The new tests fail on this base: `due_steps` gives `(DueStep.FIX_CHECKS,)` for a claimed draft, and `watch_round` creates the Job `devops-cli-fix-checks-roadmap-1-<hash>` for an item that holds `owner/agent`.

## Existing Tool Considered

The need is one condition in a pure function of this project, so no outside tool or library applies. The change uses the code that the project has: `claim_labels` of `src/devops_cli/roadmap/claim.py` and the field `WatchState.claimed`, which `_conflict_steps` reads now. It builds no new claim check.

The change deletes no internal code. It moves the condition of `_conflict_steps` into `_owner_holds`.
