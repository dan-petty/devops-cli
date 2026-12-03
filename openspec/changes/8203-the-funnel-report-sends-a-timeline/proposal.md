# Proposal

## Why

`devops roadmap eval funnel` is the end-to-end measure of the roadmap jobs, and its run time grows with the number of issues of the window. `read_repo_funnel_items` sends one REST timeline request for each issue of the window, then reads the pull request list, then sends one more timeline request for each delivery pull request that names an item. The window of #8203 holds 1,354 issues and 1,171 pull requests, and a scratch copy read GitHub for 51 minutes without a report.

## What Changes

- `read_repo_funnel_items` in `src/devops_cli/roadmap/job_funnel.py` reads the items of a window with GraphQL searches of 100 issues that carry their labeled, unlabeled and cross-referenced timeline events in the same answer.
- Each cross-referenced event brings its source pull request with the number, title, head branch, state, draft, creation date and merge date, and with its ready-for-review and convert-to-draft events, so the reader sends no pull request list request and no per-pull-request timeline request.
- A window whose search holds more than 1,000 results is read in date slices of the `updated:` qualifier, and a reference whose `isCrossRepository` is true gives the item no pull request.
- `plan_funnel_github_requests` in `src/devops_cli/roadmap/job_funnel.py` describes the searches that `--dry-run` prints, and the dry-run message and help name GraphQL instead of REST.
- The report keeps its fields and its values for the same data.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-eval-funnel`: the added requirement "Few requests for a window of issues", the added requirement "The same report for the same data", and the modified requirement "Pull requests of the repository of the item".

## Impact

- Code: `src/devops_cli/roadmap/job_funnel.py`, `src/devops_cli/commands/roadmap_eval_funnel.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/roadmap/test_job_funnel.py`, `tests/commands/test_roadmap_eval_funnel.py`.
- Documents: `docs/commands/roadmap.md`, `docs/roadmap/job-success.md`.
- The command reads the same data and prints the same report; only the request form and the dry-run plan change.

## Feasibility

- The premise holds in the source: `read_repo_funnel_items` is defined at `src/devops_cli/roadmap/job_funnel.py:def read_repo_funnel_items`, and its loop `for raw in raw_issues:` at `src/devops_cli/roadmap/job_funnel.py:994` sends the timeline request `f"/repos/{repo.display}/issues/{number}/timeline?per_page={DEFAULT_GH_REST_PER_PAGE}"` at `src/devops_cli/roadmap/job_funnel.py:998`, one for each issue of the window.
- `git grep -n "for raw in raw_issues:" -- src/devops_cli/roadmap/job_funnel.py` printed `src/devops_cli/roadmap/job_funnel.py:994:    for raw in raw_issues:`, and `git grep -n "issues/{number}/timeline" -- src/devops_cli/roadmap/job_funnel.py` printed `src/devops_cli/roadmap/job_funnel.py:998:            f"/repos/{repo.display}/issues/{number}/timeline?per_page={DEFAULT_GH_REST_PER_PAGE}"`.
- The pull request reads are the same shape: `src/devops_cli/roadmap/job_funnel.py:1008` resolves the referenced pull requests and `src/devops_cli/roadmap/job_funnel.py:1009` reads one timeline for each delivery pull request.
- The probe line on the tests holds: These test modules name `read_repo_funnel_items`: `tests/roadmap/test_job_funnel.py`. `git grep -n "read_repo_funnel_items" -- tests/` printed `tests/roadmap/test_job_funnel.py:19:    read_repo_funnel_items,` and five calls of the reader in that module.
- The GraphQL form already exists in the repository: `src/devops_cli/roadmap/pr_verdict.py:154` defines `_SEARCH_QUERY: Final = f"""`, so the funnel follows the form that `src/devops_cli/roadmap/pr_verdict.py` holds.
- This run confirmed each field in the public schema of GitHub, read with `curl` from `https://raw.githubusercontent.com/octokit/graphql-schema/main/schema.graphql`: `CrossReferencedEvent` holds `isCrossRepository: Boolean!` and `source: ReferencedSubject!`, `union ReferencedSubject = Issue | PullRequest`, `Issue.timelineItems` takes `[IssueTimelineItemsItemType!]` with `CROSS_REFERENCED_EVENT`, `LABELED_EVENT` and `UNLABELED_EVENT`, `PullRequest` holds `headRefName: String!`, `isDraft: Boolean!`, `mergedAt: DateTime`, `state: PullRequestState!` and `timelineItems(itemTypes: [PullRequestTimelineItemsItemType!]` with `READY_FOR_REVIEW_EVENT` and `CONVERT_TO_DRAFT_EVENT`, and `SearchResultItemConnection.issueCount` says "Regardless of the total number of matches, a maximum of 1,000 results will be available across all types".
- `git grep -n "CrossReferencedEvent" -- src/ tests/` printed no line, so the reader holds no GraphQL item type yet.
- The run time of the change on GitHub is not checked: this run has no GitHub identity and no Loki, so it ran no funnel. The first checks of the implementation against the real system are `uv run devops roadmap eval funnel --repo dan-petty/devops-cli --since 2026-11-19 --dry-run`, which prints the planned searches and sends no request, then `uv run devops roadmap eval funnel --repo dan-petty/devops-cli --since 2026-11-19 --json`, which prints the report and its run time.
- The issue can be built as written: the search form reads 100 issues in one request, the cross-reference source gives the pull request of each reference, and the report keeps its values.

## Existing Tool Considered

No open, maintained tool or library covers bulk issue timelines: the alternatives check of 2026-12-03 in the issue body ran 10 searches and found none, and the GraphQL reference of GitHub holds the query form that the repository already reads at `src/devops_cli/roadmap/pr_verdict.py:154`. The written cost of the own reader is about 30,000 tokens to build the query, the date slices and the tests, about 8,000 tokens a year to keep and fix it, and about 2 days of elapsed time. The change deletes `_read_issues_since`, `_read_pulls_since`, `_resolve_pulls_for_refs`, `_read_delivery_timelines`, `_needs_pr_timeline`, `_collect_cross_ref_prs`, `_has_head_ref`, `_is_outside_reference` and `_named_repository`, so the reader holds one request form. This change builds its own tool.

## Dependencies

- #8178: the rule that a reference from a pull request of another repository gives the item no pull request is kept in the new read, and its tests stay.
