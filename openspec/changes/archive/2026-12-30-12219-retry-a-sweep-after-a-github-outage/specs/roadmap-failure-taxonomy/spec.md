## ADDED Requirements

### Requirement: An outage of GitHub is a network failure
`failure_class_of` SHALL give `network` for a `GitHubUnreadError` whose `is_outage` is true, also when `CLASS_BY_EXCEPTION` gives its parent another class. A GitHub answer of HTTP 5xx, and a request that gets no answer, SHALL set `is_outage` after the retries. An answer that a new try cannot change, such as a listing past its page cap, SHALL NOT set it. `network` SHALL be in `INFRA_CLASSES`, and the `split` row SHALL count it as no size cause.

#### Scenario: A read that GitHub answers with 503
- **WHEN** GitHub answers a read with HTTP 503 after each retry, in the session or in `gh`
- **THEN** the class is `network`, and 4 such rounds in a row suspend no row

#### Scenario: A listing past its page cap
- **WHEN** a listing still has a next page after its page cap
- **THEN** the class is `ci_infra`, and the rounds count toward the suspension of the row
