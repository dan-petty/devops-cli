## ADDED Requirements

### Requirement: github-settings-drift accepts an optional ref input
WorkflowTemplate `github-settings-drift` and `clone_argv` / `clone_repository` SHALL accept an optional `ref` input and pass `--branch <ref>` to `git clone` when `ref` is non-empty.

#### Scenario: Running with a ref clones that branch
- **WHEN** `clone_argv` or WorkflowTemplate `github-settings-drift` receives a non-empty `ref`
- **THEN** the `git clone` command includes `--branch <ref>`, and when `ref` is omitted or empty no `--branch` flag is passed.
