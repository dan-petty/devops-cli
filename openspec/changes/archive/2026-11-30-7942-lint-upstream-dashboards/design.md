# Design

## Decisions

- Two marks name an upstream copy: `gnetId`, which Grafana keeps in a download from grafana.com, and the tag `upstream` for a copy from another source.
- Only the design checks are skipped. A query, layout, identity or datasource defect breaks a panel, whoever wrote it.

## Rejected alternatives

- A command option that lists the copies: each caller must keep the list correct.
- Restyle the copies: owner decision 7 of #4735 keeps them as published, and each upstream update loses the edits.
- `gnetId` alone: a copy from a git repository states none, and an invented id is false data.
