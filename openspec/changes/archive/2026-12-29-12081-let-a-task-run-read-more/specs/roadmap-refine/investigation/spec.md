## ADDED Requirements

### Requirement: The search limit is an argument of InvestigationTools
`InvestigationTools` SHALL take the most web searches of one run as the constructor argument `max_searches`, with `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` (10) as its default, and `search_web` SHALL run at most `max_searches` searches. Refine's investigation SHALL construct `InvestigationTools` with no `max_searches` argument, so it keeps 10 searches.

#### Scenario: The default limit of the investigation
- **WHEN** `InvestigationTools` is constructed with no `max_searches` and the model sends 11 searches
- **THEN** the first 10 searches run and the 11th answers that the search limit for this item is reached

#### Scenario: A caller sets a limit of its own
- **WHEN** `InvestigationTools` is constructed with `max_searches=40` and the model sends 41 searches
- **THEN** the first 40 searches run and the 41st answers that the search limit for this item is reached

#### Scenario: Refine keeps its 10 searches and 3 fetches
- **WHEN** refine runs an investigation with the default settings
- **THEN** its `InvestigationTools` keeps 10 searches and its `PageFetch` keeps 3 page fetches, and the next call of each tool is refused
