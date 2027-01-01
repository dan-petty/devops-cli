# Proposal

## Why

`devops roadmap inbox` reads the comments of every issue that an archived plan of the last 30 days holds a `Pending an agent:` bullet for, to find the `<!-- devops-roadmap-agent-result -->` marker (#12369). On 2027-01-01 that is 438 comment listings, 15 of which hold the marker, so the command passes the agent time limit and the step of an alert that names it stops. One GitHub issue search of the marker in comments gives those issues in one request.

## What Changes

- `GitHubClient.search_issue_bodies` takes a search field, `body` (the default) or `comments`, so one helper keeps the paging and the refusal of an incomplete answer for both searches.
- `RoadmapStore` gains `issues_with_comment_phrase(phrase)`: the numbers of the issues of the repository that GitHub's issue search finds with the phrase in a comment, from one paged `in:comments` search. `GitHubRoadmapStore` sends it through the GitHub session and raises `GitHubUnreadError` for an answer that GitHub marks incomplete or that has more results than search returns. The inbox searches `devops-roadmap-agent-result`, the text of the result marker without the punctuation of its HTML comment, as the issue's sample query does.
- The `agent` class of the inbox sends that one search when at least one archived plan of the last 30 days holds a `Pending an agent:` bullet, and reads the comments of an issue only when the search returned that issue. An issue that the search did not return keeps its line with no comment read.
- The requirement "Agent inbox class lists open agent items and due plan bullets" of `openspec/specs/roadmap-inbox/spec.md` and `docs/roadmap/inbox.md` state the comment search.

No new capability, no breaking change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-inbox`: the `agent` class reads the agent result comments with one comment search and reads comments only for the issues that the search returned.

## Impact

- `src/devops_cli/github/client.py`: the search of an issue phrase, with the field `body` or `comments`.
- `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`: the comment-marker search of the store.
- `src/devops_cli/roadmap/inbox.py`: the due plan bullets of the `agent` class.
- `docs/roadmap/inbox.md` and `openspec/specs/roadmap-inbox/spec.md`.
- Tests: `tests/github/test_github_client.py`, a new `tests/roadmap/stores/test_roadmap_github_store_comment_search.py`, `tests/roadmap/test_roadmap_inbox.py`, and the fake `tests/support/fakes/roadmap_store.py`.
- No dependency, no manifest, no workflow.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise is that the `agent` class sends one comment listing for each distinct issue of a due archived plan, so its requests grow with the archive. `_has_agent_result_comment` (`src/devops_cli/roadmap/inbox.py:685-693`) calls `store.comments_on(issue)` once for each number that `_agent_lines` passes at `src/devops_cli/roadmap/inbox.py:709-711`, inside the loop over `_due_plan_agent_entries` (`src/devops_cli/roadmap/inbox.py:651-676`), which reads every folder of `archive_dir` within `CONST_ROADMAP_AGENT_RETENTION_DAYS`. `GitHubRoadmapStore.comments_on` (`src/devops_cli/roadmap/stores/github_store.py:1806-1813`) lists the whole comment endpoint of each issue, so one plan costs at least one request and the count grows with the archive.

The fix reaches the same issues in one request. GitHub's issue search takes the qualifier `in:comments`, and the project already reads that search answer: `GitHubClient.search_issue_bodies` (`src/devops_cli/github/client.py:983-1002`) sends `GET /search/issues?q="<phrase>" in:body is:issue repo:<repo>` page by page, parses it with `_IssueSearchPage` (`src/devops_cli/github/client.py:298-303`) and refuses an incomplete answer with `_refuse_a_short_search` (`src/devops_cli/github/client.py:606-616`). The change sends the same query with `in:comments` and parses the same answer, so it adds no new parse of the output of a tool that the repository does not own and needs no sample source.

The search index can hold a comment some minutes late. After that delay a due plan keeps its line until the next run finds it, which is the state of the inbox before the comment is found today too.

## Existing Tool Considered

The GitHub issue search, `GET /search/issues`, through the GitHub session that the project already holds, covers the need: the issue names that tool, the alternatives check of the issue records verdict `none` (no external tool found), and one request of it replaces 438 comment listings. The change deletes no internal code; it widens one existing search to the comments field and moves the comment-marker read of the inbox to it. The new code is the store method and the loop over the search pages, about 40 lines, and the cost of a library that names a marker in comments on GitHub issues is greater than the cost of this call.
