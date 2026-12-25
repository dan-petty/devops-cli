# Design

## Decisions

### The status decides first, and the message only when there is no status

`_is_retryable_ready_error` asks `names_rate_limit`, then `gh_http_status`. These functions read the format that gh and the GitHub session write (`HTTP <status>`), so a number of another meaning is no status. Each 5xx is temporary, as `_should_retry_attempt` of `src/devops_cli/github/rate_limiter.py` reads it for the same gh.

### The internal error of the GraphQL API stays temporary

GitHub answers `Something went wrong while executing your query` when its GraphQL API fails for a time, and gh writes it with no status ([cli/cli#7735](https://github.com/cli/cli/issues/7735)). Only the word `graphql` gave this error a retry, so the list of phrases names it.

### A request that got no answer stays temporary

Go writes `Post "<url>": <cause>` for a lost or a refused connection, with no status. The URL of the GraphQL API gave these errors a retry through the word `graphql`, so the rule now names their form.

### The key counts only until refine is done

Refine writes `refine.alternatives_asked` in each round with a `covers` check, also in the round that sets the item Ready (`_refine_marks` in `src/devops_cli/roadmap/refine/refine.py`). `_needs_second_look` reads the key of a Ready item, so refine cannot clear it there. The reader decides: the key is a wait while the item is New, which is also the rule of the inbox line (`_alternatives_lines` in `src/devops_cli/roadmap/inbox.py`), and refine did not end with the next step `ready`. An item with no status counts as New, as `phase` reads it.

## Rejected alternatives

- **Clear the key when refine sets the item Ready.** `_needs_second_look` compares the key with the tool of the check. With no key, refine takes a Ready item again in each round.
- **Remove the key from `has_person_cause`.** A New item with the key has an inbox line, and a reply changes the tool in the next round. The issue asks to keep that wait.
- **Read the type of the GraphQL error with `gh api graphql`.** The type is in the JSON of that command, but `gh pr ready` does not print it. A second path for one mutation costs more than one phrase.
- **Name only 502, 503 and 504 as temporary.** A 500 of the GraphQL API was retried before, and `run_gh` reads each 5xx as a failure of GitHub to answer.
