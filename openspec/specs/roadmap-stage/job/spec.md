# roadmap-stage/job Specification

## Purpose
The stage Job of one item: the CronJob template that it comes from, the admission and the network rules of its pod, the command that it runs, its budgets, its exit codes, and the check-in that it writes on the item.

## Requirements

### Requirement: The stage CronJob is the template of a stage Job
The manifests SHALL hold a suspended CronJob `roadmap-stage` in namespace `devops` whose init containers `prepare` and `agent` and container `publish` run the runner image `ghcr.io/dan-petty/devops-cli/runner` with ServiceAccount `devops-cli`, no token and no `envFrom`, with the App key and the cache password only in `prepare` and `publish` and the model key only in `agent`.

#### Scenario: The rendered template
- **WHEN** the gate check renders `k8s/devops` with kustomize.
- **THEN** CronJob `roadmap-stage` names the image `ghcr.io/dan-petty/devops-cli/runner` with no tag, holds the keys `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `DEVOPS_CLI_VALKEY_PASSWORD` in `prepare` and `publish` and `DEVOPS_CLI_AI_API_KEY` in `agent` through `secretKeyRef` and no MCP token, `terminationGracePeriodSeconds: 120`, 250m CPU and 12Gi requested and 1 CPU and 16Gi as limits for `agent`, 250m CPU and 512Mi requested and 1 CPU and 2Gi as limits for `prepare` and `publish`, `activeDeadlineSeconds: 10800`, `backoffLimit: 2`, a `podFailurePolicy` that ignores `DisruptionTarget` and fails the Job on each exit code but 75, the telemetry name `roadmap-stage` and the pod labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-stage`.

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with the kustomize image entry `ghcr.io/dan-petty/devops-cli/runner`, `newTag: latest` and a digest, as Image Updater writes it into Application `devops`.
- **THEN** each container of CronJob `roadmap-stage` names that tag and digest, as each container of CronJob `devops-cli-runner` does.

### Requirement: The admission policy admits a stage Job of the Service with its own rules
The policy `roadmap-service-jobs` SHALL check a Job of the Service whose name starts with `devops-cli-stage-` with the rules of a stage Job, and every other Job with the rules of a runner Job.

#### Scenario: The Job of the template passes
- **WHEN** the policy judges the Job that `build_job` makes from CronJob `roadmap-stage`, with the runner image alone, with a tag, with a digest, or with both.
- **THEN** no rule refuses it.

#### Scenario: A stage Job that breaks one rule
- **WHEN** the stage Job has the Service image, an image that only starts with the name of the runner repository, an `envFrom`, a `secretKeyRef` to a key that the rule does not admit, such as the MCP server key; the rule admits `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`, `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD` and `VALKEY_AGENT_PASSWORD` of Secret `devops-cli`, key `sweep` of Secret `valkey-roadmap-auth` and key `api-key` of Secret `devops-jobs-llm-key`; a `fieldRef` or a `configMapKeyRef`, a token mount, another ServiceAccount, `backoffLimit: 2` with no `podFailurePolicy`, a deadline other than 10800, other args than `roadmap stage --repo <owner/name> --job-item <n> --confirm`, a plain environment name that is not in the template or in `stage_job_env`, a token repository other than the repository of `--repo` or none, other resources, or no component label.
- **THEN** one rule refuses it.

#### Scenario: A runner Job with a rule of a stage Job
- **WHEN** a runner Job has `backoffLimit: 2`, the `podFailurePolicy` of a stage Job, or the component label `roadmap-stage`.
- **THEN** one rule refuses it.

### Requirement: The Service deletes a stage Job and no other Job
The policy `roadmap-service-job-deletes` SHALL admit the `DELETE` of a Job by the Service only when the Job has a name that starts with `devops-cli-stage-` and the label `app.kubernetes.io/component: roadmap-stage`, and the Role `roadmap-service-jobs` SHALL allow `delete` on `jobs` and `get` on CronJob `roadmap-stage`. `ClusterJobs.delete_job` SHALL delete with the propagation `Background` and treat a Job that is gone as deleted.

#### Scenario: The delete of a stage Job and of a runner Job
- **WHEN** the Service deletes a stage Job, and then a runner Job.
- **THEN** the policy admits the first delete and refuses the second.

#### Scenario: A Job that is gone
- **WHEN** `delete_job` names a Job that the API does not hold.
- **THEN** it returns with no error.

### Requirement: The stage Job has a name and labels of its item
`stage_job_name` SHALL give the unit name of the row `stage` for the repository, the item and the plan key, with at most 63 characters, and the same inputs SHALL give the same name. The Job and its pod SHALL carry the component, owner, repository and item labels of ADR 0022.

#### Scenario: The Job of an item
- **WHEN** `build_job` makes the Job of item 42 from the stage template.
- **THEN** each of the containers `prepare`, `agent` and `publish` gets the args with its own `--phase` and `--work /run/roadmap`, the Job and the pod carry the four labels, and the name is the same for the same plan key and differs for another key or item.

### Requirement: The job item keeps every rule of a round
`devops roadmap stage --job-item <n> --confirm --phase <phase> --work <folder>` SHALL select item `n` with every rule of a round: an item with a rejected plan, an item in the wait of its failure class and an item with a recorded split stay out with the reason of a round. The command SHALL need `--job-item`, `--confirm`, `--phase` and `--work`, and SHALL accept `--source` only with the phase `prepare`.

#### Scenario: A held item
- **WHEN** the item has a rejected plan, a recent failure or a recorded split.
- **THEN** the job item leaves it out with the kind of a round.

#### Scenario: A refused option
- **WHEN** a person passes `--job-item` with no `--confirm`, no `--phase` or no `--work`, or passes `--source` with a phase but `prepare`.
- **THEN** the command exits 1 and calls no model.

### Requirement: The stage Job holds its budgets
The entry point SHALL set one model call slot, install a GitHub request budget of `roadmap.stage.github_requests_per_hour` for the process, and plan with a time budget of `roadmap.stage.time_budget_seconds` cut to `roadmap.stage.job_deadline` less 1800 seconds. The settings SHALL refuse a time budget above 9000 or not above `roadmap.mcp.timeout_seconds`.

#### Scenario: The budgets of a run
- **WHEN** a stage Job plans an item with a request budget of 1.
- **THEN** the process has one model call slot, the draft pull request takes the one place of the budget, and the next request waits.

#### Scenario: The time that is left
- **WHEN** the deadline of the Job ends 3000 seconds from now and the setting is 9000.
- **THEN** the time budget is 1200 seconds.

### Requirement: A stage Job that acts as the App plans only with a token for its repository
The entry point SHALL refuse to run, before a clone, a model call or a write, when the process holds the private key of the GitHub App and `service.github_app.token_repository` is not the repository of `--repo` (case-insensitive). A process that does not hold the key SHALL run with the token of its person.

#### Scenario: No token repository or another one
- **WHEN** a stage Job holds the key of the App and its token repository is unset or names another repository.
- **THEN** it raises an error that names the setting, makes no model call and keeps the check-out.

#### Scenario: A person's run
- **WHEN** the process does not hold the key of the App.
- **THEN** the check passes.

### Requirement: The stage Job ends with the exit code of its end and checks in
The entry point SHALL exit 0 for a result, 1 for a failure whose class a retry cannot help or for a refused provider key, 75 for a failure whose class a retry can help or for a SIGTERM before the time budget ends, and 143 for a SIGTERM after it or a budget that ends before a model call. Except for an end that exits 75, it SHALL write `stage.job_result`, clear the check-out and release the claim `owner/service` in one write, only when `stage.job` names the Job of the pod.

#### Scenario: A normal end
- **WHEN** The Job stages its item and the check-out names the Job.
- **THEN** It exits 0, the record holds `stage.job_result` with the result `staged`, and the check-out is clear.

#### Scenario: The check-out of another Job
- **WHEN** The check-out names another Job.
- **THEN** The Job writes no `stage.job_result` and the check-out stays.

#### Scenario: An eviction
- **WHEN** SIGTERM comes before the time budget ends.
- **THEN** The command exits 75 and the check-out stays.

#### Scenario: A kill after a GitHub write
- **WHEN** The Job is killed after the push, after the draft or after the record write, and its pod runs again.
- **THEN** The item ends with one open draft, the full stage record, no intent mark and the check-in of the Job.

#### Scenario: The provider timeout of an attempt
- **WHEN** The model call of the item fails with an `AIClientError` whose HTTP status is 504, and the check-out names the Job of the pod.
- **THEN** The command exits 75, the record keeps `stage.job` with the name of the Job and holds no `stage.job_result`, and the claim `owner/service` stays.

#### Scenario: A plan defect
- **WHEN** The plan of the item ends with the class `plan_defect`.
- **THEN** The command exits 1, the record holds `stage.job_result` with the result `failed`, and the check-out is clear.

#### Scenario: A refused key of the provider
- **WHEN** The model call fails with an error that says the provider refused the key, and the check-out names the Job of the pod.
- **THEN** The command exits 1 and the check-out stays.

### Requirement: A deadline end of a stage Job fails and counts toward the split
A `deadline` end of the Job SHALL record the failure with the class `timeout` and count toward `roadmap.stage.plan_defect_limit` on the body of the item. An item that holds its draft at the check-in SHALL check in as `succeeded`, with no failure.

#### Scenario: The deadline
- **WHEN** SIGTERM comes after the time budget ends.
- **THEN** the command exits 143, the record holds the result `deadline`, the failure class `timeout` and a count of 1 on the body, and the check-out is clear.

### Requirement: A pod that runs again removes the orphan of its own Job
When the check-out of the item names the Job of the pod, the stage SHALL judge the intent mark `stage.pending` of the item at any age, remove its branch and stage the item in the same run. Every other mark SHALL keep the age rule, and a removal or a rejection of a plan SHALL keep the keys of the check-out.

#### Scenario: The pod after an eviction
- **WHEN** the item holds a young mark and a pushed branch of the identity of the session, and the check-out names the Job.
- **THEN** the run removes the branch, stages the item with one draft pull request, and the record holds no `stage.pending`.

#### Scenario: The young mark of another Job
- **WHEN** the check-out names another Job.
- **THEN** the run removes nothing and leaves the item out as held.

### Requirement: The stage Job clones with no blobs
`ensure_checkout` with `blobless` SHALL clone with `--filter=blob:none`, and the default clone SHALL take every blob.

#### Scenario: The two clones
- **WHEN** a blobless checkout and a default checkout clone the repository.
- **THEN** the first clone command holds `--filter=blob:none` and the second does not.

### Requirement: The stage row runs in NO_MODEL_ROWS and plans no item
The row `stage` SHALL run in `NO_MODEL_ROWS` (`DEFAULT_DUE_TABLE`). It SHALL call no model, plan no item and read no model clone: a stage Job plans each item.

#### Scenario: The row makes no model call
- **WHEN** the row runs a round with a Ready item
- **THEN** it reads no model and no model clone, and it creates one stage Job with no owner reference

### Requirement: The Job list is the lock of the stage Jobs
A round SHALL list the stage Jobs of every repository by the component label and take the Jobs of its repository by the owner and repository labels. The selection SHALL leave out each item that a running stage Job or a check-out names. The round SHALL create a Job for each item that the selection takes, up to `roadmap.stage.jobs` (default 1, at least 1) less the stage Jobs that run in the cluster.

#### Scenario: Two items and one running Job
- **WHEN** `roadmap.stage.jobs` is 2, item A has a running stage Job of another body, and item B has none
- **THEN** the round creates one Job, for B, and none for A

#### Scenario: The limit is reached
- **WHEN** `roadmap.stage.jobs` is 1 and a stage Job runs
- **THEN** the round creates no Job

#### Scenario: A stage Job of another repository
- **WHEN** `roadmap.stage.jobs` is 1 and a stage Job of another repository runs
- **THEN** the round creates no Job and recovers nothing

### Requirement: The check-out comes before the create of a stage Job
For each item, the round SHALL write `stage.job`, `stage.job_at` and `stage.job_deadline` with the claim `owner/service` before the create, and SHALL name the Job from the item and the hash of its body. A create that gets 409 SHALL count as the existing Job. A create that fails SHALL take the check-out and the claim back.

#### Scenario: The check-out comes first
- **WHEN** the round creates a Job
- **THEN** the record of the item holds the check-out and the claim `owner/service` at the time of the create

#### Scenario: A second create of the same item and body
- **WHEN** a Job of the same name exists and the list did not show it
- **THEN** the create gets 409, no second Job exists, and the check-out names the Job

#### Scenario: A create that the API refuses
- **WHEN** the API refuses the create
- **THEN** the round fails, and the item holds no check-out and no claim

### Requirement: The cleanup of a stage round comes before any create
The `stage` row of the Service SHALL clean nothing: the cleanup row removes the orphans and the staged branches of closed items, and writes the rejections. The selection of the stage row SHALL read the heads of `origin` as they are, so the App-only branch and `stage.pending` mark of a `Ready` orphan stay, and the Job of that item is created in the same round.

#### Scenario: An old orphan
- **WHEN** a Ready item holds an intent mark of 2 hours and a pushed branch with no pull request
- **THEN** the round keeps the App-only branch and `stage.pending` mark and creates the Job of the item in the same round

#### Scenario: The stage row cleans nothing
- **WHEN** the row runs with an old orphan of an item that is not Ready
- **THEN** the round calls none of the cleanup reads, and the branch stays for the cleanup row

### Requirement: The stage row checks in for a Job that ended with no check-in
Each round SHALL compare each check-out with the Job list and check in for its Job: `evicted` when the Job is gone, `deadline` when it failed with `DeadlineExceeded` or runs 600 s after the deadline of the check-out, `failed` when it failed otherwise, and `succeeded` when it completed or the item holds its draft. A `deadline` or `failed` end SHALL record the failure marks.

#### Scenario: The deadline
- **WHEN** the Job failed with `DeadlineExceeded`, or runs past the deadline of the check-out, and its pod has a log
- **THEN** the item holds the result `deadline` and the failure class `timeout`, and the round deletes a Job that still runs

#### Scenario: A pod that never ran
- **WHEN** the Job failed with `DeadlineExceeded` and its pod has no log
- **THEN** the item holds the result `deadline` and the failure class `ci_infra`, and the end does not count toward the split

#### Scenario: A Job that ended after its publish
- **WHEN** the Job failed with exit code 143 and the item holds its draft
- **THEN** the item holds the result `succeeded` and no failure mark

#### Scenario: A failure by the exit code
- **WHEN** the Job failed by its pod failure policy with exit code 137 and no check-in
- **THEN** the item holds the result `failed` and the failure class `oom`, from the message of the condition

#### Scenario: A lost check-in
- **WHEN** the Job completed and the check-out still names it
- **THEN** the item is free with no failure mark

### Requirement: The recovery trusts the labels of the Service and the item as it reads now
The round SHALL act on a listed Job only when the item label of the Job, which the Service sets, names the item of the check-out. It SHALL count, log and free an item only when `check_in` wrote, from the item as it reads now.

#### Scenario: A check-out that names the Job of another item
- **WHEN** the check-out of item 2 names the running Job of item 1 with a past deadline
- **THEN** the round deletes no Job and writes nothing on either item

#### Scenario: A check-in after the round read its items
- **WHEN** the round read the item with its check-out and intent mark, and the Job published the draft and checked in before the round listed it
- **THEN** the round recovers nothing, frees nothing and keeps the branch of the draft

### Requirement: An evicted stage Job is free 3 times on one body
A Job that is gone, or that the kubelet evicted for a reason that is no limit of the pod, SHALL leave its item due at once with no failure mark, 3 times on one body. A later eviction on the same body SHALL record the failure class `ci_infra`. A pod that the kubelet evicted over the storage limit of its own volume SHALL record the failure class `limit_reached` at the first eviction, and SHALL use no free eviction.

#### Scenario: A Job that is gone
- **WHEN** the check-out names a Job that the list does not hold
- **THEN** the item holds the result `evicted`, no failure mark and an eviction count of 1, and the round creates its Job again

#### Scenario: The fourth eviction on one body
- **WHEN** the Job of the item is gone for the fourth time on one body
- **THEN** the item holds the failure class `ci_infra`, waits, and holds no count toward the split

#### Scenario: An eviction over the storage limit
- **WHEN** the pod of the Job has the reason `Evicted` and a message that names a volume over its limit
- **THEN** the item holds the failure class `limit_reached` at the first eviction and no eviction count, and the stage result line logs the class

#### Scenario: An eviction by a node under pressure
- **WHEN** the pod of the Job has the reason `Evicted` and a message that says the node was low on a resource
- **THEN** the item holds the result `evicted`, no failure mark and an eviction count of 1

#### Scenario: An orphan of a recovered item
- **WHEN** the cleanup row removes the orphan of an item that the stage row freed
- **THEN** the item keeps its failure marks, its count and `stage.evictions`, and a later round inside the wait leaves it out as `failed_lately`

### Requirement: A failed stage Job is created again only after its wait
The round SHALL delete an ended Job of the name of a new create first. A failed item SHALL get no new Job until the wait of its failure class ends.

#### Scenario: A failed Job and the wait
- **WHEN** a round recovered a failed Job, and later rounds run inside and after the wait of its class
- **THEN** the Job stays inside the wait, and after it the round deletes the Job and creates it again

### Requirement: Stage Job ends that keep failing return the item for a split
An end of a stage Job with the class `timeout` or `plan_defect` SHALL count toward `roadmap.stage.plan_defect_limit` on the body of the item, as a refused plan does. An end of another class SHALL record the failure marks and SHALL NOT count. The end that reaches the limit SHALL post a comment that asks refine to split the item, set the Status New with no count, and release the claim `owner/service`.

#### Scenario: The third counted end
- **WHEN** the count on the body is 2 and the Job of the item ends with `deadline`
- **THEN** the item is New, its comment asks for a split, and the round creates no Job

#### Scenario: An outage
- **WHEN** a Job fails by exit code 1 and its log names a provider error
- **THEN** the item holds the failure class `provider` and no count toward the split

### Requirement: The rules read the series of the stage Jobs
Each rule of the roadmap Service that reads model requests, GitHub writes, GitHub throttles, or web searches SHALL select `job=~"roadmap-service|roadmap-stage"`. `RoadmapServiceToolUnused` SHALL select `job=~"roadmap-service|roadmap-stage|roadmap-implement|roadmap-fix-checks"`. `RoadmapServiceGitHubRequestsHigh` SHALL read the Service alone, and `RoadmapStageGitHubRequestsHigh` SHALL compare each stage Job `instance` against one stage Job budget.

#### Scenario: A rule reads the series of a stage Job
- **WHEN** the Service sends 300 GitHub requests and a stage Job 300 in an hour, with a Service budget of 500 and a stage budget of 1000
- **THEN** neither request alert fires

#### Scenario: A stage Job near its own budget
- **WHEN** a stage Job sends 960 GitHub requests in an hour with a budget of 1000
- **THEN** `RoadmapStageGitHubRequestsHigh` fires

#### Scenario: Two concurrent stage Jobs below each Job budget
- **WHEN** two stage Job instances each send 600 GitHub requests in an hour with a stage budget of 1000
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: The unused-tool rule reads the Coder Jobs
- **WHEN** a tool of the row `implement` has no call in 7 days and the Job `roadmap-implement` made runs in that time
- **THEN** `RoadmapServiceToolUnused` fires for that tool

### Requirement: The grades and the counter read the stage Jobs
The job grade report and the panels of the job grades SHALL read the result lines of the Service and of the containers `stage`, `prepare` and `publish` of the Job pods. They SHALL NOT read the container `agent` of a phased Job, the container `runner` of a one-container runner pod, or another pod that runs a coding agent. The Service SHALL count each stage Job in `devops_cli_service_stage_jobs_total` by `repo`, `result` and `class`.

#### Scenario: The selector of the grades
- **WHEN** the report plans its queries
- **THEN** each query selects the containers `service`, `stage`, `prepare` and `publish` of the namespace `devops`

#### Scenario: The runner Jobs that write a result line
- **WHEN** the runner Jobs of the namespace `devops` run
- **THEN** of the runner Jobs, the docs-audit Job writes a result line from `prepare` and `publish`, and the infra-apply Job writes its `infra_apply` line from `publish` (#8889, #9286)

### Requirement: The stage Job writes one result line for its attempt after its check-in
`devops roadmap stage --job-item` SHALL write the result line of its attempt as one JSON line to stderr. The Job SHALL write the line after its check-in, when the check-in found the check-out of the Job or no check-out named the Job at its start. An attempt that exits 75 SHALL write its line, when the check-out still names the Job or named none at its start. When the check-in of a Job that the check-out named at its start finds no check-out or fails, the Job SHALL write no result line.

#### Scenario: A normal end
- **WHEN** The Job stages its item and the check-out names the Job.
- **THEN** stderr holds one JSON line whose `message` is `roadmap job result: job=stage` with `result=staged`, written after the check-in.

#### Scenario: The Service ended the attempt
- **WHEN** The check-out names another Job at the end of the Job.
- **THEN** The Job writes no result line.

#### Scenario: A Job that a person starts
- **WHEN** No check-out names the Job at its start, and the Job stages its item or reaches its deadline.
- **THEN** The Job writes one result line for its attempt.

#### Scenario: The check-in fails
- **WHEN** The write of the check-in fails.
- **THEN** The Job writes no result line, and the check-out stays, so the recovery of the Service checks in for the `failed` end and writes its line.

#### Scenario: The provider timeout of an attempt
- **WHEN** The model call of the item fails with an `AIClientError` whose HTTP status is 504, and the check-out names the Job of the pod.
- **THEN** stderr holds one JSON line whose `message` holds `result=failed`, `class=provider` and `infra=true`, and the Job writes no check-in.

### Requirement: The stage Job counts its item before its check-in
The stage Job SHALL count its item in `devops_cli_roadmap_stage_total` before its check-in, as a round does, also when it writes no result line.

#### Scenario: The Service ended the attempt
- **WHEN** the check-out names another Job at the end of the Job
- **THEN** `devops_cli_roadmap_stage_total` counts the item of the Job once

### Requirement: Each stage Job carries a distinct plain instance id
`stage_job_env` SHALL set `OTEL_RESOURCE_ATTRIBUTES` to `service.instance.id=<name>` as a plain value without `valueFrom`, so two stage Jobs receive distinct instance ids and pass `roadmap-service-jobs`.

#### Scenario: Two stage Jobs receive distinct plain instance ids
- **WHEN** `build_job` renders two stage Jobs with different names through `stage_job_env`
- **THEN** their `OTEL_RESOURCE_ATTRIBUTES` entries carry different `service.instance.id` values with plain `value` fields and no `valueFrom`

#### Scenario: Admission policy admits plain instance ids and rejects fieldRef
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the stage Job policy
- **THEN** built stage Jobs pass and an env entry using `valueFrom.fieldRef` is refused

### Requirement: Stage dashboards and alerts aggregate concurrent stage pods
Stage queries in `k8s/devops/dashboards/devops-cli.json` SHALL aggregate away `instance` so concurrent stage pods combine into one `roadmap-stage` series, and `RoadmapStageGitHubRequestsHigh` SHALL sum by `instance`.

#### Scenario: Concurrent stage pods show one line in dashboards and alerts evaluate cleanly
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/prometheus/test_k8s_monitoring_alerting.py` run on the dashboard and alert fixtures
- **THEN** concurrent `roadmap-stage` instances sum into one `job="roadmap-stage"` dashboard series and promtool passes

### Requirement: Stage Job count rationale drops one model tier
The `DEFAULT_ROADMAP_STAGE_JOBS` comment, `RoadmapStageConfig.jobs` description, `stage_submit.py` docstring, and `docs/CLUSTER.md` SHALL cite the per-Job `service.instance.id` and owner-decision prerequisites (`#6319`, `#4563`), and MUST NOT contain `one model tier`.

#### Scenario: Settings description and stage_submit docstring reflect current reason
- **WHEN** a test reads `RoadmapStageConfig.model_fields["jobs"].description` and `stage_submit.__doc__`
- **THEN** both reference per-Job `service.instance.id` and neither contains `one model tier`

### Requirement: The stage Job holds the App key apart from the agent
The policy SHALL admit the App key and the cache password of a stage Job only in the containers `prepare` and `publish`, and the model key only in the container `agent`, and SHALL refuse a stage Job that mounts the state volume in `agent`.

#### Scenario: A stage Job with the App key on agent
- **WHEN** a stage Job of the three containers sets `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` in `agent`
- **THEN** the policy refuses the Job

#### Scenario: A stage Job with the model key on publish
- **WHEN** a stage Job of the three containers sets `DEVOPS_CLI_AI_API_KEY` in `publish`
- **THEN** the policy refuses the Job

### Requirement: The stage Job names its branch and its lane clone
The Service SHALL set the annotation roadmap.devops-cli/branch to the branch of the item and the annotation roadmap.devops-cli/worktree to the clone path of the round that submits the Job, on each stage Job it creates for an item and on the pod template of that Job.

#### Scenario: A stage Job carries its branch and lane clone
- **WHEN** A test runs the stage round of item 4621 on branch feat/4621-demo in a clone under a temporary folder, with a fake Kubernetes client.
- **THEN** The metadata of the created Job and of its pod template hold roadmap.devops-cli/branch with feat/4621-demo and roadmap.devops-cli/worktree with the clone path of the round.

### Requirement: The job holds an item that intake flagged as fixed before
The stage job SHALL leave out an item whose flag `intake.duplicate_of` is younger than 7 days, with the reason kind `flagged`.

#### Scenario: The hold of 7 days
- **WHEN** an item holds a flag of 6 days 23 hours, and a flag of 7 days
- **THEN** the job leaves out the first item as `flagged` and stages the second

### Requirement: The stage agent bounds its test workers
The container `agent` of CronJob `roadmap-stage` SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit, and the admission policy `roadmap-service-jobs` SHALL refuse a stage Job whose `agent` container holds any entry named `PYTEST_XDIST_AUTO_NUM_WORKERS` with a value other than its CPU limit.

#### Scenario: A stage agent starts no worker for each CPU of the node
- **WHEN** the stage agent runs `pytest` in a pod with a CPU limit of 1 on a node with 48 CPUs
- **THEN** `pytest-xdist` starts 1 worker

#### Scenario: A duplicate stage worker count is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/job-dup-xdist.yaml` *(example)* for a stage Job whose `agent` container holds `PYTEST_XDIST_AUTO_NUM_WORKERS` with the value 1 and then 64, and runs the same command on `.data/agent/scratch/job-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the resources rule, and admits the base Job

### Requirement: The stage rule admits the roadmap state user of the template
The stage rule of the policy `roadmap-service-jobs` SHALL admit the plain env `DEVOPS_CLI_ROADMAP_STATE_USER` of a stage Job only with the value `sweep` and only on the containers `prepare` and `publish`, the value and the containers of CronJob `roadmap-stage`. It SHALL refuse the name with another value or on `agent`.

#### Scenario: The stage Job of the template sets the user sweep
- **WHEN** the Service creates the stage Job that `build_job` makes from CronJob `roadmap-stage`, with `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `publish`, and Argo CD has synced the policy
- **THEN** the policy admits the Job: `kubectl -n devops get jobs -l app.kubernetes.io/component=roadmap-stage -o name` lists it, and the Service log has no line "A stage Job sets only"

#### Scenario: Another user or another container
- **WHEN** a stage Job of the Service sets `DEVOPS_CLI_ROADMAP_STATE_USER` to a value other than `sweep`, or sets it on `agent`
- **THEN** `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server -f <job>` of that Job gives the message of the stage rule, and the API server makes no Job

### Requirement: A refused create of a stage Job writes a failed line

When the API refuses the create of a stage Job, the row `stage` SHALL write one result line with `job=stage`, `result=failed`, `class=refused_tool` and `infra=false`, and the unit name of the Job, and SHALL then raise the error as before.

#### Scenario: The API refuses the create with HTTP 403

- **WHEN** a round of the row `stage` submits a Ready item and the API refuses the create of its Job with HTTP 403
- **THEN** the round raises `ClusterJobError`, the check-out of the item is released, and exactly one line `job=stage result=failed class=refused_tool infra=false` with the unit name of the Job is logged

### Requirement: The stage rule pins every token repository entry
The stage rule of the admission policy `roadmap-service-jobs` SHALL refuse a stage Job when any entry named `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` has a value other than the repository in `c.args[3]`. The rule SHALL still require the entry.

#### Scenario: A duplicate token repository entry is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/job-dup-token.yaml` *(example)* for a stage Job with two entries named `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, one of them the repository of `--repo` and the other another repository, and runs the same command on `.data/agent/scratch/job-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the stage rule, and admits the base Job
