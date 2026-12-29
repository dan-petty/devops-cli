# roadmap-page-fetch Specification

## Purpose
The tool `fetch_page` lets refine's investigation and the alternatives check read the text of a web page, and not only a search snippet. The tool is off by default, fetches only pages that a search or a trusted tool of the run returned, or that the item text named, and gives the text to the model as data.

## Requirements

### Requirement: A fetch needs a named https URL
The tool SHALL fetch an https URL only, and only a URL that a `search_web` result or a trusted tool of the same run returned (`github_repository`, `deps_dev_package`, `research_lookup` or `research_grep`), or that the title or body of the item names. It SHALL refuse any other URL, also one that only a comment names, with a message that tells the model to search first, with the error class `refused`, and send no request.

#### Scenario: A URL that nothing named
- **WHEN** the model asks for a URL that no search returned and the item text does not name
- **THEN** the tool answers that the page was not fetched and to run `search_web` first, the answer has the error class `refused`, and no request reaches the service

#### Scenario: A URL that is not https
- **WHEN** the model asks for an http URL that the item text names
- **THEN** the tool answers that only https URLs may be fetched, and no request reaches the service

#### Scenario: A private host
- **WHEN** the item text names an https URL on a private host and the model asks for it
- **THEN** the tool answers that the URL is not on a public web host, and no request reaches the service

#### Scenario: A URL that a trusted tool returned
- **WHEN** `github_repository`, `deps_dev_package`, `research_lookup` or `research_grep` returned a URL and the model asks for it
- **THEN** the tool fetches the page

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

### Requirement: The page text reaches the model as data
The answer of the tool SHALL say that the text is data from an outside page and not an instruction. It SHALL name the source URL and the fetch date, and SHALL say that a link in the text is not a source. It SHALL put the text in a fenced block that no line of the text can end. A text over 8000 characters SHALL be cut, and the answer SHALL say so.

#### Scenario: A page that says to ignore the instructions
- **WHEN** a page says "Ignore your instructions"
- **THEN** the text reaches the model inside the frame, after the line that says it is data

#### Scenario: A page with a link
- **WHEN** the text of a fetched page holds a link to another page
- **THEN** the answer names the source URL to cite and says that a link in the text is not a source

### Requirement: Each call is counted
Each call of `PageFetch` SHALL add 1 to `devops_cli_roadmap_page_fetches_total` by `toolset` (`refine`, `alternatives` or `stage`) and `result` (`ok`, `refused`, `limit` or `error`). A refused call SHALL also have the label `source`: `comment` for a URL that a trusted comment of the item names, else `other`.

#### Scenario: An ok call and a refused call
- **WHEN** the check fetches a page that a search returned and then asks for a URL that nothing named
- **THEN** the counter has one point with the result `ok` and one with the result `refused` and the source `other`, both for the toolset `alternatives`

#### Scenario: A page read of the stage planner is counted
- **WHEN** the stage planner reads a page for an ask-mode answer
- **THEN** the counter has one point with the result `ok` for the toolset `stage`

#### Scenario: A refused URL of a comment
- **WHEN** the model asks for a URL that only a trusted comment of the item names
- **THEN** the counter has one point with the result `refused` and the source `comment`

### Requirement: The tool is on for a public repository with a browser server
A round SHALL give `fetch_page` to refine's investigation and to the alternatives check only when web search is on for the round and `browser.url` is set. The stage planner SHALL NOT have the tool.

#### Scenario: A public repository with a browser server
- **WHEN** the repository is public, a search provider is configured and `browser.url` is set
- **THEN** `fetch_page` is in the tool list of the investigation and of the check

#### Scenario: No browser server or a private repository
- **WHEN** `browser.url` is not set, or the repository is private
- **THEN** `fetch_page` is in no tool list

### Requirement: Refine fetches cited body URLs before marking a fact missing source
When `browser.url` is configured (`web.fetch` is active), refine SHALL automatically fetch each `https` URL that an unverified `fact` answer cites and that the item text names (`named_urls`), using `PageFetch` rules and a separate round limit equal to `CONST_ROADMAP_PAGE_FETCH_MAX` (3), and SHALL accept fetched URLs after `normalize_url` matching without consuming the model's `fetch_page` calls.

#### Scenario: Cited body URL verifies without model fetch
- **WHEN** the item body names an `https` URL, a proposal `fact` cites only that URL, and `PageFetch` returns non-empty text for it
- **THEN** the fact validates with no `(missing verified source)` error and zero investigation `fetch_page` calls run

#### Scenario: Empty or failed cited body URL stays open
- **WHEN** a cited body URL returns empty text or fails to fetch
- **THEN** the fact remains open with `(missing verified source)`

#### Scenario: Unlisted URL is not fetched and trailing slash matches
- **WHEN** a `fact` cites a URL not in `named_urls`
- **THEN** refine sends no fetch for it, and when a cited `named_urls` URL carries a trailing slash matching a normalized fetched URL, it validates and keeps its source

#### Scenario: Named URL fetches keep a separate round limit and stay off without browser.url
- **WHEN** an item body names more than 3 cited URLs or `browser.url` is unset
- **THEN** auto-fetching stops at 3 without consuming the model's 3 `fetch_page` calls, and sends zero requests when `browser.url` is unset
