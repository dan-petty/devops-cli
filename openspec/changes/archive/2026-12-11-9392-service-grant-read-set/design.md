# Design

## Context

- `check_installation_grant` (`src/devops_cli/github/app_installation.py:595`) reads `GET /app/installations/<id>` and compares the grant with the union of `SERVICE_PERMISSION_SETS`. `_format_grant_deficits` names each set that asks for a missing permission.
- `_service_app` (`src/devops_cli/github/app_token.py:115`) asks for `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`. The init container `app-token` of the `roadmap-resolve` pod runs it.
- `resolve_cmd` (`src/devops_cli/commands/roadmap_jobs.py:373-413`) gives one `SpendCap` to the answer runs of all repositories. The loop stops when `result.stopped == "spend_cap"`. That stop comes only from `SpendCap.check` inside the answer run of a repository, so the run first lists and clones the next repository.

## Decisions

- Add `("CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS", CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS)` to `SERVICE_PERMISSION_SETS`, after the metrics set and before the drift set. The comment of the tuple names the init container of the `roadmap-resolve` pod and keeps the exclusion of the Renovate App. The tuple then holds 8 mappings, and the test of the tuple asserts the read set by identity.
- After the work of a repository, `resolve_cmd` asks `cap.allows()`. Sometimes the cap has no room for the next model call. If the run then has more items to take and another repository, the result of that repository gets `stopped="spend_cap"`. The existing check of `result.stopped` then ends the loop, and the plan of that repository prints the stop. `SpendCap.allows()` with no argument takes the largest call of the run as the estimate, as `SpendCap.check` does before each model call.
- The `roadmap-split` scenario of `--limit 1` over two repositories gets a test that runs `roadmap split --plan --limit 1` with one due item in each repository. The split loop already stops, so the test passes on the base.
- ADR 0059 gets its first `Status History` line, in the form `YYYY-MM-DD: Fact out of date: <what> (#N).` that `docs/adr/README.md` gives. The body of the record does not change, so its hash stays.

## Rejected alternatives

- Pass a second tuple to `check_installation_grant` for the tokens of the cluster jobs. Rejected: the comment of `SERVICE_PERMISSION_SETS` already says that the tuple holds the sets of the Service and of the cluster jobs. `_permission_sources` names each set in one message. A second tuple adds a second union for the same installation.
- Remove the read set from the token of the resolve pod and ask for the drift set there. Rejected: the drift set holds `administration: write` and `contents: write` (`src/devops_cli/config/constants.py:1718-1722`), and the main container of the pod runs a model. The read set is the minimum set of ADR 0059.
- Stop the loop with `if not cap.allows(): break` and print nothing. Rejected: the plan output then does not say why the run took fewer items than `--limit`. The test asserts the line `The run stopped before its last item: spend_cap.`.

## Risks / Trade-offs

- The cap estimate is the largest call of the run. A next repository with smaller calls could fit under the cap. The answer run already stops at the same estimate (`SpendCap.check`), so the guard does not change which model call the run makes.
- The guard also stops before a next repository whose items need no model call. An item with only `FORM`, `WAIT` or `P_STEP` questions makes no model call (`answer_item` in `src/devops_cli/roadmap/resolve_answer.py`). Before this change, the run took such an item in the next repository after the cap had no room. Now the item waits for a later run. The requirement accepts this trade-off: after the cap has no room, the run lists and clones no repository.
