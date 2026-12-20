# Design

## Decisions
- Record the namespace and name of each rendered `Gateway`. Keep `catalog_service` required.

## Rejected alternatives
- Drop the namespace rule: a wrong `catalog_service` would pass.
