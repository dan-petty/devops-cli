## ADDED Requirements

### Requirement: The first page helper reads the limit of its PageFetch
`_first_page` of `ResearchAsk` SHALL read the page-fetch limit of the `PageFetch` instance that it uses, and MUST NOT compare the fetches made with `CONST_ROADMAP_PAGE_FETCH_MAX`. The tries of a lookup SHALL end at the limit of that instance.

#### Scenario: A lookup tries another hit past the third fetch
- **WHEN** `PageFetch` is constructed with `max_fetches=30`, 3 fetches are made, and the page of the first search hit answers with no text
- **THEN** `_first_page` fetches the page of the next hit and returns its text, and the run does not answer with the limit message

#### Scenario: The tries end at the limit of the instance
- **WHEN** `PageFetch` is constructed with `max_fetches=30`, 29 fetches are made, and every search hit fails to give a page
- **THEN** the tries stop at the 30th fetch and the answer is the failure of the last load, not the refusal of the limit
