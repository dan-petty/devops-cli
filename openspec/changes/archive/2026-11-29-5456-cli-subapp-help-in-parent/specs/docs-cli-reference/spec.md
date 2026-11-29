## ADDED Requirements

### Requirement: Every visible command and group shows help in its parent list
`OTelTyper.add_typer` SHALL forward `typer_instance.info.help` when `help` is omitted (`None`), while preserving explicit `help=` overrides, so every visible command and sub-app entry across the `devops` CLI tree renders a non-empty help line in its parent command list and generated CLI reference.

#### Scenario: Implicit sub-app help and full CLI tree walk
- **WHEN** `add_typer` registers a sub-app without an explicit `help` argument, or with an explicit `help` override, and a test walks every visible group and command from the root `devops` app
- **THEN** implicit registrations show the sub-app's help, explicit `help` overrides win, and zero visible command or group entries have empty help text
