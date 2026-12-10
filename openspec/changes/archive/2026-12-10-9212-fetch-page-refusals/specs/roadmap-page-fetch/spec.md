## MODIFIED Requirements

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
