# Design

## Context

See `proposal.md` - Why. The two settings fields are `str | None` at
`src/devops_cli/config/settings.py:850` (`AITaskOverride.reasoning_effort`) and `:1104`
(`AIConfig.reasoning_effort`). Both models set `validate_assignment=True` (`:838` and `:1067`), so
the field type checks a value at load and on assignment. The bridge reads `ai_cfg.reasoning_effort`
and casts it to `openai.types.shared.ReasoningEffort` in `_send_task_reasoning_effort`
(`src/devops_cli/ai/pydantic_ai_bridge.py:143-156`). The generated configuration pages read the
field description: `_format_settings_field_row` (`src/devops_cli/docs/generator.py:951`) and
`_settings_declarations` (`src/devops_cli/config/env.py:292`).

## Goals / Non-Goals

**Goals:**

- Refuse an unknown reasoning effort at settings load and on assignment, with an error that names
  the key and the accepted levels.
- List the accepted levels in the generated `CONFIGURATION.md` and `ENV_VARS.md`.
- Keep the bridge's send path unchanged.

**Non-Goals:**

- Check which levels a gateway deployment accepts.
- Change the bridge's cast, the reply cache key or the request shape.
- Add a custom validator or a new dependency.

## Decisions

### Decision 1: Mirror the SDK members in a local literal

Add to `src/devops_cli/config/settings.py`:

```python
AIReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
```

Annotate both fields as `AIReasoningEffort | None`. A test in
`tests/config/test_reasoning_effort.py` asserts that `set(get_args(AIReasoningEffort))` equals the
members of `openai.types.shared.ReasoningEffort`
(`set(get_args(get_args(ReasoningEffort)[0]))`). The test fails if the SDK adds or removes a
member, so the local literal cannot drift unnoticed.

`DEFAULT_AI_REASONING_EFFORT` goes (`src/devops_cli/config/defaults.py`): only the global field
read it, and a `str | None` default fails the strict type check of the `Literal` field. The field
keeps the same default, `None`.

Why not import the SDK type at runtime: `import openai` costs 1.18 s in this checkout, and
`devops_cli.config.settings` costs 0.88 s. `settings.py` is imported by every command, so the
import would add 1.18 s to each command. The parity test keeps the SDK as the source of truth
without the startup cost.

### Decision 2: Validate with the field type

Pydantic's `Literal` validation runs at load and on assignment because both models set
`validate_assignment=True`. The error location is the dotted key, and the message lists the
members: `Input should be 'none', 'minimal', 'low', 'medium', 'high', 'xhigh' or 'max'`. The
existing `load_settings` wrapper turns the error into a `ConfigurationError` that names the key, so
no new error code or validator is needed.

### Decision 3: Name the levels in the description of the global field

Change the description of `AIConfig.reasoning_effort` to
`AI reasoning effort level (none, minimal, low, medium, high, xhigh or max)`. The comma-separated
form keeps the Markdown table row valid. `_format_settings_field_row` builds the row without
escaping a `|` (`src/devops_cli/docs/generator.py:951-955`), so a pipe in the description breaks
the `CONFIGURATION.md` row. The task description keeps
`Reasoning effort of this task, in place of ai.reasoning_effort`, because the global row lists the
values and the task field validates against the same type.

Run `uv run devops docs generate` and commit the two generated pages. A test in
`tests/docs/test_docs.py` renders both pages and asserts that each SDK member appears.

### Decision 4: Keep the bridge as it is

`_send_task_reasoning_effort` already casts the setting to `ReasoningEffort` and merges
`openai_reasoning_effort`. After Decision 1 the value is always a member, so the cast stays correct
and needs no change. A new parametrized test sets `ai.tasks.refine.reasoning_effort` to each
member, resolves the `refine` gateway model with `resolve_pydantic_ai_model`, and asserts that
`resolved.settings["openai_reasoning_effort"]` equals the member. This proves that every accepted
level reaches the model.

## Rejected alternatives

- **Import `openai.types.shared.ReasoningEffort` at runtime in `settings.py`.** It is the type that
  the bridge casts to, but `import openai` costs 1.18 s in this checkout, and
  `devops_cli.config.settings` costs 0.88 s. Every command imports the settings, so the direct type
  would add the import to every command. The local literal plus the parity test keeps the same
  members without that cost.
- **Check the value in `_send_task_reasoning_effort`.** The settings would still load `lwo`, and
  the error would show at request time, not at settings load. The issue asks the load to refuse the
  value. `src/devops_cli/ai/pydantic_ai_bridge.py:143-156` runs only when a gateway chat model is
  resolved.
- **Add a Pydantic `field_validator`.** The `Literal` type already checks the value at load and on
  assignment, and its error lists the members. A validator would duplicate the type and add a
  second source of the members.
- **Derive the docs from the field type in the generator.** The Proposed design of the issue says
  that the generator reads the field type. The source shows that both pages read the field
  description (`src/devops_cli/docs/generator.py:951`,
  `src/devops_cli/config/env.py:292`). A generic enum renderer would also change the `theme` fields
  (`src/devops_cli/config/settings.py:3136` and `:3144`) and expand the change. The description is
  the existing channel, and the docs test pins it to the SDK members.

## Risks / Trade-offs

- **The SDK changes its members** -> the parity test fails, and the implementer updates the local
  literal, the description and the docs test in one change.
- **A gateway deployment rejects a member** -> the settings accept the full SDK set, because the
  issue names no gateway that rejects a member. A follow-up narrows the set if a deployment reports
  one.
- **A description with a pipe breaks the Markdown table** -> the description uses commas, and the
  docs test renders both pages.
- **A user has a typo in a config file** -> the next command exits 1 with a `ConfigurationError`
  that names the key and the accepted levels. This is the wanted behavior. No migration is needed
  because the value was already wrong.

## Migration Plan

None. The change is pre-1.0 and refuses a value that never worked. A user with `lwo` or another
unknown value fixes the setting. `devops config set` refuses the value at the same type check.

## Open Questions

None.
