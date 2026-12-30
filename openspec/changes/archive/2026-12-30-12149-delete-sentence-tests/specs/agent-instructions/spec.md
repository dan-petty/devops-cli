# Spec Delta

## ADDED Requirements

### Requirement: An agent does each step that a command can do, with a limit and a review

The section "Agent Steps" of `SECURITY.md` SHALL give each step that a command can do to an agent: a cleanup after a migration, the rotation of a credential whose value no agent sees, a repository setting through `devops tf converge` and a homelab node through `devops infra`. Each step SHALL name its command and a limit, and a second agent SHALL review its result.

#### Scenario: An agent changes a repository setting
- **WHEN** an agent runs `devops tf converge` for a setting of a repository
- **THEN** the first run saves the plan and stops, a second agent compares the plan and records its SHA-256, and the second run applies only the plan with that SHA-256

#### Scenario: The review of a step fails
- **WHEN** a second agent finds that the result of a step does not meet the acceptance criteria of the item
- **THEN** the first agent stops, comments the evidence on the item and tries again at most 1 time

## MODIFIED Requirements

### Requirement: The person-only lines route the agent steps

The person-only line of `AGENTS.md` SHALL link the section "Agent Steps" of `SECURITY.md` and give the limit of 1 retry. The person-only line of the `AGENTS.md` that `devops ai agents` writes SHALL name that section, the review of a second agent in a separate session and the same limit.

#### Scenario: Both person-only lines route the agent steps
- **WHEN** `generate_agents_md(parse_project_metadata(tmp_path))` runs for a project
- **THEN** the person-only line of the result names the section "Agent Steps", the review of a second agent in a separate session and the limit of 1 retry
- **AND** the person-only line of `AGENTS.md` in the repository links that section and gives the same limit

### Requirement: Rendered AGENTS template fits the character budget
`src/devops_cli/templates/AGENTS.md.j2` SHALL keep all required person-only exceptions and agent review/retry clauses, and render within `CONST_AGENTS_MD_MAX_CHARS` for devops-cli and an 8-hook worst case.

#### Scenario: Render devops-cli and an 8-hook worst case
- **WHEN** `generate_instruction_content("AGENTS.md", ...)` renders metadata for devops-cli or a project with 8 pre-push hooks, a 300-character description, toolchains, OpenSpec, and all routed documents
- **THEN** both outputs contain at most `CONST_AGENTS_MD_MAX_CHARS` characters

## REMOVED Requirements

### Requirement: Each step that a command can do goes to an agent with a limit and a review
**Reason**: The scenario gives `docs-check` as the proof that the section holds four names, and `docs-check` does not look for them. The new scenarios state what an agent does.
**Migration**: The requirement "An agent does each step that a command can do, with a limit and a review" holds the behavior that stays.

### Requirement: The project-brain skill names its triggers and its sources
**Reason**: The check looked for fixed phrases in the text of the skill, so only a correct new wording made it fail. No program reads the phrases.
**Migration**: The requirement "The skill copies agree" holds the equal texts, and `tests/invariants/test_skills.py` compares the copies of `project-brain`.
