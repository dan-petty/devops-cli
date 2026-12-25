## ADDED Requirements

### Requirement: Split part type label from its title

The split job SHALL file each part through intake with the `type/*` label that `CONST_ROADMAP_COMMIT_TYPE_LABELS` maps the part title type to, so that a `task(...)` part is a task and a `fix(...)` part holds `type/bug`.

#### Scenario: A fix part holds the bug type label

- **WHEN** The split job files a part with the title `fix(cli): do y`
- **THEN** The filed item holds `type/bug` with `status/new`, its priority, value and effort fields, and `Item.is_task` is false

#### Scenario: A task part holds the task type label

- **WHEN** The split job files a part with the title `task(research): read the docs of X`
- **THEN** The filed item holds `type/task` and `Item.is_task` is true
