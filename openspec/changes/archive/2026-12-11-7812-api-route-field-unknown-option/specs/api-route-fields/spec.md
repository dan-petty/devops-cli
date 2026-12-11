# api-route-fields Specification

## Purpose

How `devops_cli.core.api_fields` maps each covered HTTP API command to its dry-run route method, target path template, query/body/path fields, and published API source, and resolves close-matched route field sentences for unknown options.

## ADDED Requirements

### Requirement: Field table covers each covered API command
`API_FIELDS` in `src/devops_cli/core/api_fields.py` SHALL hold one entry for each command in `COVERED_API_COMMANDS`, with identical command path keys.

#### Scenario: Each covered command has one entry
- **WHEN** `set(API_FIELDS)` is compared with `{" ".join(entry.cli_path) for entry in COVERED_API_COMMANDS}`
- **THEN** the two sets are equal

### Requirement: Each entry matches its dry-run plan routes
Each `API_FIELDS` entry MUST hold each non-session route from its command's dry-run `plan_factory` with matching HTTP method and full `urlsplit(target).path` (treating `{...}` segments as single-segment wildcards).

#### Scenario: Entry routes match planned routes
- **WHEN** each covered command's `plan_factory` runs and `/api/v1/session` requests are dropped
- **THEN** each planned route matches one entry route and each entry route matches one planned route

### Requirement: Path placeholders, method locations, and sources validate
Each `{...}` placeholder in a route path MUST equal a `path` field on that route; `GET` routes MUST hold only `query` and `path` fields; `POST` routes MUST hold only `body` and `path` fields; and each route `source` MUST be an `https://` URL or `hand-written`.

#### Scenario: Table invariants hold for every route
- **WHEN** every route of `API_FIELDS` is checked for path placeholders, method/location compatibility, and `source`
- **THEN** all placeholders equal `path` fields, all field locations match the HTTP method, and every `source` is an `https://` URL or `hand-written`

### Requirement: Route field hint formats exact and close matches
`api_field_hint(command_path, typed)` SHALL accept only `command_path` and `typed`, return `None` for non-API commands, prefer exact matches over `difflib.get_close_matches` close matches, and return `The option sets the <query|body> field <name> of the route <METHOD> <path>.` or `The option sets the path parameter <name> of the route <METHOD> <path>.`.

#### Scenario: Query, body, path, and non-API hints
- **WHEN** `api_field_hint` runs for `("prometheus targets list", "--stat")`, `("argo cd applications sync", "--prun")`, `("argo cd applications get", "--nam")`, and `("gh run list", "--brnch")`
- **THEN** the first three return their respective query, body, and path sentences and the fourth returns `None`
