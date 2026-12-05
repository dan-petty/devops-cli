## ADDED Requirements

### Requirement: One shared model conflict step settles remaining stops
The shared rebase helper SHALL run generated-document and lockfile rules first and call the model conflict resolver only for remaining unmerged paths, passing each path, its `base`, `ours`, and `theirs` contents, and the change `plan_scope`, without GitHub credentials in the environment.

#### Scenario: Model receives conflict inputs and resolves rebase
- **WHEN** a test creates a source-file conflict in a temporary repository and runs the agent phase with a fake model
- **THEN** the model receives the conflicted path, `base`, `ours`, and `theirs` contents, and the change `plan_scope`, the environment holds no GitHub token, and `rebase --continue` finishes

#### Scenario: Generated files use rules before the model
- **WHEN** a rebase stops on a generated document and `uv.lock`
- **THEN** the step settles those files with `--ours` and `uv lock` without invoking the conflict model
