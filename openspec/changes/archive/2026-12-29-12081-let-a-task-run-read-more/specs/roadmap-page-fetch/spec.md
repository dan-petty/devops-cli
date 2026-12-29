## MODIFIED Requirements

### Requirement: A run has a limit of fetches
`PageFetch` SHALL take the most fetches of one run as the constructor argument `max_fetches`, with `CONST_ROADMAP_PAGE_FETCH_MAX` (3) as its default, and SHALL let each caller set its own limit. The tool SHALL fetch at most `max_fetches` pages in a run. A fetch that fails SHALL use one. The tool SHALL refuse the next call with a message.

#### Scenario: The fourth call
- **WHEN** the model calls the tool 4 times with URLs that a search returned and `PageFetch` has its default limit
- **THEN** the first 3 calls give page text, the fourth gives the limit message, and 3 requests reach the service

#### Scenario: A caller sets a limit of its own
- **WHEN** `PageFetch` is constructed with `max_fetches=30` and the tool is called with 31 URLs that a search returned
- **THEN** the first 30 calls give page text, the 31st gives the limit message, and 30 requests reach the service

#### Scenario: A failed fetch
- **WHEN** the page answers HTTP 500
- **THEN** the tool answers with the reason as text, the round goes on, and one fetch is used
