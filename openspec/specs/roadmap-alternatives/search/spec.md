# roadmap-alternatives/search Specification

## Purpose
The search and reference step of an alternatives check: its providers, its gates, its ranking, its permalinks, and its allowlist.

## Requirements

### Requirement: Only an answered search counts as a search
A search SHALL count as a search of the check only when a search provider answered it, with results or with no result. A search that no provider answered, and a query that the guard refused, SHALL NOT count. Every call of `search_web` SHALL count toward the limit `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES`, whether it was answered or not. The text that the tool answers to the model SHALL not change.

#### Scenario: Every search fails
- **WHEN** no provider answers, and the model searches once and then gives the verdict `none` twice
- **THEN** the item is skipped with the reason that the reply gives a verdict with no answered search, its job record names the class `RefusedReply`, and nothing is written to its body or its comments

#### Scenario: A search fails and a later search is answered
- **WHEN** the first search of a run fails, the model searches again, a provider answers, and the model gives the verdict `none`
- **THEN** the check is written, and it lists the one answered search

#### Scenario: A search that answered with no result
- **WHEN** a provider answers a search with no result and the model gives the verdict `none`
- **THEN** the check is written, and it lists the query with `results: 0`

#### Scenario: Failed searches use the limit
- **WHEN** no provider answers and the model calls `search_web` one time more than the limit
- **THEN** the tool sends one request for each call up to the limit, answers the last call that the limit is reached, and records no search

### Requirement: Rule-only point with its table in the cuts file
The `alternatives.reply_fixable` point SHALL resolve with a rule and MUST read its fixable code table from its cuts file, not from a constant.

#### Scenario: The settings load accepts the point in shadow
- **WHEN** `roadmap.decisions` sets `alternatives.reply_fixable` to `shadow`
- **THEN** the settings load, and the cuts file of the point holds the fixable code table

### Requirement: Shadow mode records the band only
The `alternatives.reply_fixable` decision point SHALL run in mode `shadow` and record the band of its rule with no change to the job behavior: the off-path return follows the `fixable_codes` table of `alternatives_cuts.json`, as in mode `off`, and the band recorded is `review` when the reason code differs from the earlier code and `continue` when it repeats. In mode `on` the rule alone decides.

#### Scenario: Shadow records a band and keeps the 3-day wait
- **WHEN** the mode of `alternatives.reply_fixable` is `shadow` and the run stops with a code that the `fixable_codes` table does not list, such as `schema_broken`
- **THEN** the result line holds the band `continue`, the job makes no second model call and sets the next try 3 days later

#### Scenario: Shadow keeps the off-path return on a repeated fixable code
- **WHEN** `alternatives.reply_fixable` runs in mode `shadow` with `earlier_code` equal to a code of the `fixable_codes` table, and the reply is refused with that code again
- **THEN** the job executes the one return as in mode `off`, records `band` as `continue` when the second reply is also refused, and in mode `on` executes zero returns

#### Scenario: Shadow records the band of a fixable refusal and returns once
- **WHEN** the mode is `shadow`, a reply is refused with a code that the `fixable_codes` table lists, the job record holds no earlier refusal with that code, and the second reply is valid
- **THEN** the result line holds the band `review` and `returns=1`, and the check is written

### Requirement: Rule queries come from the item body
The reference step SHALL build its queries from the code spans, the import lines and the package names of the item body, and SHALL add at most 3 `reference_queries` from the same model reply, a rule query and a query of the model in turn. Each query SHALL be words of letters, digits, `_`, `.`, `/` and `-`, with no word that starts with `-` and no word `AND`, `OR` or `NOT`, and SHALL pass the query guard of the web search before it reaches a provider.

#### Scenario: A body with an import line and a code span
- **WHEN** the body holds `from pydantic_ai import Agent` and the code span `pydantic-ai`, and the fake reply holds 4 `reference_queries`
- **THEN** the store receives 3 code search queries that hold `from pydantic_ai import Agent` and `pydantic-ai`, and the model receives no request after its reply

#### Scenario: A code span that names a search qualifier
- **WHEN** the body holds the code span `repo:example/closed "token"`
- **THEN** the query is `repo example/closed token`

#### Scenario: Code spans with search syntax
- **WHEN** the body holds a PromQL span with `devops_cli_github_requests_total`, the span `git fetch --prune` and the span `devops roadmap pause --until <UTC time>`
- **THEN** no query holds a character of `( ) < > { } [ ] = ! ~ |`, no word of a query starts with `-`, and the queries hold `devops_cli_github_requests_total`, `git fetch prune` and `pause until UTC time`

#### Scenario: A code span with an operator of GitHub search
- **WHEN** the body holds the code span `SELECT id FROM t WHERE a IS NOT NULL`
- **THEN** the query is `SELECT id FROM t WHERE a IS NULL`

#### Scenario: A query of the model with search syntax
- **WHEN** the reply holds the query `rate(x_total{a!="b",c=~"d|e"}[5m]) --until <UTC time>`
- **THEN** the merged query is `rate x_total a b c d e 5m until UTC time`, the form that a code span with the same text gives

#### Scenario: A query that the guard refuses
- **WHEN** the body holds the code spans `mail ops@example.com` and `pydantic-ai`
- **THEN** the step sends the query `pydantic-ai` only, and the counter has a point with the provider `step` and the result `refused`

#### Scenario: A URL that the URL parser refuses
- **WHEN** the body holds the text `https://[cluster-ip]:6443/healthz`
- **THEN** the text names no URL, the step runs, and the check writes the verdict of the item

### Requirement: The step bounds its searches, its fact reads and its time
The step SHALL send at most 3 code searches and 15 fact reads for each item, and SHALL make no generative call of its own. One search SHALL be one request. The step SHALL stop after 120 s, and the check SHALL still write the verdict of the item.

#### Scenario: More queries than the limit
- **WHEN** the rule queries give 5 code searches for one item
- **THEN** the store records 3 code search requests and no fourth

#### Scenario: More candidates than the fact reads
- **WHEN** 3 code searches give 15 repositories that pass each gate
- **THEN** the step sends 15 fact reads in all and keeps 3 permalinks

#### Scenario: A provider that does not answer
- **WHEN** a fake provider holds a request open past the time bound of the step
- **THEN** the step stops with no link, the check writes the verdict, and no error stops the run

#### Scenario: A short page that links a next page
- **WHEN** GitHub answers a code search with one file and a link to a next page
- **THEN** the fake GitHub session records one request for that search

### Requirement: GitHub search is the default provider
The step SHALL search code with `GET /search/code` and repositories with `GET /search/repositories`, through the paced GitHub session, at no more than 10 and 30 requests a minute. The step SHALL use these two GitHub providers only for a private repository.

#### Scenario: The provider list of a public repository
- **WHEN** the step runs on a public repository with no optional server
- **THEN** the fake GitHub session records one `/search/code` request and one `/search/repositories` request and no other request to GitHub, and the provider list holds `github-code` and `github-repository` only

#### Scenario: A private repository
- **WHEN** the provider list is built for a private repository and an optional provider is configured
- **THEN** the provider list holds the 2 GitHub providers, and the optional provider gets no connection

### Requirement: A down optional provider does not stop the check
The step SHALL drop an optional provider whose server refuses the connection at the start of a run, and the check SHALL still write the verdict of the item. An optional MCP toolset SHALL make one connection attempt. An optional provider that fails at a search SHALL leave the run, and its query SHALL go to the GitHub code search inside the 3 code searches.

#### Scenario: The optional server is down at start
- **WHEN** the MCP server of `roadmap.alternatives.references_mcp_url` refuses the connection at the start
- **THEN** the provider list holds the 2 GitHub providers, the check writes the verdict of the item, and the run ends with no error

#### Scenario: The optional server answers
- **WHEN** the search tool of the server gives an answer with two links to files on GitHub
- **THEN** the provider `mcp-code` gives two code hits, each with its repository and its path

#### Scenario: The tool listing answers with an error
- **WHEN** the server answers `tools/list` with an error, or does not answer in the bound of a tool call
- **THEN** the provider raises the unavailable error, and the provider list holds the 2 GitHub providers

#### Scenario: A call of the optional provider fails
- **WHEN** the second query of an item goes to the optional provider and its call fails
- **THEN** the same query goes to the GitHub code search, the item sends no more than 3 code searches, and the next item sends the optional provider no query

### Requirement: The gates drop an unusable hit
The step SHALL keep a hit only when it is a code hit and its repository is public, not archived, not a fork, pushed within 365 days, OSI-licensed, not this repository and not linked already in the item.

#### Scenario: An archived repository
- **WHEN** a code hit names a repository whose `archived` field is true
- **THEN** the step drops the hit and reads no head commit of that repository

#### Scenario: A hit that costs no read
- **WHEN** the code hits name this repository, a repository that the item links, and a Markdown file
- **THEN** the step sends no repository search and no fact read

#### Scenario: A source file with a plain-text media type
- **WHEN** a code hit names the file `src/agent.c`
- **THEN** the hit is a code hit, and the step links it

#### Scenario: A path with a dot segment
- **WHEN** a code hit names the path `src/../agent.py`
- **THEN** the step drops the hit and sends no read for it

### Requirement: The step ranks the candidates
The step SHALL rank the candidates by the sum of the logarithm of their stars, the logarithm of their deps.dev direct dependents, the number of PyPI packages of the SBOM whose source they are, and 1 for the tests they hold.

#### Scenario: Two candidates with the same stars
- **WHEN** two candidates have the same star count and one holds tests
- **THEN** the candidate with tests ranks first

### Requirement: A permalink is verified at the head SHA
The step SHALL render each permalink with `render_permalink` and SHALL keep it only when `repository_file` answered its path at the head SHA of its repository, and SHALL keep at most 3. The line of a link SHALL count line feeds only, as GitHub counts the lines of a file.

#### Scenario: A path that the head SHA does not hold
- **WHEN** the fake store raises `GitHubFileNotFoundError` for the path of a candidate at the head SHA
- **THEN** the step drops that permalink and keeps the other verified ones

#### Scenario: A file with a form feed
- **WHEN** the first line of a file holds a form feed and the second line holds the query
- **THEN** the permalink starts at line 2

### Requirement: The references setting holds off, plan and on
The setting `roadmap.alternatives.references` SHALL hold `off`, `plan` or `on`, and SHALL default to `plan`. Mode `off` SHALL run no step. Mode `plan` SHALL write the verified links to the log and add the counter points only, and SHALL change no issue text and no job record. Mode `on` SHALL write the verified links in the block of the body, and SHALL record them in `alternatives.refs` of the job record. The comment of the check SHALL hold none of the links, because the block holds them (#6193).

#### Scenario: The default setting
- **WHEN** the setting is not set
- **THEN** the loader gives `plan`, and a value outside the three is refused

#### Scenario: A plan run that verifies two permalinks
- **WHEN** the setting is `plan` and the step verifies 2 permalinks
- **THEN** the log holds the 2 permalinks, the counter has 2 points with the result `verified`, and the fake store records no write

#### Scenario: Three verified permalinks
- **WHEN** the setting is `on` and the step verifies 3 permalinks
- **THEN** the block and `alternatives.refs` hold the 3 permalinks of the form `https://github.com/<owner>/<repo>/blob/<sha>/<path>#L<a>-L<b>`, and the comment holds none of them and no line `Reference implementations:`

#### Scenario: A source that the block lists
- **WHEN** a source of the check is listed in the block as a link of official documentation
- **THEN** the folded list of sources in the comment leaves it out

### Requirement: Official documentation comes from the allowlist
The step SHALL accept a documentation hit only when its host is on `CONST_ROADMAP_ALTERNATIVES_REFERENCE_DOC_DOMAINS`, its URL is `https`, and one request of its page through the HTTP entry at the public egress level answers 200. The request SHALL be for the URL as its source gave it, and SHALL follow no redirect. The step SHALL keep at most 3 documentation links, beside the at most 3 permalinks, and SHALL read at most 3 pages for an item.

#### Scenario: A host that is not on the allowlist
- **WHEN** a documentation hit names `example.com` and the allowlist holds `docs.python.org`
- **THEN** the step drops the hit and sends no request to `example.com`

#### Scenario: The page of a directory
- **WHEN** a source of the check is `https://docs.python.org/3/library/` and the host answers that URL with 200
- **THEN** the step requests the URL with its last slash and keeps the link

#### Scenario: More pages than the page reads
- **WHEN** 6 sources of the check are on the allowlist and no page answers
- **THEN** the step reads 3 pages, and the code candidates keep their fact reads

### Requirement: The reference relevance is off by default and changes no link in shadow
The step SHALL register the decision point `brain.reference_relevance` with one Jev question. The point SHALL be `off` by default while the step runs in the `publish` phase, because that container holds no model key. In the `shadow` mode its band SHALL change no rank. The settings SHALL refuse the mode `on` of the point while its cuts hold no fit.

#### Scenario: A review band in shadow
- **WHEN** the fake decision model answers `review` for a candidate in shadow mode
- **THEN** the candidate keeps its fallback rank, and the decision counter has a point with the point `brain.reference_relevance` and the band `review`

#### Scenario: The publish phase with the default modes
- **WHEN** the `publish` phase verifies a permalink and no value of `roadmap.decisions` is set
- **THEN** the phase sends no request to the decision model

### Requirement: The step counts each search by provider and result
The step SHALL add 1 to `devops_cli_brain_references_total` with the provider and the result of each search, and with the provider of each verified link and the result `verified` in mode `plan` or `linked` after the write of mode `on`.

#### Scenario: Two linked references
- **WHEN** the step verifies 2 permalinks of the GitHub code search in mode `on` and the check writes them
- **THEN** the counter has a point with the provider `github-code` and the result `linked`

### Requirement: A prose file with no suffix is no code hit
The gate SHALL drop a hit whose path has no suffix and whose file name `identify` reads as plain text, such as `NEWS`, `README`, `CHANGELOG`, `LICENSE`, `AUTHORS`, `COPYING` and `NOTICE`. A path with no suffix that `identify` does not read as plain text, and each path with a suffix that is no prose suffix, SHALL stay a code hit.

#### Scenario: A NEWS file costs no read
- **WHEN** a code hit names the file `NEWS` or `docs/NEWS`
- **THEN** the step keeps no link and sends no read for it

#### Scenario: A build file and a source file with a prose stem stay code
- **WHEN** a code hit names `Dockerfile`, `Makefile`, `HISTORY`, `configure` or `README.c`
- **THEN** the hit is a code hit and the step links it

### Requirement: The warning of a failed search names its reason
When a search of the reference step fails with a project error, the warning of the step SHALL name the provider, the class of the error and the message of the error. When GitHub refuses a search, the message SHALL hold the HTTP status and each `errors[].message` of the answer, at most 256 characters of reason, also when gidgethub names only the field of an error.

#### Scenario: GitHub refuses a code search with an error of the code custom
- **WHEN** GitHub answers a code search with HTTP 422 and the error `{"field": "q", "code": "custom", "message": "Cannot parse ("}`
- **THEN** the warning is `A search of the reference step of #7 failed at github-code (GitHubOperationError: GitHub refused GET /search/code?q=pydantic_ai (HTTP 422): Validation Failed: 'Cannot parse (').`

#### Scenario: GitHub refuses a code search with an error of the code invalid
- **WHEN** GitHub answers a code search with HTTP 422 and the error `{"field": "q", "code": "invalid", "message": "Cannot parse ("}`
- **THEN** the warning holds `GitHubOperationError`, `HTTP 422` and `Validation Failed for 'q': 'Cannot parse ('`

### Requirement: Reference step filters internal queries, boilerplate hits, and off-need snippets
`rule_queries` SHALL exclude dotted internal config keys, repository-local file paths, private underscore identifiers, and verb-prefixed internal helper names; `hit_gate` SHALL drop test, mock, fixture, template, vendored, and frontend UI/stylesheet paths with `Gate.BOILERPLATE`; `_lines_of` SHALL prefer non-comment, non-import code lines; and `brain.reference_relevance` SHALL receive the matched code `snippet` and drop `review` and `flag` hits when running in mode `on`.

#### Scenario: Boilerplate files are dropped and code lines anchor the permalink and snippet
- **WHEN** GitHub code search returns a test mock file, a `.j2` template, a `.tsx` component, and an implementation `.py` file whose query appears in both an import and a function body
- **THEN** the boilerplate paths are dropped by `Gate.BOILERPLATE`, the `.py` permalink anchors on the function body line rather than the import, and `brain.reference_relevance` receives that matched snippet
