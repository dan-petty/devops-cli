## RENAMED Requirements

- FROM: `### Requirement: The Service plans and builds bug and security items only`
- TO: `### Requirement: The Service plans and builds bug items only`

## MODIFIED Requirements

### Requirement: The Service plans and builds bug items only
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `type=bug` and no other type in `roadmap.stage.filter` and in `roadmap.implement.filter`, with `status=ready` for stage and `status=ready` and `status=planned` for implement.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** both filters name the type `bug` and no other type

### Requirement: The job tasks of the Service template name their windows
Each job task of `k8s/devops/configmap.yaml` that names a DeepSeek model SHALL set `context_window` 256000, except `intake` and `retitle`. The task `stage` SHALL name `anthropic/claude-sonnet-5-6` with `context_window` 200000 and `reasoning_effort` `medium`. Comments in the template SHALL give the reason and the end condition of each departure. The template SHALL NOT name `claude-sonnet-5-5` for any chat slot.

#### Scenario: The window of each job
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` validates `k8s/devops/configmap.yaml` as settings
- **THEN** each DeepSeek job task except `intake` and `retitle` sets `context_window` 256000, `stage` sets 200000, and no `analysis`, `verification`, or `triage` entry exists

#### Scenario: The comment of the trial is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.yaml`
- **THEN** the template validates cleanly without assigning `claude-sonnet-5-5` to any chat slot
