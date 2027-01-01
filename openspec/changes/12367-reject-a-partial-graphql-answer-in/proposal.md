# Proposal

## Why

Issue #12367: `_read_open_pulls_graphql` (`src/devops_cli/roadmap/watch_row.py:488`) reads `data.repository.pullRequests` of the GraphQL answer and never looks at `errors`. GitHub sends an answer with both data and errors when a query exceeds a resource limit. The query of the row asks for 100 pull requests with 100 check entries each, so such an answer is a normal answer and not a rare one.

The effect depends on the part that is absent:

- A check entry that is `null` reads as a commit status the App cannot see, so the row leaves it out (`_readable_contexts`, `watch_row.py:381`). A draft with one passed check and one unread check then gets the ready mark.
- A `null` pull request node, commit node, label node, or an answer with `data: null`, stops the round with `'NoneType' object has no attribute 'get'` (`watch_row.py:496`), before it handles one pull request.
- A short node list is handled as the full set of open pull requests, and no log line says that the row saw only a part of it.

The first effect needs the fix of #12359, which already archived. The test reply of the review of #12359 gave the ready mark with a `null` check entry and an error present.

## What Changes

- `_read_open_pulls_graphql` raises `GitHubOperationError` with the text of the error when an answer holds an error that is not the missing permission for commit statuses, and when the answer holds `data: null`. `_process_poll` (`watch_row.py:1857`) already catches `GitHubOperationError` and takes the REST read of the same round with one warning, so the row needs no second fallback path.
- An answer whose only errors are the missing permission for commit statuses stays valid. The guard reads the `type` and the `path` of the error: a field-level error of the commit status zone of this query has the path through `statusCheckRollup`. GitHub sends no such error when it gives a `null` node alone, and every other error takes the REST read.
- The `null` node filter of #12359 stays as it is. This change adds no second filter for `null` nodes.
- The module docstring of `watch_row.py` names the new rule.
- Three tests in `tests/roadmap/test_roadmap_watch_row.py` with a GraphQL fake that answers errors, and a REST fake for the fallback.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the new requirements "A GraphQL error that is not about a commit status uses the REST read", "The missing permission for a commit status keeps the GraphQL read" and "A GraphQL answer with null data uses the REST read".

## Impact

- `src/devops_cli/roadmap/watch_row.py`.
- No command, option or setting changes.
- The App keeps its refusal of the `statuses` permission. The row reads no commit status over REST either (`read_check_runs`, #2865).
- A repository whose GraphQL answer of the row holds any other error now does the REST read of that round. The round then makes one request for each open pull request and one for the check runs of its head, instead of one GraphQL request.

## Feasibility

**Premise verdict:** holds

- The premise is confirmed in the source. `watch_row.py:496` reads `reply.get("data", {}).get("repository", {})` and reads no key `errors`. An answer with `data: null` gives `None.get` there, and the try block of `_process_poll` (`watch_row.py:1865`) catches `GitHubOperationError`, `GitHubRateLimitError`, `RoadmapRunError`, `OSError` and `KeyError`, not `AttributeError`. `_process_poll` already takes the REST read with a warning for each of those errors (`watch_row.py:1872`), so the change reaches an existing path.
- The client's `graphql` method returns the answer object as it came, data and errors together (`src/devops_cli/github/client.py:1355`), and `disable_auto_merge` reads `reply.get("errors")` from it (`client.py:800`). `_read_graph` of the review read refuses an answer with errors (`src/devops_cli/roadmap/steps/review_facts.py:335`).
- The error `type` `RESOURCE_LIMITS_EXCEEDED` and the partial answer are the behaviour that GitHub documents for a query above a resource limit, and an error object of the GraphQL API carries `type`, `path` and `message`.
- The query is the project's own (`_OPEN_ROADMAP_PULLS_QUERY`, `watch_row.py:226`), so the `path` of the one field that the App cannot read, `statusCheckRollup` of the commit node, is fixed and needs no live capture. If GitHub sends no error for a commit status, no error holds that path, so each error takes the REST read, as the issue says it must.
- Fit: one pull request.

## Existing Tool Considered

None. The alternatives check of the issue gives the verdict `none` and names no tool: a general GraphQL client cannot split the commit-status permission error from a partial-answer error, which is the logic of this row. Cost to build and keep: about 2,000 tokens and under 2 hours.

Internal code that this change deletes: none. `_read_open_pulls_graphql` keeps its loop and gains the error check.
