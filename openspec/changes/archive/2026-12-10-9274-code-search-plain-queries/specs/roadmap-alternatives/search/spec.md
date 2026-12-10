## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: The warning of a failed search names its reason
When a search of the reference step fails with a project error, the warning of the step SHALL name the provider, the class of the error and the message of the error. When GitHub refuses a search, the message SHALL hold the HTTP status and each `errors[].message` of the answer, at most 256 characters of reason, also when gidgethub names only the field of an error.

#### Scenario: GitHub refuses a code search with an error of the code custom
- **WHEN** GitHub answers a code search with HTTP 422 and the error `{"field": "q", "code": "custom", "message": "Cannot parse ("}`
- **THEN** the warning is `A search of the reference step of #7 failed at github-code (GitHubOperationError: GitHub refused GET /search/code?q=pydantic_ai (HTTP 422): Validation Failed: 'Cannot parse (').`

#### Scenario: GitHub refuses a code search with an error of the code invalid
- **WHEN** GitHub answers a code search with HTTP 422 and the error `{"field": "q", "code": "invalid", "message": "Cannot parse ("}`
- **THEN** the warning holds `GitHubOperationError`, `HTTP 422` and `Validation Failed for 'q': 'Cannot parse ('`
