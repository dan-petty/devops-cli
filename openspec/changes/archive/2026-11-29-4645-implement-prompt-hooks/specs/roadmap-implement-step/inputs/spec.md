## ADDED Requirements

### Requirement: Implement prompt renders trusted base-commit hook IDs
The implement prompt SHALL render the hook IDs parsed from the trusted `.pre-commit-config.yaml` of the base commit via `step_instructions(hooks, preset=...)`, omit any hook of `HOOK_PROGRAMS` whose binary is absent from `PATH`, and ignore edits to `.pre-commit-config.yaml` in the working checkout. When no hooks apply, the rendered prompt SHALL state that there are no hooks and omit `ruff` and `ast-grep` when no `ruff-mypy` gate applies.

#### Scenario: Trusted hook IDs rendered and missing binaries or checkout edits excluded
- **WHEN** `build_step_inputs` or `step_instructions` renders with a trusted base-commit config holding `ruff-check` while checkout `.pre-commit-config.yaml` differs or a hook in `HOOK_PROGRAMS` lacks its binary
- **THEN** the prompt lists `ruff-check`, omits checkout-only and missing-program hook IDs, and states there are no hooks with neither `ruff` nor `ast-grep` when empty under `NEUTRAL_PRESET`
