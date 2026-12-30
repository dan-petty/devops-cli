# Spec Delta

## MODIFIED Requirements

### Requirement: The settings name the providers and the language
The section `search` of the settings SHALL have `providers`, a list of `searxng`, `duckduckgo` and `firecrawl` with the default `searxng`, `duckduckgo`, `firecrawl`, `language`, with the default `en`, and `searxng_url`, with no default. An unknown provider name SHALL be a validation error. The variables SHALL be `DEVOPS_CLI_SEARCH_PROVIDERS`, `DEVOPS_CLI_SEARCH_LANGUAGE` and `DEVOPS_CLI_SEARCH_SEARXNG_URL`. The text of `providers` SHALL say that `searxng` is skipped without `search.searxng_url`.

#### Scenario: An unknown provider
- **WHEN** the settings are built with the providers `duckduckgo` and `bing`
- **THEN** the settings raise a validation error that names `providers`

#### Scenario: SearXNG is asked first by default
- **WHEN** `search.searxng_url` is set, `search.providers` is not set, and SearXNG gives hits
- **THEN** the search returns the hits of SearXNG and sends no request to another provider

#### Scenario: The address has no default
- **WHEN** the settings are built with no value for `search.searxng_url`
- **THEN** `search.searxng_url` is not set
