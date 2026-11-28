# Design

## Decisions
- Add `"zsh"`, `"bash"`, and `"sh"` to `_SCENARIO_COMMAND_WORDS` while keeping `len(words) > 1` in `_is_scenario_command` so single-word spans such as `zsh` or `zsh/aliases.zsh` continue to fail validation.
- Keep `docs/TESTING.md` unchanged because it already specifies `a validator command or a live check` without duplicating `_SCENARIO_COMMAND_WORDS`.

## Rejected alternatives
- **Drop the `len(words) > 1` guard in `_is_scenario_command`**: Would allow bare command names or file paths starting with a known word to pass without running a check.
- **Require `git grep` for shell config files**: Contradicts `openspec/config.yaml`, which prohibits tests that merely read file text for config/manifest scenarios.
