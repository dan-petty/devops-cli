## REMOVED Requirements

### Requirement: ai-rag-ingest-analyze-research-request-plans
**Reason**: The `ai ingest` command group (`docs`, `index-libraries`, `query-library`) is removed (#8437).
**Migration**: Replaced by `ai-rag-analyze-research-request-plans`.

### Requirement: ai-rag-ingest-analyze-research-no-external-request
**Reason**: The `ai ingest library` command is removed (#8437).
**Migration**: Replaced by `ai-rag-analyze-research-no-external-request`.

## ADDED Requirements

### Requirement: ai-rag-analyze-research-request-plans
Twelve external-request commands in `ai analyze`, `ai rag`, and `ai research` SHALL carry the `request-plan` dry-run class, expose `--dry-run`, make zero external requests during a dry run, and print their planned requests.

#### Scenario: Dry run on ai analyze branch
- **WHEN** user executes `devops ai analyze branch --dry-run`
- **THEN** no remote Git or embedding calls are made and planned embedding requests are printed

#### Scenario: Dry run on ai rag query
- **WHEN** user executes `devops ai rag query "database migrations" --dry-run`
- **THEN** no Valkey cache or Qdrant vector database request is sent and planned retrieval requests are printed

#### Scenario: Dry run on ai research model
- **WHEN** user executes `devops ai research model "qwen2.5-coder" --dry-run`
- **THEN** no outbound HTTP request is dispatched and planned model research requests are printed

### Requirement: ai-rag-analyze-research-no-external-request
The four local AI commands (`ai analyze`, `ai rag`, `ai research annotate`, and `ai research forage`) SHALL carry the `no-external-request` dry-run class and execute locally without external network or cluster requests under `devops --dry-run`.

#### Scenario: Dry run on ai analyze group
- **WHEN** user executes `devops --dry-run ai analyze`
- **THEN** the command renders help or local analysis explanation without external requests

#### Scenario: Dry run on ai research annotate
- **WHEN** user executes `devops --dry-run ai research annotate report.md`
- **THEN** the command processes the local markdown file without external requests

## MODIFIED Requirements

### Requirement: mcp-read-only-hint-agrees-with-no-external-request
The `no-external-request` class SHALL name external requests only. An entry of `CONST_MCP_EXPOSURE_TABLE` for a `no-external-request` command SHALL set `readOnlyHint` false when the command writes local state or a file, and true when it writes neither. The ratchet test SHALL name each such command that writes, and SHALL fail on a flag that disagrees.

#### Scenario: mcp tool wraps no-external-request command
- **WHEN** an MCP tool definition in `CONST_MCP_EXPOSURE_TABLE` maps to a command path with `no-external-request`, and the command writes no local state and no file
- **THEN** the third element of the table entry is `True`

#### Scenario: a local writer has a tool that is not read-only
- **WHEN** a test reads the entries of `ai quiesce`, `ai resume`, `ai failover`, `ai gateway failover` and `review export-feedback` in `CONST_MCP_EXPOSURE_TABLE`
- **THEN** the third element of each entry is `False`

#### Scenario: a local writer marked read-only fails
- **WHEN** the ratchet audits a table in which the entry of a `no-external-request` command that writes local state is read-only
- **THEN** the audit reports that command

#### Scenario: a command that writes nothing marked not read-only fails
- **WHEN** the ratchet audits a table in which the entry of a `no-external-request` command outside the set of local writers is not read-only
- **THEN** the audit reports that command

### Requirement: local-ai-tools-no-external-request
The nine local AI inspection commands (`ai`, `ai ast graph`, `ai ast parse`, `ai bundle-models`, `ai config`, `ai diagram`, `ai pack-context`, `ai read`, and `ai repomap`) SHALL carry the `no-external-request` dry-run class. Under `devops --dry-run`, each command SHALL execute locally without external requests.

#### Scenario: Dry run on ai ast parse
- **WHEN** user executes `devops --dry-run ai ast parse <file>`
- **THEN** the command parses AST symbols locally without echo-only preview
