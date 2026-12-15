# github-session-answers Specification

## Purpose
The answers that the GitHub session stores for its next conditional GET, and the bound on their size in bytes, so the memory of a long-running process that shares one session does not grow with the answers it read.

## Requirements

### Requirement: Session answers are bounded by bytes
The GitHub session SHALL keep its stored GET answers within `DEFAULT_GH_SESSION_ETAG_CACHE_BYTES` bytes and `DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` answers. When a new answer passes a bound, the answers read longest ago SHALL be dropped.

#### Scenario: The stored answers pass the byte budget
- **WHEN** the session reads eight answers of 300 KiB, with the byte budget at 1 MiB
- **THEN** the stored answers hold at most 1 MiB in total, and the next GET of the first URL carries no `If-None-Match`
- **AND** the next GET of the last URL carries the ETag of its answer.

#### Scenario: The heap after many rounds
- **WHEN** a no-model row round runs 50 times and each round reads one answer of a new URL
- **THEN** the heap after round 50 holds at most the slack of the rest of the process more than the heap after round 10.

### Requirement: An oversized answer is not stored
The session MUST return an answer that is larger than the whole byte budget, and MUST NOT store it.

#### Scenario: One answer is larger than the budget
- **WHEN** a GET returns an answer of 512 KiB, with the byte budget at 256 KiB
- **THEN** the call returns the whole answer with no error, and the next GET of that URL carries no `If-None-Match`.

### Requirement: Only a full last page is not stored
The GitHub session SHALL drop a stored page that links no next page only when it holds at least the `per_page` items of its URL, or 30 when the URL sets none. It SHALL keep a shorter page and send the next GET of its URL with `If-None-Match`.

#### Scenario: A short last page answers 304
- **WHEN** a listing of 3 items with `per_page=100` is read twice
- **THEN** the second read sends `If-None-Match` and returns the 3 stored items on the 304

#### Scenario: A full last page is read in full
- **WHEN** a listing of 2 items with `per_page=2` and no next link is read twice
- **THEN** the second read sends no `If-None-Match`

### Requirement: Default GitHub listing page cap supports repositories past 10,000 items
`DEFAULT_GH_MAX_PAGINATED_PAGES` SHALL be at least `500` so `GitHubSession.paginate()` and `GitHubSession.pages()` with default `max_pages` complete full `state=all` listings on repositories with more than 10,000 combined issues and pull requests while still failing closed on cyclic pagination links.

#### Scenario: Default paginate completes a 105-page listing
- **WHEN** `GitHubSession.paginate()` reads a 105-page `rel="next"` chain with default `max_pages`
- **THEN** it returns all 105 pages without raising `GitHubUnreadError`
