# roadmap-ask-tools Specification

## Purpose
The ask-mode tools of the roadmap jobs: the research index of fetched page text keyed by the question, the freshness rule of expiry and hash, the store-first lookup, the query refusal, the grep over the stored text, the per-run call limit and the measure of the candidate.

## Requirements

### Requirement: A fresh answer makes no web call
`research_lookup` SHALL read live pages from the Qdrant research collection `devops_research` through `ResearchStore`, answer from a fresh stored page whose expiry is in the future, and MUST make no web request.

#### Scenario: A fresh record answers the lookup
- **WHEN** `ResearchStore` holds a live page for the question
- **THEN** `research_lookup` returns the stored text and its source URL and the run makes zero `web_search` calls

### Requirement: An expired answer refreshes once
`research_lookup` MUST make one `web_search` call and one page fetch, and store the fetched page through `ResearchStore.upsert`, when no live page matches or the stored page is expired.

#### Scenario: An expired record causes one web call
- **WHEN** `ResearchStore` holds a page for the question with an expiry in the past
- **THEN** the run makes one `web_search` call and one page fetch, and `ResearchStore` holds one point for the fetched `source_url` with the new `fetch_date` and `expiry`

### Requirement: A query is refused before any request
The ask-mode tools MUST refuse a query that holds a secret pattern, a private address or an e-mail address before any request leaves the process.

#### Scenario: A query with a private address
- **WHEN** the short term of the query holds an RFC 1918 address
- **THEN** `research_lookup` answers with the refusal of the guard of `web_search` and the run sends no HTTP request

### Requirement: The index holds pages, not search results
`ResearchStore` SHALL write the text of the fetched page, the URL of the fetch and the fetch date with the question, the hash and the expiry, and MUST write no field of a search result. `src/` MUST hold no SQLite research index.

#### Scenario: A new answer writes page fields only
- **WHEN** the run fetches a page and stores it through `ResearchStore`
- **THEN** the Qdrant point holds `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, and holds no title, snippet, rank or age

### Requirement: research_grep matches exact text and a pattern
`research_grep` SHALL scroll live stored pages from `ResearchStore`, match an exact term and a Python `re` pattern in memory, and return matching lines as `url:line:content` (capped at 200 chars per line, preserving long URLs, stopping at the tool char cap, skipping expired/injected pages, and returning at most 5 matching pages).

#### Scenario: A regular expression over stored text
- **WHEN** `ResearchStore` holds two live pages and the pattern matches one
- **THEN** `research_grep` returns the matching lines of the one page, each with its URL, and makes no network call

#### Scenario: A page with many matches
- **WHEN** one stored page holds 400 lines that match the term
- **THEN** the answer holds lines of at most 200 characters, ends with the cut notice, stays near 8,000 characters and counts one cut

#### Scenario: A call with no term and no pattern
- **WHEN** `research_grep` runs with an empty term and an empty pattern
- **THEN** the answer is an error and the run keeps its count of research calls

### Requirement: The tools register through the toolset path
The ask-mode tools SHALL register through the toolset path that refine's investigation, the alternatives check and the stage planner already build, and MUST be offered through no other path.

#### Scenario: The refine, alternatives and stage toolsets hold the new tools
- **WHEN** refine's round and the alternatives check build their tools with a page fetch, and the stage planner runs the `extended` toolset
- **THEN** each toolset holds `research_lookup` and `research_grep`, a refine or alternatives run with no page fetch holds neither, and the stage tools answer that the index is off when `browser.url` is unset

### Requirement: The per-run limit is a setting
The ask-mode tools MUST stop after the number of calls that the setting `roadmap.research.max_calls_per_run` names, and the setting SHALL have a default.

#### Scenario: The limit stops a run
- **WHEN** a run makes one more ask-mode call than the setting allows
- **THEN** the tool answers that the limit is reached and makes no further request

### Requirement: The measure reports the hit rate and the cost per question
`measure_research` and `devops research measure` SHALL run the index-first candidate and the web-search baseline over up to 10 `recorded_questions`, and SHALL report the hit rate and the cost per question of each.

#### Scenario: The measure runs on the recorded questions
- **WHEN** `devops research measure --issue 3877` runs with a fake GitHub client, a fake ask tool and a fake web search
- **THEN** the output holds the hit rate and the cost per question of the candidate and of the baseline, and makes no network call

### Requirement: Graceful degradation when the research index is unavailable
When no Qdrant key is available, when Qdrant refuses the token (HTTP 401 or 403), or when `devops_research` does not exist, `research_lookup` SHALL still search and fetch, return the fetched page, store nothing and note that the research index is not available, and `research_grep` SHALL report that the research index is not available without failing the roadmap row.

#### Scenario: Missing key or refused token degrades lookup and grep
- **WHEN** `research_lookup` or `research_grep` runs with no Qdrant key, a refused token, or a missing collection
- **THEN** `research_lookup` returns the fetched page with an unavailability notice and stores no point, and `research_grep` returns an unavailability answer without raising an error

### Requirement: The first page helper reads the limit of its PageFetch
`_first_page` of `ResearchAsk` SHALL read the page-fetch limit of the `PageFetch` instance that it uses, and MUST NOT compare the fetches made with `CONST_ROADMAP_PAGE_FETCH_MAX`. The tries of a lookup SHALL end at the limit of that instance.

#### Scenario: A lookup tries another hit past the third fetch
- **WHEN** `PageFetch` is constructed with `max_fetches=30`, 3 fetches are made, and the page of the first search hit answers with no text
- **THEN** `_first_page` fetches the page of the next hit and returns its text, and the run does not answer with the limit message

#### Scenario: The tries end at the limit of the instance
- **WHEN** `PageFetch` is constructed with `max_fetches=30`, 29 fetches are made, and every search hit fails to give a page
- **THEN** the tries stop at the 30th fetch and the answer is the failure of the last load, not the refusal of the limit
