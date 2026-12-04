# Proposal: #8233

## Why

The `onboard` row of the Service never closes its onboarding issue. A round that finds no actionable row and no person step returns from `_run_with_workdir` with `issue_number=None` and sends no write (`src/devops_cli/github/onboard/service_onboard.py:260`). So the issue stays open with the body of the last round that found a missing row, and that body is wrong: it lists a dependency that the repository now holds. Only a person can close the issue, and the issue names nine repositories whose onboarding issue a person must close.

## What Changes

- A round that finds no actionable row and no person step SHALL post one comment on the open issue of the repository whose body holds `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, and then close that issue with the state reason `completed`. The round SHALL send no comment and no close when no open issue holds the marker.
- The two calls go through the existing wrappers `GitHubClient.create_issue_comment` and `GitHubClient.close_issue`, which send the POST and the PATCH over the one session that ADR 0006 requires. The branch that holds the close is the one that knows that no row is actionable.
- `OnboardServiceResult.issue_action` gains the value `closed`, and the result of a round that closed an issue holds its number.
- The test fake `RepositoryState` of `tests/support/github_repository.py` answers `POST /repos/{repo}/issues/{number}/comments` and records the comment, as it answers the other writes of the row.
- `docs/repos/onboard.md` says that the round closes the issue when no row is actionable and no person step stays.
- The row changes what the Service does, so the delta of `repos-onboard` MODIFIES the requirement whose "zero writes" clause the close makes wrong, and ADDS the requirement of the close.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `repos-onboard`: the marker-identified onboarding issue is closed as completed, with one comment before the close, when no row is actionable and no person step stays.

## Impact

- Code: `src/devops_cli/github/onboard/service_onboard.py`.
- Tests: `tests/github/onboard/test_service_onboard.py`, `tests/support/github_repository.py`.
- Documents: `docs/repos/onboard.md`.
- No new dependency, no new command and no new option. `pyproject.toml` gains no line.
- A clean repository whose marked issue is still open gets two writes once, a comment and a close, and none in each later round. A clean repository with no marked issue keeps its zero writes.
- `_run_onboard_adapter` (`src/devops_cli/roadmap/run.py:1234`) reads no field of the result, so the new `issue_action` value changes no job outcome.

## Feasibility

- The premise holds at the base commit. The probe `grep -n -i 'closed\|"state"' src/devops_cli/github/onboard/service_onboard.py` prints nothing and exits 1, so the module sends no close and no state change. `src/devops_cli/github/onboard/service_onboard.py:260:    if not actionable and not final_report.person_steps:` is the branch that returns at line 261 with `issue_number=None, issue_action="none"` and sends no write.
- The wrappers exist and are used elsewhere in the same way. `grep -n "def close_issue\|def create_issue_comment" src/devops_cli/github/client.py` gives `1078:    def close_issue(self, repo: str, number: int, *, reason: str = "completed") -> None:` and `1083:    def create_issue_comment(self, repo: str, number: int, body: str) -> None:`. `src/devops_cli/roadmap/finding_issues.py:705` calls `create_issue_comment` and then `:706` `close_issue`, and `src/devops_cli/roadmap/steps/grade_check.py:825` and `:826` do the same, so the comment before the close is the order of the project. The package already reads its session's typed client, as `src/devops_cli/github/onboard/openspec_row.py:59:    if session.client.folder_exists_at(repo, CONST_OPENSPEC_SPECS_DIR, ref):` shows.
- The fake of the tests answers the close and not the comment. This run built `RepositoryState("example-org/app")` with one open issue whose body holds the marker and called `answer` for the three requests: `POST /repos/example-org/app/issues/1/comments -> None`, `PATCH /repos/example-org/app/issues/1 -> 200`, `GET /repos/example-org/app/issues?state=open&per_page=100 -> 200`. An answer of None is the 404 of `GitHubApiFake`, so the row would fail on the comment until the fake answers it. `tests/support/github_repository.py:500` to `:502` name the three issue routes and none holds `comments`. After the PATCH, `state.issues[0]["state"]` is `closed` and the open listing is `[]`, so the round after the close finds no open marked issue and sends no write.
- The fake drops `state_reason`: `tests/support/github_repository.py:746` copies the fields `body`, `title` and `state` only. So a test asserts `state_reason` in the body of the PATCH that the fake records, not in the state of its issue.
- The capability holds 79 requirements at this commit: `grep -c "^### Requirement:" openspec/specs/repos-onboard/spec.md` gives `79`, and the change adds one, so the file stays at or under the limit of 80.
- The description of the requirement that the change modifies has 498 characters, and `src/devops_cli/roadmap/stage/stage_change.py:55:REQUIREMENT_MAX_CHARS: Final[int] = 500` is the limit that `devops openspec check` applies to an ADDED or a MODIFIED requirement. The new text of that requirement also has 498 characters, and this run measured both with `len()`. The clause `The row SHALL send zero writes when every row is present` of `openspec/specs/repos-onboard/spec.md:657` is false once the row closes the issue, so the requirement is MODIFIED and not left as it is.
- The document that the change corrects is `docs/repos/onboard.md:133`, which says of the round: "It writes only rows 8 and 9, and it keeps one onboarding issue (#4664)." It names no close.
- The census of the issues that the change serves: the snapshot of this run holds `issue-index.jsonl` with 348 open issues of devops-cli, and 0 of them hold `<!-- devops roadmap onboard -->`. The snapshot holds one of the nine issues that #8233 names, `issues/7785.json`, and it is `closed` with the marker in its body. The other eight issues are of other repositories, which the snapshot does not hold, so this run leaves their count unverified; the command that gives the count of this repository again is `grep -c '<!-- devops roadmap onboard -->' <snapshot>/issue-index.jsonl`, where `<snapshot>` is the read-only snapshot folder of the plan run.
- A first check against the real system: `uv run devops ci test tests/github/onboard/test_service_onboard.py` on the branch, then `uv run devops ci docs` for the document, then `uv run devops openspec check` for the delta.

## Existing Tool Considered

The alternatives check of the issue gives gidgethub (https://pypi.org/project/gidgethub, Apache-2.0 AND MIT, last activity 2026-11-20) the verdict `in-use`, and it covers the PATCH of the issue route and the POST of the comments route. The project already wraps both calls: `GitHubClient.close_issue` and `GitHubClient.create_issue_comment` of `src/devops_cli/github/client.py`, over the one session of ADR 0006. The change builds no own code: it adds two calls in the existing branch, and it adds no dependency. The change deletes no internal code: `_run_with_workdir`, `_find_open_onboarding_issue` and `_sync_onboarding_issue` keep their names, their bodies and their callers.

## Dependencies

None.
