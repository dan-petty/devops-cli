# Tasks: #8233

## 1. Close the marked issue of a clean round

Kind: behavior. Reads: `src/devops_cli/github/onboard/service_onboard.py`, `src/devops_cli/github/client.py`, `tests/github/onboard/test_service_onboard.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/github/onboard/service_onboard.py`, `tests/github/onboard/test_service_onboard.py`, `tests/support/github_repository.py`.

- [x] 1.1 Write the failing cases of the delta in `tests/github/onboard/test_service_onboard.py`, with a helper `_patch_json(harness, path_suffix)` beside `_post_json` that reads the `PATCH` bodies of `harness.api.sent`: `test_a_clean_round_closes_the_marked_issue_with_one_comment` runs a round on the un-onboarded repository, calls `state.merge_template_pull()` and `state.onboard(release_flow=True)`, clears `api.sent` and runs the round again, and asserts that `writes()` is `[f"POST /repos/{REPO}/issues/{n}/comments", f"PATCH /repos/{REPO}/issues/{n}"]` in that order, that the comment body is `The Service onboarding round found no missing row and no person step.`, that the `PATCH` body is `{"state": "closed", "state_reason": "completed"}`, that `(result.issue_number, result.issue_action) == (n, "closed")`, and that `state.issues[n - 1]["state"] == "closed"`; `test_the_round_after_the_close_sends_no_write` runs one more round over that state and asserts `writes() == []`, `(result.issue_number, result.issue_action) == (None, "none")`, `len(state.comments) == 1` and the issue still `closed`; `test_a_person_step_keeps_the_marked_issue_open` runs a first round to create the issue, calls `state.merge_template_pull()` and `state.onboard(release_flow=True)`, sets `state.installed = False` and runs a round, and asserts that no `PATCH` body of the issue holds `state`, that no comment `POST` is sent and that the issue stays `open`; `test_an_open_issue_without_the_marker_stays_open` calls `state.onboard(release_flow=True)`, appends an open issue of the repository whose body holds no `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, and asserts `writes() == []`, `(None, "none")` and the issue still `open`. No existing case of the file changes: `test_complete_repository_sends_zero_writes`, `test_due_table_runs_onboard_row_for_managed_repo` and `test_second_unchanged_round_sends_zero_writes_and_changed_rows_patch_issue` hold no open marked issue
  - Verification: `$ uv run devops ci test tests/github/onboard/test_service_onboard.py` fails on the base
- [x] 1.2 Add `_CLOSING_COMMENT: Final[str]` and `_close_onboarding_issue(session, repo) -> int | None` to `src/devops_cli/github/onboard/service_onboard.py`: the helper returns `None` when `_find_open_onboarding_issue` gives no issue, and otherwise sends `session.client.create_issue_comment(repo, number, _CLOSING_COMMENT)` and then `session.client.close_issue(repo, number)` and returns the number; call it from the branch at line 260 and return its number with `issue_action="closed"`, or `None` with `"none"`; add `"closed"` to the `Literal` of `OnboardServiceResult.issue_action` at line 64. Add the `comments` list and the `("POST", rf"{repo}/issues/(?P<number>\d+)/comments", self._create_comment)` route beside the issue routes of `tests/support/github_repository.py:500` to `:502`, which records the issue number and the body and answers `201` with `next(self._ids)` as the id
  - Verification: `$ uv run devops ci test tests/github/onboard/test_service_onboard.py` passes

## 2. State the close in the document of the row

Kind: other. Reads: `docs/repos/onboard.md`. Changes: `docs/repos/onboard.md`.

- [x] 2.1 Rewrite the paragraph of `docs/repos/onboard.md:133` to state that the round closes the marker-identified issue as completed, with one comment before the close, when no row is actionable and no person step stays, and that a repository whose rows drift again after a close gets a new issue
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A test over the fakes: a repository whose checked rows are all `present` and whose open issue holds the marker gets one `POST` of the comments route and one `PATCH` with `state: closed` and `state_reason: completed`, and no other write of the round.
- Group 1: The comment of the close comes before the close, and the round sends no second comment.
- Group 1: The round after the close sends no `PATCH` and no `POST` on an issue route, holds `issue_number` `None` and `issue_action` `none`, and leaves the issue closed with its one comment.
- Group 1: An open issue whose body holds no marker stays open and gets no write, and a round that finds a person step sends no close and leaves the issue open.
- Group 1: The token of the round asks for the same permissions: `test_the_round_asks_for_the_token_of_the_onboard_rows` still passes with `_ONBOARD_PERMISSIONS` of `issues: write`.
- Group 2: `docs/repos/onboard.md` names the close, the comment before it, and the new issue of a later drift.
- Group 2: The spec delta modifies the zero-write sentence of `openspec/specs/repos-onboard/spec.md:657` to say that the row sends zero writes when every row is present and no marked issue is open.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- Pending a person: after the merge, the next round of the Service closes the open marked issue of each repository of `service.repos`. The snapshot of the plan run holds no open marked issue of devops-cli and holds the marked issue devops-cli#7785 closed, and the other eight repositories of #8233 are outside it, so their count stays unverified here.
