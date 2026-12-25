## MODIFIED Requirements

### Requirement: The seven scheduled templates pass the option and reach the store
`WorkflowTemplate/roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-brain`, `roadmap-usage-errors`, `grade-check` and `project-review` (its `due-review` template) SHALL pass `--skip-if-paused` to the roadmap command that a CronWorkflow starts. Each of their pods SHALL carry the label `valkey-client: "true"`, set `DEVOPS_CLI_ROADMAP_STATE_USER` to its ACL user, and read `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from that user's key of Secret `valkey-roadmap-auth`.

#### Scenario: The manifests hold the option, the label, the user and the password
- **WHEN** an agent runs `git grep -L -e '--skip-if-paused' -- k8s/devops/workflowtemplate-roadmap-{resolve,split,docs,brain,usage-errors}.yaml k8s/devops/workflowtemplate-grade-check.yaml k8s/devops/workflowtemplate-project-review.yaml`, the same command with `-e 'valkey-client: "true"'` and with `-e 'DEVOPS_CLI_ROADMAP_STATE_USER'`, then `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** each grep prints no file and each validator command exits 0

## ADDED Requirements

### Requirement: A scheduled template sends the user that its writes need
`DEVOPS_CLI_ROADMAP_STATE_USER` SHALL be `sweep` for `WorkflowTemplate/roadmap-resolve`, `roadmap-split` and `roadmap-docs`, whose jobs write the item read model or take the record lock, `brain` for `roadmap-brain`, and `agent`, which writes no key, for `roadmap-usage-errors`, `grade-check`, `outcome-fit` and `project-review`. A template of `agent` SHALL send `sweep` when its row mode lets it write an item.

#### Scenario: A template whose job writes items sends the user sweep
- **WHEN** an agent runs `git grep -h -A1 -e 'name: DEVOPS_CLI_ROADMAP_STATE_USER' -- k8s/devops/workflowtemplate-roadmap-resolve.yaml k8s/devops/workflowtemplate-roadmap-split.yaml k8s/devops/workflowtemplate-roadmap-docs.yaml` and `uv run devops k8s lint k8s/devops`
- **THEN** each `value:` line of the first command is `value: sweep`, and the second command exits 0

### Requirement: The lint refuses a user that the job of a template cannot use
The kube-linter check `roadmap-state-user` of `.kube-linter.yaml` SHALL fail for a WorkflowTemplate that does not send the user that its job needs, or that sends it with the password of another user.

#### Scenario: A template with a user that may not write fails the lint
- **WHEN** a person sets `DEVOPS_CLI_ROADMAP_STATE_USER` of `k8s/devops/workflowtemplate-roadmap-split.yaml` to `agent`, or sets `roadmap.usage_errors.mode` of `k8s/devops/configmap.yaml` to `on`, and runs `uv run devops k8s lint k8s/devops`
- **THEN** the command exits 1 and names the check `roadmap-state-user` and the WorkflowTemplate
