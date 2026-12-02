## REMOVED Requirements

### Requirement: The tool is on for a public repository with a Crawl4AI address
**Reason**: The setting `browser.url` replaces `crawl4ai.url`.
**Migration**: Set `browser.url`.

## ADDED Requirements

### Requirement: The tool is on for a public repository with a browser server
A round SHALL give `fetch_page` to refine's investigation and to the alternatives check only when web search is on for the round and `browser.url` is set. The stage planner SHALL NOT have the tool.

#### Scenario: A public repository with a browser server
- **WHEN** the repository is public, a search provider is configured and `browser.url` is set
- **THEN** `fetch_page` is in the tool list of the investigation and of the check

#### Scenario: No browser server or a private repository
- **WHEN** `browser.url` is not set, or the repository is private
- **THEN** `fetch_page` is in no tool list

## MODIFIED Requirements

### Requirement: A run has a limit of fetches
The tool SHALL fetch at most 3 pages in a run. A fetch that fails SHALL use one. The tool SHALL refuse the next call with a message.

#### Scenario: The fourth call
- **WHEN** the model calls the tool 4 times with URLs that a search returned
- **THEN** the first 3 calls give page text, the fourth gives the limit message, and 3 requests reach the service

#### Scenario: A failed fetch
- **WHEN** the page answers HTTP 500
- **THEN** the tool answers with the reason as text, the round goes on, and one fetch is used
