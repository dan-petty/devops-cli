# Proposal: #8178

## Why

`devops roadmap eval funnel` reads a pull request that names an item in the repository of the item, also when the pull request is in another repository (#8178). A run for one repository ended with exit 1 and no report: `GitHub has nothing at GET /repos/<owner>/<name>/pulls/207 (HTTP 404)`. Number 207 is an issue in that repository and a pull request in another repository. When the number is a pull request in the repository of the item, the command gives the item the dates of that other pull request and shows no error.

## What Changes

- `read_repo_funnel_items` in `src/devops_cli/roadmap/job_funnel.py` removes a `cross-referenced` event from the timeline of an item when GitHub names one repository for the source of the event and another repository for the item.
- The command sends no request for the number of a source of another repository, and such a source is no plan pull request and no delivery pull request of the item.
- The change adds no gate, no cap and no retry, and it does not catch the HTTP 404.
- The change carries a spec delta: the report of a command changes.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-eval-funnel`: one added requirement, "Pull requests of the repository of the item".

## Impact

- Code: `src/devops_cli/roadmap/job_funnel.py`
- Tests: `tests/roadmap/test_job_funnel.py`. The tests of the command in `tests/commands/test_roadmap_eval_funnel.py` do not change: their answers name no repository, and the reader compares such an answer by its number only.
- Documents: none. The section "The item cohort funnel" of `docs/roadmap/job-success.md` holds no sentence about the source of a pull request.

## Feasibility

- The premise holds in the source: `_resolve_pulls_for_refs` sends `GET /repos/{repo.display}/pulls/{pr_num}` and `_read_delivery_timelines` reads `/repos/{repo.display}/issues/{pr_num}/timeline`, where `repo` is the repository of the item. Neither function reads the repository of the source.
- The REST reference of GitHub, "List timeline events for an issue", gives the schema "Timeline Cross Referenced Event". Its `source.issue` is an issue object, and `repository_url` is a required property of an issue object. The property `repository` is optional.
- A live timeline answer of 2026-12-03 agrees. The item that the failed run read holds 11 `cross-referenced` events, and each source holds `repository_url`. The new rule keeps the 6 sources of the repository of the item and removes the 5 sources of other repositories. One of the 5 is pull request 207.
- The issue list of GitHub gives `repository_url` for each item, so the two names come from GitHub and the comparison needs no request.
- The first new test failed on the base with `GitHubNotFoundError: GitHub has nothing at GET /repos/example/app/pulls/207 (HTTP 404)`. The second new test failed on the base because the item held a delivery pull request with the dates of the other pull request 207.

## Existing Tool Considered

`answered_repository` of `src/devops_cli/github/issue_answer.py` reads the repository of an issue answer from `repository_url`, `url` and `html_url`, and `RepoRef` compares two names with no regard to case. The change uses both and adds no library. For an answer that names no repository, the change follows the convention of `answers_request` of the same module. The fake `GitHubApiFake` of `tests/support/fakes/github.py` answers a request with no route as GitHub answers it, with HTTP 404, so the tests need no new double. The change deletes no internal code.
