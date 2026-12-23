# Design

## Decisions
Keep the six-user ACL schema and add the six roadmap state key patterns plus `+rename` (after `-@dangerous`) to `user sweep`. The `prepare` and `publish` containers of runner and stage Workflows are trusted Service-code containers that already share the store and write run records; `agent` stays read-only.

## Rejected alternatives
Adding a seventh Valkey user would require a new Secret key, new env wiring, and Secret schema migration across all sweep templates for negligible isolation gain over trusted `prepare`/`publish` containers.
