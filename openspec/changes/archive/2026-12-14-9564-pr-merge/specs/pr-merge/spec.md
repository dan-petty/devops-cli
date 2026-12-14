## ADDED Requirements

### Requirement: Policy-guarded pull request merge command
`devops pr merge` (and alias `devops gh pr merge`) SHALL squash-merge a pull request with `gh pr merge <n> --repo <owner/name> --squash --match-head-commit <sha>` (plus `--auto` when passed) only after enforcing the agent repository allowlist (`pr.merge.agent_repositories`, empty by default), matching `--match-head-commit` against the live pull request head, verifying `--review <comment URL>` against the pull request or a closed issue, head commit timestamp, and full head SHA (required for agent callers, verified when given by a person), and requiring `devops pr checks <n>` to pass when `--auto` is not set. `--dry-run` SHALL send no external request and print the planned `gh pr merge` command.

#### Scenario: Agent merge allowed in configured repository
- **WHEN** an agent caller runs `devops pr merge 1 --repo dan-petty/homelab --match-head-commit <sha> --review <comment URL>` with `pr.merge.agent_repositories` containing `dan-petty/homelab`, matching head, valid review evidence, and passing checks
- **THEN** the command runs `gh pr merge 1 --repo dan-petty/homelab --squash --match-head-commit <sha>` and exits 0

#### Scenario: Agent merge refused outside policy
- **WHEN** an agent caller runs `devops pr merge 1 --repo dan-petty/devops-cli --match-head-commit <sha> --review <comment URL>` and `pr.merge.agent_repositories` does not list `dan-petty/devops-cli`
- **THEN** the command exits nonzero, makes 0 `gh` calls, and its message names `pr.merge.agent_repositories`

#### Scenario: Person merge outside agent policy
- **WHEN** a person caller runs `devops pr merge 1 --repo dan-petty/devops-cli --match-head-commit <sha>` with matching head and passing checks and no `--review`
- **THEN** the command runs `gh pr merge` and exits 0

#### Scenario: Refusal on missing or mismatched head, missing or invalid review, or failed checks
- **WHEN** `--match-head-commit` is omitted or differs from the pull request head, or an agent omits `--review`, or `--review` points to another item, predates the head commit, or lacks the full head SHA, or `devops pr checks` fails without `--auto`
- **THEN** the command exits nonzero, makes 0 `gh pr merge` calls, and names the failed condition

#### Scenario: Dry run prints planned merge command without external requests
- **WHEN** a caller runs `devops pr merge 1 --repo dan-petty/homelab --match-head-commit <sha> --dry-run`
- **THEN** the command exits 0, makes 0 external requests, and prints the planned `gh pr merge` command
