# repos-onboard Spec Delta

## ADDED Requirements

### Requirement: Derive missing template answers from an existing repository
When `.copier-answers.yml` is absent on the default branch, `derive_answers` SHALL read `release_type` from the `release-type` key of `release-please-config.json` and `scopes` as a sorted comma-joined string of the repository's `scope/*` labels, returning an empty mapping when neither exists and raising `BaselineUnreadableError` naming `--release-type` when `release-please-config.json` is not valid JSON. Explicit `--release-type` and `--scope` flags passed to `render_answers` MUST override derived values, while unflagged answers MUST keep derived values.

#### Scenario: Existing python repository without answers file
- **WHEN** `.copier-answers.yml` is absent, `release-please-config.json` sets `"release-type": "python"`, and labels include `scope/roadmap` and `scope/cli`
- **THEN** `derive_answers` returns `{"release_type": "python", "scopes": "cli,roadmap"}` and `render_answers` passes those values to Copier when flags are omitted

#### Scenario: Flag overrides derived answer
- **WHEN** `render_answers` receives `derived={"release_type": "python", "scopes": "cli,roadmap"}` and options with `--release-type node`
- **THEN** the returned answers hold `release_type="node"` and keep `scopes="cli,roadmap"`

#### Scenario: New empty repository keeps template defaults
- **WHEN** `derive_answers` receives no config text and no `scope/*` labels
- **THEN** it returns `{}` so Copier keeps its defaults

#### Scenario: Invalid release-please config stops the render
- **WHEN** `derive_answers` receives `{` as `release-please-config.json`
- **THEN** it raises `BaselineUnreadableError` whose message names `--release-type`
