# Spec Delta

## MODIFIED Requirements

### Requirement: Dry run
The command SHALL print each call that it would make and MUST make no request and start no process with `--dry-run`.

#### Scenario: Dry run lists the calls
- **WHEN** a person runs `devops k8s searxng-check --dry-run` with the process and HTTP fakes installed
- **THEN** the output lists the port-forward, a line for each of the four search rows, the `kubectl run` of the throwaway pods and the connects, and the process fake and the HTTP fake record no call.

## REMOVED Requirements

### Requirement: Search rows
**Reason**: The provider asks for one category, so the rows `json-it` and `json-science` go away (#12095).
**Migration**: None. The requirement "Four search rows" replaces it.

### Requirement: Kept categories
**Reason**: The provider asks for one category (#12095).
**Migration**: None. The requirement "Category of the provider" replaces it.

## ADDED Requirements

### Requirement: Four search rows
The command SHALL send one `GET /search` request with `format=json` for each of the rows `json-general`, `bang-off-engine`, `bang-external` and `unused-category`, and SHALL send every request through the local forward and with no credential. The category of the row `json-general` MUST be `DEFAULT_SEARXNG_CATEGORY`.

#### Scenario: Four requests
- **WHEN** the command runs against a service that answers each row as the pinned image does
- **THEN** the HTTP fake records four requests to `/search`, all to the local forward, all with `format=json`, none with an `Authorization` header, and the command exits 0.

### Requirement: Category of the provider
The command MUST fail the row `json-general` when its reply has no hit, and the output MUST name the category. The command MUST also fail that row when no hit of its reply comes from an engine outside `wikipedia` and `wikidata`, and the output MUST name both engines.

#### Scenario: The general category has no hit
- **WHEN** the service returns no hit for the category `general`
- **THEN** the command exits 1 and the output names `general`.

#### Scenario: The general category has only an article
- **WHEN** the reply of the row `json-general` holds one hit, whose engine is `wikipedia`
- **THEN** the command exits 1 and the output names `wikipedia` and `wikidata`.

#### Scenario: The general category has a web hit
- **WHEN** the reply of the row `json-general` holds a hit whose engine is `wikipedia` and a hit whose engine is `duckduckgo`
- **THEN** the row passes.
