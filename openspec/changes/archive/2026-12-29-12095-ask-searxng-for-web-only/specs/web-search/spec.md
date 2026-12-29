# Spec Delta

## MODIFIED Requirements

### Requirement: The SearXNG provider searches with a JSON request
The provider SHALL send `GET <address>/search` with `q`, `format=json`, `language` (the value of `search.language`), `categories=general` and `pageno=1`. It SHALL map each item of `results` that has a `url` to a hit with `url`, `title`, `content` as the snippet, and the provider `searxng`.

#### Scenario: A good reply
- **WHEN** the providers are `searxng` and the service answers with three results
- **THEN** `web_search` returns three hits with the provider `searxng`, and the counter has a point with the backend `searxng` and the result `ok`

#### Scenario: The request
- **WHEN** a search runs for a query with `search.language` set to `de`
- **THEN** one `GET` reaches `/search` with the parameters `q`, `format=json`, `language=de`, `categories=general` and `pageno=1`
