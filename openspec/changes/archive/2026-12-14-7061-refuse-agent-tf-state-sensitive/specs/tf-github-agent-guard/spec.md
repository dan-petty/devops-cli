## ADDED Requirements

### Requirement: Mirror verbs use the shared agent access guard
`devops tf` SHALL route `import`, `state`, `show`, `force-unlock`, and `output` through `prepare_tf_stack_run`. On a stack with `agent_access: plan`, an agent caller SHALL be limited to `plan`, `show` (without `-json` or `-show-sensitive`), `output` (redacted), `state list`, and `state show`; every other action SHALL exit 1 naming `tf.stacks[].agent_access` without starting `tofu`.

#### Scenario: Agent state rm, import, and force-unlock are refused on a plan stack
- **WHEN** an agent caller runs `devops tf state <dir> rm <addr>`, `devops tf import <dir> <addr> <id>`, or `devops tf force-unlock <dir> <id>` on a `plan`-level `tf/github` stack
- **THEN** each command exits 1 naming `tf.stacks[].agent_access` and starts no `tofu` process

### Requirement: Agent sensitive OpenTofu reads are refused and outputs redacted
On every stack, an agent caller SHALL be refused with a message naming the flag or subcommand and `AGENTS.md` when running `state pull`, `show -json`, `-show-sensitive`, or `output --raw` on a sensitive output, without starting the sensitive `tofu` call. `devops tf output` (and MCP `tf_output`) SHALL replace sensitive values with `(sensitive value)` for agent callers while keeping full values for person callers.

#### Scenario: Agent sensitive reads fail closed and output redacts sensitive values
- **WHEN** an agent caller runs `devops tf show <dir> -json`, `devops tf state <dir> pull`, `devops tf plan <dir> -show-sensitive`, or `devops tf output <dir> --raw <secret>` on an `apply` stack, and runs `devops tf output <dir> --json` on mixed sensitive and plain outputs
- **THEN** the sensitive-read commands exit 1 naming the flag or subcommand and `AGENTS.md` without starting the sensitive `tofu` call, and `devops tf output` replaces the sensitive value with `(sensitive value)`
