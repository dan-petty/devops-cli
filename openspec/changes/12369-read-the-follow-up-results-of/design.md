# Design

## Context

See `proposal.md` - Why. The inbox reads through `RoadmapStore`, the protocol at
`src/devops_cli/roadmap/stores/store.py:1702`, which holds no issue search: its two searches are
`search_code` and `search_repositories` (`src/devops_cli/roadmap/stores/store.py:1983-1991`), each
of them one page of one request. `GitHubRoadmapStore` sends its REST reads through the session it
holds, else the process session (`_search_session`, `src/devops_cli/roadmap/stores/github_store.py:2215-2219`),
and that session has `rest("GET", path)`. `GitHubClient.search_issue_bodies`
(`src/devops_cli/github/client.py:983-1002`) already sends the issue search of a phrase in a body,
pages it by number, and refuses an answer that GitHub marks `incomplete_results` or that has more
results than `CONST_GITHUB_SEARCH_MAX_RESULTS` (`_refuse_a_short_search`,
`src/devops_cli/github/client.py:606-616`).

## Goals / Non-Goals

**Goals:**
- The number of requests of the `agent` class does not grow with the count of archived plans.
- One code path builds, pages and refuses the issue search, for the body and for the comments.

**Non-Goals:**
- No change to the `agent` class lines, their order, their text or their count.
- No change to the other searches of the client or of the store.
- No cache of the search between runs.
- No entry in the `--dry-run` request plan (`inbox_requests`,
  `src/devops_cli/roadmap/request_plan.py:1402-1435`): that plan lists no comment listing of the
  `agent` class today either, and adding one needs a new text of the plan in
  `src/devops_cli/lang/`.

## Decisions

- **`RoadmapStore.issues_with_comment_phrase(phrase: str) -> frozenset[int]`.** `read_inbox`
  takes a store and no client (`src/devops_cli/roadmap/inbox.py:770-796`), so the search joins the
  protocol and both of its implementations: `GitHubRoadmapStore` sends it through
  `_search_session()`, and `InMemoryRoadmapStore` answers it from its seeded comments. It reads the
  numbers only, because the inbox compares them with the issue numbers of the due plans.
- **The phrase is the text of the marker, `devops-roadmap-agent-result`.** The inbox passes
  `CONST_ROADMAP_AGENT_RESULT_SEARCH`, a new constant beside `CONST_ROADMAP_AGENT_RESULT_MARKER`
  (`src/devops_cli/config/constants.py:4150`), and confirms the whole
  `<!-- devops-roadmap-agent-result -->` in the comment. The issue's sample query
  `"devops-roadmap-agent-result" in:comments` is the one query a run of this issue proved, and the
  punctuation of the HTML comment is no part of a query that GitHub's issue search reads reliably.
  The confirmation of the whole marker then keeps a prose mention from clearing a line.
- **One paging loop for the issue search.** Move the loop of `search_issue_bodies`
  (`src/devops_cli/github/client.py:994-1001`) into a module-level function of
  `src/devops_cli/github/client.py` that takes a session with `rest("GET", path)` and a field, and
  give `GitHubClient.search_issue_bodies` a keyword `field`, `body` by default. The query then holds
  `in:body` or `in:comments`. The store calls the same function with `field="comments"`; one
  implementation keeps the page-by-number walk and the refusal of an incomplete answer, and a change
  to either reaches both searches. The store does not call `GitHubClient.search_issue_bodies`, since
  its session can be a test's runner session that is no `GitHubSession`.
- **Search once, then read the comments of the candidates.** The search is a text match on the
  comment of an issue, so it can return an issue whose comment only names the marker in a sentence.
  `read_inbox` therefore reads the comments of the returned issues, and omits a due plan only when
  a comment holds the whole `<!-- devops-roadmap-agent-result -->`. An issue that the search did not
  return keeps its line with no comment read, and the search index is some minutes late.
- **No search with no due plan.** `_due_plan_agent_entries` (`src/devops_cli/roadmap/inbox.py:651-676`)
  returns the list before the search, so an archive without a `Pending an agent:` bullet sends no
  request. The Service holds no archive folder, so its round sends none.

## Rejected alternatives

- **A separate `search_issue_comments` method on `GitHubClient`.** `search_issue_bodies`
  (`src/devops_cli/github/client.py:983-1002`) holds the page walk and `_refuse_a_short_search`
  (`:606-616`); a second method copies both and the copy drifts. A field argument gives the same
  query with no copy.
- **Trust the search answer and skip the comment reads of its issues.** One comment that names
  `devops-roadmap-agent-result` in a sentence would clear a due plan bullet whose work is not
  done. The comment read of the 15 issues of the issue's sample is 15 requests, and the read stays
  bounded by the count of due plans.
- **Read the repository comment feed with `comments_since` to find the marker.**
  `GitHubRoadmapStore.comments_since` (`src/devops_cli/roadmap/stores/github_store.py:1826-1832`)
  lists every comment of every issue and pull request of the repository from `since`, one page of
  100 at a time: to find the marker of an issue the last 30 days hold it reads all of the
  repository's comments of that time, which is more pages than the 438 listings it replaces.

## Risks / Trade-offs

- [The search index lags behind a new comment] → A due plan bullet stays in the inbox for a few
  minutes after its result comment. The line clears on the next run, and the inbox reads the state
  of GitHub at its start anyway.
- [A search that GitHub marks incomplete raises and fails the read] → The same behavior as
  `search_issue_bodies`: a short answer never reads as a complete one, and a due bullet that the
  search misses would otherwise show a line for finished work.

## Open Questions

None.
