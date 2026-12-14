## Why

`devops tf import`, `state`, `show`, and `force-unlock` bypassed `_prepare_tf_stack_run`, allowing an agent caller to mutate OpenTofu state on a `plan`-level `tf/github` stack. Additionally, an agent caller could read sensitive values in plain text via `state pull`, `show -json`, `-show-sensitive`, and unredacted `devops tf output` (`--json`, `--format yaml`, `--raw`, and MCP `tf_output`).

## What Changes

- Route `_run_tf_mirror_verb` and `tf_output` through `_prepare_tf_stack_run`, and build canonical action strings with `tf_guard_action`.
- Enforce an allowlist (`plan`, `show`, `output`, `state:list`, `state:show`) for agent callers on `plan`-level stacks, refusing `import`, `force-unlock`, and all other `state` subcommands before `tofu` starts.
- Refuse `state pull`, `show -json`, and `-show-sensitive` for agent callers on every stack with messages naming the flag/subcommand and `AGENTS.md`.
- Add `src/devops_cli/tf/output.py` to redact sensitive values to `(sensitive value)` for agent callers in `devops tf output` (table, JSON, YAML, and MCP `tf_output`) and refuse `--raw` on sensitive outputs.
- Update `SECURITY.md` and living specs (`tf-passthrough`, `tf-github-agent-guard`).

## Capabilities

### Modified Capabilities
- `tf-passthrough`: Limit the `devops tf show <dir> -json` forwarding scenario to a person caller.
- `tf-github-agent-guard`: Extend agent guard to mirror verbs, sensitive-read refusals, and `devops tf output` redaction.

## Impact

- `src/devops_cli/tf/access.py`
- `src/devops_cli/tf/output.py`
- `src/devops_cli/commands/tf.py`
- `src/devops_cli/lang/en/errors.py`
- `SECURITY.md`
- `tests/tf/test_access.py`, `tests/tf/test_output.py`, `tests/commands/test_tf.py`
