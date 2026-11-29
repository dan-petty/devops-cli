# Design

## Decisions
- **Read hook IDs from `trusted_config` (`hooks`)**: `build_step_inputs` and `step_instructions` read the trusted `.pre-commit-config.yaml` written from the base commit (`trusted_config`), so checkout modifications cannot alter the prompt and `build_step_inputs` measures accurate instruction token counts.
- **Filter `HOOK_PROGRAMS` on missing binaries in both `trusted_config` and `hook_ids`**: Guarantees hooks that the runner image lacks are excluded whether `trusted_config` generated the file or a caller supplies a config path directly.
- **Render `{{hooks}}` and `{{step_checks}}` via Jinja context**: Preserves `load_task_prompt(..., tools=..., hooks=..., step_checks=...)` symmetry and `StrictUndefined` checking while removing `ruff` and `ast-grep` text for hookless neutral repositories.

## Rejected alternatives
- **Read `.pre-commit-config.yaml` directly from the checkout**: Allowed checkout edits by the agent to hide configured hooks.
- **Hardcode hook names in `roadmap_implement_step.md`**: Inaccurate for external or hookless repositories.
