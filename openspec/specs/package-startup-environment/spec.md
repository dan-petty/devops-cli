# package-startup-environment Specification

## Purpose

The environment that the `devops_cli` package sets in its own process before a command runs, and what each value keeps of what the caller set.

## Requirements

### Requirement: The package initializer keeps the pydantic plugin list that it finds

The `devops_cli` package initializer SHALL set `PYDANTIC_DISABLE_PLUGINS` to `logfire-plugin` when the variable is absent, SHALL keep an existing value of `__all__`, `1` or `true` as it is, and SHALL append `,logfire-plugin` only when the value names no `logfire-plugin`. `devops_cli.entry` SHALL NOT set the variable.

#### Scenario: The plugin list merge keeps each value

- **WHEN** a test reloads `devops_cli` with `PYDANTIC_DISABLE_PLUGINS` set to `1`, to `true`, to `__all__`, to `other`, to `other,logfire-plugin` and to no value
- **THEN** the value stays `1`, `true` and `__all__` in those three cases, becomes `other,logfire-plugin` for `other`, stays `other,logfire-plugin` where it already names the plugin, and becomes `logfire-plugin` where it was absent
