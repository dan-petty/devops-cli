# Delta Specification: roadmap-refine/review

## REMOVED Requirements

### Requirement: Refine reviews a Ready proposal for an item of a bot
**Reason**: Refine now reviews every Ready proposal regardless of author (bot or person) as well as every `cannot_build` verdict.
**Migration**: Replaced by `Refine reviews every Ready proposal` and `Refine reviews every cannot-build verdict`.

### Requirement: The review of refine runs with no tool
**Reason**: Refine's judge now uses read-only repository search and file-read tools plus the ADR index when invoked with a `Model` client.
**Migration**: Replaced by `The review of refine reads repository facts with tools`.

## ADDED Requirements

### Requirement: Refine reviews every Ready proposal
When the proposal for any New item (bot or person) is ready, refine SHALL send the issue, proposal, and ADR index to `refine_judge` with the model of task `ai.tasks.refine_review` before planning deferred parts. With no open finding, refine SHALL set the item Ready and record `refine.judge` `approved`.

#### Scenario: A Ready item of a person is reviewed
- **WHEN** the proposal for a New item authored by a person is ready and the review finds no open defect
- **THEN** the item is Ready and its job record holds `refine.judge` `approved`

### Requirement: Refine reviews every cannot-build verdict
When a refine reply returns `cannot_build` and passes `unknown_path`, refine SHALL send it to `refine_judge` with `cannot_build` set. If `refine_judge` refuses the verdict, refine SHALL record `refine.judge` `refused`, `refine.failed_check` `judge_refused`, and `refine.judge_findings`, write no comment, and NOT apply `CANNOT_BUILD`.

#### Scenario: A refused cannot-build verdict does not stop the item
- **WHEN** a refine reply returns `cannot_build` with valid paths and `refine_judge` refuses it with an open finding
- **THEN** the item stays New, does not receive `CANNOT_BUILD`, writes no comment, and records `refine.judge` `refused` and `refine.judge_findings`

### Requirement: The review of refine reads repository facts with tools
When `refine_judge` runs with a `Model` client and a repository source, it SHALL pass read-only `search_code` and `read_file` tools, attach the repository's ADR index (`docs/adr/`), and append files read via tool calls to `VerificationInput.files` so open-finding evidence checks accept quotes from those reads.

#### Scenario: Judge run receives search_code and read_file tools and ADR index
- **WHEN** `refine_judge.judge` runs with a `Model` client on a repository with `docs/adr/` entries
- **THEN** the agent exposes `search_code` and `read_file` tools and receives the ADR index alongside the proposal and issue body
