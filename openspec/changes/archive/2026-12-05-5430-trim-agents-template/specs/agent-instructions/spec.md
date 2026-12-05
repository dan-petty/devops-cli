# agent-instructions Delta Specification

## ADDED Requirements

### Requirement: Rendered AGENTS template fits the character budget
`src/devops_cli/templates/AGENTS.md.j2` SHALL keep all 11 rule titles, omit moved task detail (`Closes #<issue>`, `Conventional Commit`, `openspec archive`, `devops ci fail-to-pass`, `devops pr monitor`, `devops pr ready`, `Copilot`, `superseded`), keep all required person-only exceptions and agent review/retry clauses, and render within `CONST_AGENTS_MD_MAX_CHARS` for devops-cli and an 8-hook worst case.

#### Scenario: Render devops-cli and an 8-hook worst case
- **WHEN** `generate_instruction_content("AGENTS.md", ...)` renders metadata for devops-cli or a project with 8 pre-push hooks, a 300-character description, toolchains, OpenSpec, and all routed documents
- **THEN** both outputs contain at most `CONST_AGENTS_MD_MAX_CHARS` characters, keep rules 1 to 11, and contain none of the removed phrases
