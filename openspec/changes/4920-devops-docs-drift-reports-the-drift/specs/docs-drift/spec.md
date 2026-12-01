## Purpose
Report documentation drift that no pull request check finds, with the drift command of the docs group, its scheduled rules, its offline and dry-run modes and its finding schema.

## ADDED Requirements

### Requirement: Drift command runs the rule set
The drift command of the docs group SHALL run each rule of the docs check and each scheduled rule: closed-item-open, identifier, bare-file-name, copied-constant, adr-stale-reference, kb-review-age, external-url and duplicated-rule, and SHALL send no model call.

#### Scenario: All rules run
- **WHEN** A test runs the drift command on a fixture repository built from the census findings with one planted defect for each rule.
- **THEN** The command reports at least one finding for each planted defect.

### Requirement: Closed item named as open
The command SHALL report a document that names a closed item as open. It SHALL read the listing snapshot first and send no request when the snapshot is present. It SHALL use paced REST only when the snapshot is absent and `--offline` is not set.

#### Scenario: Closed item from snapshot
- **WHEN** A fixture document names issue 550 as open and the listing snapshot marks issue 550 closed.
- **THEN** The command reports a finding at the document line with rule `closed-item-open` and sends no REST request.

#### Scenario: Closed item from REST
- **WHEN** A test runs the command on a fixture with no listing snapshot and a stub REST client that marks issue 550 closed.
- **THEN** The command reports a finding with rule `closed-item-open` and the stub records one paced REST request.

### Requirement: Identifier checked against code index
The command SHALL report an identifier in a code span that the AST and import index of `src/` and `tests/` does not define.

#### Scenario: Unknown identifier
- **WHEN** A fixture document has the code span `FakeValkeyClient` and the fixture index has no such symbol.
- **THEN** The command reports a finding with the file, the line, the token `FakeValkeyClient` and rule `identifier`.

### Requirement: Bare file name
The command SHALL report a bare file name that has no repository path.

#### Scenario: Bare file name found
- **WHEN** A fixture document contains `valkey.md` with no repository path.
- **THEN** The command reports a finding with rule `bare-file-name` and the token `valkey.md`.

### Requirement: Copied constant compared after unit conversion
The command SHALL report a copied `CONST_` or `DEFAULT_` value when the document value differs from the code value after unit conversion, and SHALL report no finding when the values are equal after conversion.

#### Scenario: Copied constant mismatch
- **WHEN** A fixture document states `DEFAULT_SAMPLE_TIMEOUT_SECONDS = 3600.0` and the fixture source sets `DEFAULT_SAMPLE_TIMEOUT_SECONDS` to `1200.0`.
- **THEN** The command reports a finding with rule `copied-constant` and the two values.

#### Scenario: Copied constant with unit conversion
- **WHEN** A fixture document states `DEFAULT_SAMPLE_TIMEOUT_SECONDS = 60` and the fixture source sets it to `60.0` seconds.
- **THEN** The command reports no `copied-constant` finding.

### Requirement: ADR in force names a removed reference
The command SHALL report an ADR in force that names a removed path or command, and SHALL propose a superseding ADR or a status change. It SHALL count a superseded ADR and report no stale-reference finding for it.

#### Scenario: ADR names removed command
- **WHEN** A fixture ADR with status `accepted` names a command that the fixture command index marks removed.
- **THEN** The command reports a finding with rule `adr-stale-reference` and a proposed fix that names a superseding ADR or a status change.

#### Scenario: Superseded ADR gets a count
- **WHEN** A fixture ADR with status `superseded` names the same removed command.
- **THEN** The command reports one count for the ADR and no `adr-stale-reference` finding.

### Requirement: Knowledge base review age
The command SHALL report a knowledge base document whose review age exceeds `docs.kb_review_max_age_days`, with default 180, and SHALL read the DriftManual list for the document.

#### Scenario: Old knowledge base review
- **WHEN** A fixture knowledge base document has a review date older than 180 days, the setting is unset, and the DriftManual list names the document.
- **THEN** The command reports a finding with rule `kb-review-age` and the age in days.

### Requirement: Lychee JSON reader
The command SHALL read lychee JSON output from the file that `--lychee-json` names and SHALL convert each dead external URL into a finding. It SHALL NOT start lychee.

#### Scenario: Lychee dead URL
- **WHEN** A test feeds lychee JSON with one error for `https://example.invalid/dead`.
- **THEN** The command reports one finding with rule `external-url` and the URL.

### Requirement: Duplicated rules
The command SHALL report duplicated rules from the similarity of stored vectors of chunks of two standards documents in the existing RAG docs collection, with 0 model calls.

#### Scenario: Duplicated coverage rule
- **WHEN** A Qdrant stub returns two similar chunks from `CONTRIBUTING.md` and `docs/TESTING.md` in the RAG docs collection.
- **THEN** The command reports a finding with rule `duplicated-rule` and makes no model call.

### Requirement: Offline mode sends no network request
The command SHALL skip the duplicated-rule rule and the REST fallback of the closed-item rule in `--offline` mode, and SHALL print a message that names each skipped rule.

#### Scenario: Offline skips Qdrant
- **WHEN** A test runs the drift command with `--offline` and a Qdrant stub.
- **THEN** The command sends no Qdrant request and prints a message that names the rule `duplicated-rule`.

### Requirement: Dry run sends no request
The command SHALL have the dry-run class `request-plan`. In `--dry-run` mode it SHALL send 0 requests and SHALL print the requests that a real run would send.

#### Scenario: Dry run sends no request
- **WHEN** A test runs the drift command with `--dry-run` and a request counter on the REST and Qdrant clients.
- **THEN** The counter records 0 requests, and the output names the planned request to GitHub and the planned request to Qdrant.

### Requirement: JSON finding schema
The command SHALL write each finding with file, line, token, rule, class, area, evidence and proposed fix in `--format json`.

#### Scenario: JSON finding schema
- **WHEN** A test runs the drift command with `--format json` on a fixture with one defect.
- **THEN** Each finding object in the JSON output has the eight keys.

### Requirement: Rule filter
The command SHALL run only the named rule when `--rule <name>` is given.

#### Scenario: Rule filter
- **WHEN** A test runs the drift command with `--rule bare-file-name` on a fixture with a bare file name and a closed item.
- **THEN** The command reports the bare file name finding and no closed item finding.

### Requirement: Content census routine
The routine task document SHALL hold a content census routine that names the drift command of the docs group, so agents run it before the brain runs exist.

#### Scenario: Routine present
- **WHEN** The command `uv run devops ci docs` runs after the routine is added.
- **THEN** The command exits 0 and the routine task document holds a content census section that names the drift command.

### Requirement: Offline run time
On `main`, the drift command with `--offline` SHALL finish in under 60 s on the devcontainer.

#### Scenario: Offline run time
- **WHEN** A person runs the drift command with `--offline` on the devcontainer at `main`, as the process of the last group says.
- **THEN** The elapsed time is under 60 s.
