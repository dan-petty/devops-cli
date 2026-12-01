## MODIFIED Requirements

### Requirement: MCP settings
The settings SHALL define `roadmap.mcp.url` and `roadmap.stage.mcp`, with the switch false by default.

#### Scenario: Default MCP settings
- **WHEN** no configuration sets the MCP URL or the switch
- **THEN** the switch loads as false and the URL loads as unset

## REMOVED Requirements

### Requirement: Eval score
**Reason**: The commands `devops roadmap eval implement` and `eval harbor` are gone (#8040).
**Migration**: None.
