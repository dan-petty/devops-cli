## MODIFIED Requirements

### Requirement: The template keeps the rule titles of AGENTS.md

Rendering the template for devops-cli with `uv run devops ai agents --dry-run` SHALL keep the rule titles of `AGENTS.md`, less the rules that apply only to devops-cli.

#### Scenario: A rule is added only to AGENTS.md
- **WHEN** `AGENTS.md` gets a rule title that the template and the named list do not hold
- **THEN** the rule-title test reports that title

### Requirement: Each step that a command can do goes to an agent with a limit and a review

The section "Agent Steps" of `SECURITY.md` SHALL give each step that a command can do to an agent: a cleanup after a migration, the rotation of a credential whose value no agent sees, a repository setting through `devops tf converge` and a homelab node through `devops infra`. Each step SHALL name its command and a limit, and a second agent SHALL review its result.

#### Scenario: The section names the command of each step and the review
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the section names `devops tf converge`, `devops infra`, `--generate --rotate` and the review of a second agent

### Requirement: The person-only lines route the agent steps

The person-only line of `AGENTS.md` SHALL link the section "Agent Steps" of `SECURITY.md`. The person-only line of the `AGENTS.md` that `devops ai agents` writes SHALL name `devops tf converge`, `devops infra` and the review of a second agent, because that file has no `SECURITY.md` to link.

#### Scenario: Both person-only lines route the agent steps
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` and `uv run devops ai agents --dry-run` run
- **THEN** the person-only line of `AGENTS.md` links the section "Agent Steps"
- **AND** the dry-run output names `devops tf converge`, `devops infra` and the review of a second agent
