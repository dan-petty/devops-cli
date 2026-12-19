# Design

## Decisions
- The base URL is a spec field, not a constant, so no host name goes into this repository.
- The field accepts an `https://` URL with no end slash, query or fragment.
- The job override holds a list of two links, because Grafana keeps one `links` property for each column.

## Rejected alternatives
- A fixed base URL in code: it puts a host name in git.
