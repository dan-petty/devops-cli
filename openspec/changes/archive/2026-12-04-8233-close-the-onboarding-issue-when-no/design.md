# Design

See `proposal.md` - Why for the motivation. The requirements are in `specs/repos-onboard/spec.md`.

## Context

`_run_with_workdir` of `src/devops_cli/github/onboard/service_onboard.py` walks the check rows of `ONBOARD_CHECK_ROWS` and renders the onboarding issue. Its branch at line 260 is the only place that knows that no row is actionable: `if not actionable and not final_report.person_steps:` returns at line 261 with `issue_number=None, issue_action="none"` and sends no write. The other branch renders the body and hands it to `_sync_onboarding_issue`, which creates, patches or leaves the issue alone (`src/devops_cli/github/onboard/service_onboard.py:227` returns before the write when the text matches).

The module holds a `GitHubSession` and sends its two issue writes through `session.rest` (`service_onboard.py:218` and `:232`). The session also gives the typed client, and the rest of the package reads it: `src/devops_cli/github/onboard/openspec_row.py:59` calls `session.client.folder_exists_at(repo, CONST_OPENSPEC_SPECS_DIR, ref)`. `GitHubClient` already holds the two calls that the close needs: `close_issue` at `src/devops_cli/github/client.py:1078` sends `PATCH` with `state: closed` and `state_reason`, defaulting to `completed`, and `create_issue_comment` at `:1083` sends `POST` of the comments route.

The tests of the row run over `tests/support/github_repository.py`, whose `RepositoryState` answers the reads and the writes of the rows from its fields (module docstring, line 5). Its issue routes are the three of `tests/support/github_repository.py:500` to `:502`: `GET` of the list, `POST` of the collection and `PATCH` of one issue. It answers no comments route, and `_update_issue` at `:742` copies the fields `body`, `title` and `state` only (`:746`), so it drops `state_reason`.

## Goals / Non-Goals

**Goals:**

- The clean branch of `_run_with_workdir` closes the open marker-identified issue as completed, with one comment that names the round before the close, and names the closed issue in its result.
- A round whose repository holds no open marked issue sends the same zero writes that it sends today.
- The fake of the tests answers the comment of the close from its state, so a test can show the two writes and the quiet round after them.

**Non-Goals:**

- No change of the CLI row `devops repos onboard`, of its `--plan` path, of the render of the issue body, or of the marker.
- No reopening of a closed issue: a repository whose rows drift again after a close gets a new issue, because `_find_open_onboarding_issue` reads the `state=open` list.
- No retry and no catch of a failed comment or close, beyond what the round does today for a failed write of the body.

## Decisions

- **Close in the clean branch of `_run_with_workdir`**: the write belongs where the round already returns early (`src/devops_cli/github/onboard/service_onboard.py:260`), because that branch is the one place that knows that no row is actionable. A new helper `_close_onboarding_issue(session, repo) -> int | None` holds the guard, the comment and the close, and the branch calls it once: the guard on the marker is the same question as `_find_open_onboarding_issue`, and the branch stays a list of steps rather than a nested pair of conditions.
- **Send the two calls through `session.client`**: `close_issue` and `create_issue_comment` (`src/devops_cli/github/client.py:1078` and `:1083`) already hold the shape of the `PATCH` and of the `POST`, and the package reads its typed client (`src/devops_cli/github/onboard/openspec_row.py:59`). So the module gains no second copy of `state`, `state_reason` or the comments route.
- **Comment first, then close**: `src/devops_cli/roadmap/finding_issues.py:705` calls `create_issue_comment` and `:706` `close_issue`, `src/devops_cli/roadmap/steps/grade_check.py:825` and `:826` do the same, and `openspec/specs/gh-issues-close/spec.md` states that the comment comes before the close, so the record exists even when the close fails.
- **Close with the state reason `completed`**: `close_issue` defaults to it (`src/devops_cli/github/client.py:1078`), and the round closes the issue because its work finished.
- **Name the action `closed`**: `OnboardServiceResult.issue_action` at `src/devops_cli/github/onboard/service_onboard.py:64` gains the value, so the caller and the tests see a close and not an update of the body. The branch returns the number of the closed issue and `"none"` when no marked issue is open.
- **Hold the comment in one module constant**: `_CLOSING_COMMENT: Final[str]` holds `The Service onboarding round found no missing row and no person step.`, a fixed sentence that names the round and needs no clock and no run id. One module reads it, so `CONTRIBUTING.md:231` gives it the `_<NAME>` form rather than a `CONST_` name of `config/constants.py`.
- **Answer the comment from the state of the fake**: `RepositoryState` gains a `comments` list and the route `("POST", rf"{repo}/issues/(?P<number>\d+)/comments", self._create_comment)`, which appends the issue number and the body and answers `201` with `next(self._ids)` as the id, beside the routes of `tests/support/github_repository.py:500` to `:502`. The harness answers every write of the row from its fields (docstring line 5), and the round after the close asserts the state: one comment and a closed issue.
- **Modify the existing requirement and add one**: `openspec/specs/repos-onboard/spec.md:657` says `The row SHALL send zero writes when every row is present`, and the close makes that clause false, so the delta MODIFIES that requirement to say `The row SHALL send zero writes when every row is present and no marked issue is open` and ADDS the requirement of the close with its scenarios. The owner asked for this edit in the triage finding of 2026-12-04 on #8233. The new text of the modified requirement has 499 characters, under `REQUIREMENT_MAX_CHARS` of 500 at `src/devops_cli/roadmap/stage/stage_change.py:55`, which `devops openspec check` applies to a MODIFIED requirement.
- **State the close in the document of the row**: `docs/repos/onboard.md:133` says that the round `keeps one onboarding issue (#4664)` and names no close, so it gains the sentence that the round closes the issue when no row is actionable and no person step stays, and that a later drift opens a new issue.

## Rejected alternatives

- **Close inside `_sync_onboarding_issue`**: that function runs only when the round holds a body to write, and `src/devops_cli/github/onboard/service_onboard.py:227` returns before its write when the text matches, so a clean round never reaches it.
- **Close from the CLI row `devops repos onboard`**: the `--plan` path sends `GET` requests only (`openspec/specs/repos-onboard/spec.md:26`), and the CLI does not own the issue of the Service.
- **Close with the state reason `not_planned`**: the project did the work, so the issue is no refusal and no duplicate, and `close_issue` defaults to `completed` (`src/devops_cli/github/client.py:1078`).
- **Reuse `issue_action` `updated` for the close**: it hides the close from the caller, and the tests that assert the action of a round (`tests/github/onboard/test_service_onboard.py:210:assert third.issue_action == "updated"`) would read the same value for a body write and for a close.
- **Close before the comment**: it breaks the order of `src/devops_cli/roadmap/finding_issues.py:705` then `:706` and the requirement of `openspec/specs/gh-issues-close/spec.md`, and a failed close would leave a closed issue with no record.
- **Write the comment with the run time or the repository name**: it needs a clock seam that a test over the fakes would have to fake, and the fixed sentence already names the round.
- **Send the two writes through `session.rest` as `_sync_onboarding_issue` does**: the `state_reason` body would live in a second place beside `src/devops_cli/github/client.py:1081`, and the two wrappers already exist for exactly these calls.
- **Add the requirement only and leave the existing one alone**: the clause `The row SHALL send zero writes when every row is present` of `openspec/specs/repos-onboard/spec.md:657` would stay false for a clean repository whose marked issue is open.
- **Register the comments route in the one test that needs it**: `tests/support/github_repository.py` answers the other writes of the row from its state, and a route that one test registers would leave the fake able to answer the `PATCH` of a close and not the `POST` of its comment.

## Risks / Trade-offs

- [The first round after the merge sends two writes to each repository whose marked issue is open, and nine such issues are named by the issue] → the writes are one comment and one close, the round sends them once, and `tests/github/onboard/test_service_onboard.py` proves the quiet round after them.
- [A repository that drifts again after a close gets a second issue, and a reader may read the closed one as current] → the closed issue keeps the comment that says the round found no missing row, and the document of the row states that a later drift opens a new issue.
- [A failed comment or close fails the row, as a failed body write does today] → no catch is added, so the row keeps one rule for a failed write, and the comment before the close keeps the record when the close fails.
- [The description of the modified requirement is near the 500 character limit] → the delta holds 498 characters, and `devops openspec check` fails on a longer text, so an edit that pushes it over is caught by the hook.

## Open Questions

- The count of open marked issues in the eight other repositories that the issue names is unverified by this run: the snapshot holds the issues of devops-cli only. The change does not depend on the count, because the close runs on the next round of each repository of `service.repos`.
