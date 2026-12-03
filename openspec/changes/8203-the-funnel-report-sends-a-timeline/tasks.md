# Tasks

## 1. Read the funnel items of a window with GraphQL searches

Kind: behavior. Reads: `src/devops_cli/roadmap/job_funnel.py`, `src/devops_cli/roadmap/pr_verdict.py`, `tests/roadmap/test_job_funnel.py`. Changes: `src/devops_cli/roadmap/job_funnel.py`, `src/devops_cli/commands/roadmap_eval_funnel.py`, `tests/roadmap/test_job_funnel.py`, `tests/commands/test_roadmap_eval_funnel.py`.

- [ ] 1.1 Update the `read_repo_funnel_items` tests in `tests/roadmap/test_job_funnel.py` and add coverage over a fake GitHub session that answers `POST /graphql` and counts each request: a window of 250 issues takes at most 10 requests, a window whose answer holds more than 1,000 results reads the earlier date slice, a cross-referenced event of another repository or a non-`PullRequest` source gives the item no pull request, and the plan and delivery pull requests of the item keep their dates
  - Verification: `$ uv run devops ci test tests/roadmap/test_job_funnel.py` fails on the base
- [ ] 1.2 In `read_repo_funnel_items` of `src/devops_cli/roadmap/job_funnel.py`, read the window with GraphQL searches of 100 issues that hold the labeled, unlabeled and cross-referenced events and the source pull request of each reference, map GraphQL `Issue` and `PullRequest` states to `open` and `closed`, continue a timeline past one page by node ID, delete `_read_issues_since`, `_read_pulls_since`, `_resolve_pulls_for_refs`, `_read_delivery_timelines`, `_needs_pr_timeline`, `_collect_cross_ref_prs`, `_has_head_ref`, `_is_outside_reference`, `_named_repository` and unused REST imports, and update the docstring of `src/devops_cli/commands/roadmap_eval_funnel.py`
  - Verification: `$ uv run devops ci test tests/roadmap/test_job_funnel.py` passes
- [ ] 1.3 In `tests/commands/test_roadmap_eval_funnel.py`, answer the reads of the funnel with `POST /graphql` and hold the GraphQL quota, and keep each expected report of the JSON and the text test
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_eval_funnel.py` passes

## 2. Print the planned GraphQL search in the dry run

Kind: behavior. Reads: `src/devops_cli/roadmap/job_funnel.py`, `src/devops_cli/dry_run/requests.py`, `tests/roadmap/test_job_funnel.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`, `tests/commands/test_gh_cmd.py`. Changes: `src/devops_cli/roadmap/job_funnel.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, `docs/commands/roadmap.md`, `tests/commands/test_roadmap_eval_funnel.py`.

- [ ] 2.1 Update `test_dry_run_prints_queries_and_sends_no_request` in `tests/commands/test_roadmap_eval_funnel.py` to assert the printed plan names one GraphQL search for each repository and no `/issues/<number>/timeline` request
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_eval_funnel.py` fails on the base
- [ ] 2.2 In `plan_funnel_github_requests` of `src/devops_cli/roadmap/job_funnel.py`, plan the GraphQL search of the window with its page and slice repeat, and change the dry-run message of `src/devops_cli/lang/en/messages.py` and the `--dry-run` help of `src/devops_cli/lang/en/help.py` to name GraphQL
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_eval_funnel.py` passes
- [ ] 2.3 Regenerate `docs/commands/roadmap.md` with the new message and help text, and run `devops docs generate`
  - Verification: `$ uv run devops ci docs` passes

## 3. Say GraphQL searches in the funnel document

Kind: other. Reads: `docs/roadmap/job-success.md`. Changes: `docs/roadmap/job-success.md`.

- [ ] 3.1 Edit the section "The item cohort funnel" of `docs/roadmap/job-success.md` so it says the command reads the items with GraphQL searches and prints the planned searches
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A unit test gives `read_repo_funnel_items` a window of 250 issues. The number of requests does not grow by one for each issue: the reader sends at most 10 requests.
- Group 1: The tests of `tests/roadmap/test_job_funnel.py` and `tests/commands/test_roadmap_eval_funnel.py` keep their expected reports.
- Pending person: {"criterion": "A live run of `devops roadmap eval funnel --repo dan-petty/devops-cli --json` for the last 14 days ends with exit 0 and a report in less than 5 minutes. The pull request gives the run time and the number of requests.", "reason": "the run reads GitHub and Loki with an identity that this plan does not hold, so the delivery pull request records the run time and the number of requests"}

## Workflow follow-up

- Pending a person: run `uv run devops roadmap eval funnel --repo dan-petty/devops-cli --since <14 days before the run> --json` against GitHub and Loki after the merge, and write the run time and the number of requests in the delivery pull request.
- Pending a person: review the diff in tuicr (tuicr -r 3a671b50b048169e6d649df54a1bcf72032328da..HEAD).
