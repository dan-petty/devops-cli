# roadmap-maintenance-pause Specification

## Purpose

The maintenance pause of `valkey-roadmap` as a gate over the runs that a schedule starts: the strict read of `roadmap:pause`, the opt-in option of the eight scheduled commands, and the wiring of the seven scheduled WorkflowTemplates to the store.

## Requirements

### Requirement: The scheduled-run pause read fails closed
`read_pause_for_scheduled_run()` SHALL read `roadmap:pause` with `ValkeyCacheTier.get_with_ttl()` and SHALL give the end time of a pause in force, no pause for a missing key (`(None, -2)`) and no pause for an end time that has passed. It SHALL raise `SharedStateUnavailableError` (exit 75) when the process holds no `roadmap.state` tier or the read gives no reply, and the message SHALL name `roadmap.state`.

#### Scenario: A pause in force, a missing key and an ended pause
- **WHEN** a test calls the read with a fake tier that holds `roadmap:pause` at `2026-12-07T12:00:00Z` and a clock at 11:00, then with a fake tier that gives `(None, -2)`, then with a clock at 13:00
- **THEN** the first call gives `2026-12-07T12:00:00Z`, the second gives no pause, and the third gives no pause

#### Scenario: No tier and a failed read
- **WHEN** a test calls the read with no `roadmap.state` tier, and with a fake tier whose `get_with_ttl()` gives `None`
- **THEN** each call raises `SharedStateUnavailableError` with exit status 75, and its message names `roadmap.state`

### Requirement: A scheduled command with --skip-if-paused stops during a pause
Each of `devops roadmap resolve`, `devops roadmap split`, `devops roadmap step docs-audit`, `devops roadmap step pages-health`, `devops roadmap step usage-errors`, `devops roadmap step grade-check`, `devops roadmap brain daily` and `devops roadmap review due` SHALL accept `--skip-if-paused`. With the option and a pause in force, the command SHALL read the pause before any GitHub request or model call, print the pause end time and exit 0.

#### Scenario: A pause in force with the option
- **WHEN** a test runs each of the eight commands with `--skip-if-paused` against a fake `valkey-roadmap` that holds `roadmap:pause` at a future time, with a GitHub fake and a scripted model
- **THEN** each command exits 0, prints that end time, sends 0 GitHub requests and makes 0 model calls

### Requirement: A run without the option keeps its behavior
A command SHALL read no pause and change no behavior when `--skip-if-paused` is absent, also while a pause is in force, so a manual run stays unblocked.

#### Scenario: A pause in force without the option
- **WHEN** a test runs each of the eight commands with no `--skip-if-paused` against a fake tier that holds a future `roadmap:pause`
- **THEN** each command reaches its normal work, prints no pause end time, and exits as it does with no pause

### Requirement: A missing pause key runs the work
A command with `--skip-if-paused` SHALL do its normal work when `roadmap:pause` does not exist, as after its TTL ended or after `devops roadmap resume`.

#### Scenario: The key is absent
- **WHEN** a test runs each of the eight commands with `--skip-if-paused` against a fake tier that gives `(None, -2)` for `roadmap:pause`
- **THEN** each command reaches its normal work and exits as it does with no pause, and none exits 75

### Requirement: A pause store that does not answer exits 75
A command with `--skip-if-paused` SHALL exit 75 with a `SharedStateUnavailableError` whose message names `roadmap.state` when the process holds no `roadmap.state` tier or the read gives no reply, so the engine runs the step again.

#### Scenario: No tier and a failed read
- **WHEN** a test runs each of the eight commands with `--skip-if-paused`, first with no tier and then with a fake tier whose read fails
- **THEN** each command exits 75, and its error names `roadmap.state`

### Requirement: The seven scheduled templates pass the option and reach the store
`WorkflowTemplate/roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-brain`, `roadmap-usage-errors`, `grade-check` and `project-review` (its `due-review` template) SHALL pass `--skip-if-paused` to the roadmap command that a CronWorkflow starts. Each of their pods SHALL carry the label `valkey-client: "true"`, set `DEVOPS_CLI_ROADMAP_STATE_USER` to its ACL user, and read `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from that user's key of Secret `valkey-roadmap-auth`.

#### Scenario: The manifests hold the option, the label, the user and the password
- **WHEN** an agent runs `git grep -L -e '--skip-if-paused' -- k8s/devops/workflowtemplate-roadmap-{resolve,split,docs,brain,usage-errors}.yaml k8s/devops/workflowtemplate-grade-check.yaml k8s/devops/workflowtemplate-project-review.yaml`, the same command with `-e 'valkey-client: "true"'` and with `-e 'DEVOPS_CLI_ROADMAP_STATE_USER'`, then `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** each grep prints no file and each validator command exits 0

### Requirement: The pause help names the option
The help of `devops roadmap pause` SHALL name `--skip-if-paused` as the option that makes a scheduled roadmap run stop while the pause is in force.

#### Scenario: The pause help output
- **WHEN** a test reads `HELP.roadmap.pause` and an agent runs `COLUMNS=200 uv run devops roadmap pause --help | grep -e '--skip-if-paused'`
- **THEN** the string and the output name `--skip-if-paused`

### Requirement: A scheduled run that the change leaves out is named
The change SHALL leave `infra-drift`, `github-settings-drift`, `rag-ingest`, CronJob `roadmap-incident` and CronJob `research-sweep` without the option, and `design.md` SHALL give the reason for each.

#### Scenario: Each exclusion has a reason
- **WHEN** an agent runs `git grep -n -E 'roadmap-incident|research-sweep' -- openspec/changes/8979-make-the-maintenance-pause-skip-scheduled/design.md`
- **THEN** the output holds one line for each of the two runs, and each line gives its reason

### Requirement: Service stage and alternatives submitters pause during maintenance

When `is_service_poll_paused()` returns True, `run_stage_round` (and `_submit`) in `stage_submit.py` and `run_alternatives_round` in `alternatives_submit.py` SHALL submit zero Argo Workflows, claim zero items, and call `api.create_workflow` zero times. When `is_service_poll_paused()` returns False after resume or TTL expiry, both submitters SHALL claim and submit due Workflows normally.

#### Scenario: Pause active stops stage and alternatives Workflow submission
- **WHEN** `is_service_poll_paused()` returns True and `run_stage_round` or `run_alternatives_round` runs with a due item
- **THEN** zero Workflows are created, zero items are claimed, and `api.create_workflow` is called zero times

#### Scenario: Resumed state submits due Workflows normally
- **WHEN** `is_service_poll_paused()` returns False after resume or TTL expiry
- **THEN** `run_stage_round` and `run_alternatives_round` submit due Workflows normally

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

### Requirement: The pause does not stop the sweep and the metrics
The maintenance pause SHALL stop the creation of units in the scheduled sweep and SHALL NOT stop its rows, so a sweep reads the end of a unit and enforces its deadline also during the pause (#7454). The review launcher SHALL create no Job and record no start while `is_service_poll_paused()` is true. `WorkflowTemplate/roadmap-metrics` SHALL pass no `--skip-if-paused`, because the metrics create no unit.

#### Scenario: A row that starts a review Job
- **WHEN** a pull request is due for a review, and the row `watch` runs in a scheduled sweep during the pause
- **THEN** the launcher creates 0 Jobs, and the row does not fail

#### Scenario: The metrics template
- **WHEN** an agent runs `git grep -c -e '--skip-if-paused' -- k8s/devops/workflowtemplate-roadmap-metrics.yaml`
- **THEN** the command prints no count, and `uv run pre-commit run argo-lint --hook-stage manual --all-files` exits 0
