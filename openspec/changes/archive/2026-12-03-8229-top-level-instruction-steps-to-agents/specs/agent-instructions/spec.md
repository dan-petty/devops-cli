## MODIFIED Requirements

### Requirement: AGENTS.md keeps the safety rules inline

`AGENTS.md` SHALL keep each safety rule inline: never commit or push to `main`, never `--no-verify`, never lower a threshold, never run bare `gh`, only a person merges, sees a secret value, works on hardware and releases, and the whole private-data rule with its placeholders.

#### Scenario: A safety rule leaves AGENTS.md
- **WHEN** `git grep -n -e "Never commit or push to" -e "Never use" -e "Never lower a threshold" -e "Never run bare" -e "Only a person" -e "Never commit a secret" -- AGENTS.md` runs
- **THEN** the output holds each of the six texts

### Requirement: Agent instructions allow routine label, milestone, duplicate, and evaluation-verdict tasks
`AGENTS.md` and the routed instructions SHALL limit person-only constraints to merging pull requests (with Renovate exceptions), seeing a secret value, work on hardware, lowering security or quality thresholds, release steps and edits of `config.yaml`, and SHALL NOT reserve managing issue or pull request labels, planning milestones, closing duplicates, or running evaluation verdicts via `devops review verify` solely for a person.

#### Scenario: Retired person-only phrases stay out of AGENTS.md and routed guides
- **WHEN** the agent instruction invariant check inspects `AGENTS.md`, `CONTRIBUTING.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, `docs/SELF_IMPROVEMENT.md`, and the knowledge base task guides
- **THEN** none of them contain the retired person-only prohibitions on recording evaluation verdicts, managing issue or pull request labels, or planning milestones

## ADDED Requirements

### Requirement: Each step that a command can do goes to an agent with a limit and a review

The section "Agent Steps" of `SECURITY.md` SHALL give each step that a command can do to an agent: a cleanup after a migration, the rotation of a credential whose value no agent sees, a repository setting through `devops tf converge` and a homelab node through `devops infra`. Each step SHALL name its command and a limit, and a second agent SHALL review its result.

#### Scenario: The section names the command of each step and the review
- **WHEN** `tests/invariants/test_agents_md.py` reads the section "Agent Steps" of `SECURITY.md`
- **THEN** the section names `devops tf converge`, `devops infra`, `--generate --rotate` and the review of a second agent

### Requirement: The person-only lines route the agent steps

The person-only line of `AGENTS.md` SHALL link the section "Agent Steps" of `SECURITY.md`. The person-only line of the `AGENTS.md` that `devops ai agents` writes SHALL name `devops tf converge`, `devops infra` and the review of a second agent, because that file has no `SECURITY.md` to link.

#### Scenario: Both person-only lines route the agent steps
- **WHEN** `tests/invariants/test_agents_md.py` reads `AGENTS.md` and the `AGENTS.md` that `devops ai agents` writes
- **THEN** the person-only line of `AGENTS.md` links the section "Agent Steps"
- **AND** the person-only line of the written `AGENTS.md` names `devops tf converge`, `devops infra` and the review of a second agent
