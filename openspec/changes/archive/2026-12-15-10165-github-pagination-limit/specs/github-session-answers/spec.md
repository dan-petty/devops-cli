## ADDED Requirements

### Requirement: Default GitHub listing page cap supports repositories past 10,000 items
`DEFAULT_GH_MAX_PAGINATED_PAGES` SHALL be at least `500` so `GitHubSession.paginate()` and `GitHubSession.pages()` with default `max_pages` complete full `state=all` listings on repositories with more than 10,000 combined issues and pull requests while still failing closed on cyclic pagination links.

#### Scenario: Default paginate completes a 105-page listing
- **WHEN** `GitHubSession.paginate()` reads a 105-page `rel="next"` chain with default `max_pages`
- **THEN** it returns all 105 pages without raising `GitHubUnreadError`
