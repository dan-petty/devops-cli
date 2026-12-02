## ADDED Requirements

### Requirement: Test form collection skips lock sync
`_form_failure` SHALL pass `--no-sync` (and MUST NOT pass `--frozen`) to `uv run` when invoking `pytest --collect-only -q` so checkouts lacking `uv.lock` do not create an untracked lockfile.

#### Scenario: Collecting test form in a checkout without a lockfile
- **WHEN** `_form_failure` runs against a checkout directory containing no `uv.lock`
- **THEN** the command invokes `uv run --no-sync pytest --collect-only -q -- <path>` without `--frozen` and returns the collected test result
