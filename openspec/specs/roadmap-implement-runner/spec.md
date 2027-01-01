# roadmap-implement-runner Specification

## Purpose
The pod in which the implement job runs its steps, and what the cluster gives it: the runner image and its publication, the suspended CronJob that Jobs come from, the Role with which the Service creates one Job, and the network rules of the Service and of the Job. The runner is the sandbox of the job, because the shell of a step is no security boundary.

## Requirements

### Requirement: uv picks the interpreter of each checkout
The `runner` stage SHALL set `UV_PYTHON_DOWNLOADS` to `never` and SHALL set no `UV_PYTHON`, so uv picks an interpreter of the devtools image from the `.python-version` and the `requires-python` of each checkout. The `.python-version` of the project SHALL name the Python minor and no patch, so a patch update of the Python in the devtools image keeps an interpreter that fits. The shell of a step SHALL get `UV_PYTHON` when the process of the job holds it.

#### Scenario: uv finds an interpreter
- **WHEN** CI runs the bootstrap of a Job and then `uv run ruff --version` in a copy of the checkout, in the runner image with a read-only root, a tmpfs home, no capability and no new privileges
- **THEN** the command prints the ruff version of `uv.lock` and exits 0

#### Scenario: A checkout that excludes the Python of the image venv
- **WHEN** `smoke.Dockerfile` target `runner-smoke` runs the bootstrap and then `uv run --frozen` with no network in a project that requires Python 3.15
- **THEN** both exit 0, and the program runs Python 3.15

#### Scenario: A patch update of the devtools image
- **WHEN** CI runs `uv sync --locked --group dev` in a copy of the checkout, in the runner image with `UV_PYTHON_DOWNLOADS=never` and the devtools image holds a Python 3.15 patch that differs from an earlier one
- **THEN** the command exits 0, because `.python-version` names `3.15` and uv picks the interpreter of the image

### Requirement: The release publishes the runner image
The release SHALL build the `runner` target of `Dockerfile` one time, push it by digest as `ghcr.io/<repository>/runner`, run the smoke test on that digest, scan it with Trivy for HIGH and CRITICAL findings, attest its provenance, and tag the attested digest with the release tag and `latest`. `image.yml` SHALL build, smoke-test and scan the same target on a pull request, push nothing, and run only when image content changed.

#### Scenario: The release workflow is read
- **WHEN** a person reads the `Runner Image` jobs of the first release after the merge with `uv run devops gh run view <run_id> --log`
- **THEN** `Build` pushed one digest, `Verify` started and scanned that digest, `Attest` attested it, and `Publish / Tag the Images and Publish the Release` put the release tag and `latest` on it

#### Scenario: The pull request check is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual` validates `.github/workflows/image.yml`
- **THEN** the workflow validates cleanly with `targets` holding `runner`, `bake-file: docker-bake.hcl`, and `on.pull_request.paths` change gating

### Requirement: A suspended CronJob is the template of the runner Job
CronJob `devops-cli-runner` in namespace `devops` SHALL be suspended and SHALL never run on a schedule. Its Job template SHALL run the init containers `prepare` and `agent` and the container `publish`, each of the image `ghcr.io/dan-petty/devops-cli/runner` with no tag and the `securityContext` of CronJob `devops-cli`, and SHALL set `activeDeadlineSeconds` to 7200 and `backoffLimit` to 0. Its pod SHALL use ServiceAccount `devops-cli`, which mounts no token.

#### Scenario: The manifest is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops`
- **THEN** CronJob `devops-cli-runner` holds those security and schedule settings, mounts no ServiceAccount token, sets read-only root filesystems, and drops `ALL` capabilities

#### Scenario: The admission policy
- **WHEN** a test runs the expressions of policy `roadmap-service-jobs` against the Job that the template makes, on a `CREATE` and on an `UPDATE`
- **THEN** no expression refuses it

### Requirement: The runner Job knows it is a runner and holds a home volume
Each container of CronJob `devops-cli-runner` SHALL set `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER` to `true`, mount ConfigMap `devops-cli-config` read-only and an `emptyDir` of its own as its home and as `/tmp`, and use no `envFrom`. Only `prepare` and `publish` SHALL take `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and only `agent` `DEVOPS_CLI_AI_API_KEY`. The `ephemeral-storage` limit of `agent` SHALL cover every volume.

#### Scenario: The variable
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get cronjob devops-cli-runner -o yaml` runs
- **THEN** each volume has a `sizeLimit`, each runner container sets `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER`, and the pod of `roadmap-service` does not

#### Scenario: The keys of the Secret
- **WHEN** `kubectl kustomize k8s/devops` renders CronJob `devops-cli-runner`, and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` builds the implement Job and the fix-checks Job of the Service from it
- **THEN** no container has `envFrom`, `prepare` and `publish` take only `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and `agent` takes only `DEVOPS_CLI_AI_API_KEY`

### Requirement: run-job creates a Job from the runner template
`devops k8s run-job --template runner --repo owner/name -- ARGS` SHALL create a Job from CronJob `devops-cli-runner`, changing only the args of each container, with its `--phase` and `--work` (#3700), the name, the labels and the variable `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, which `--repo` sets. `--template default` SHALL be the default and use CronJob `devops-cli`. The name SHALL start with the name of its CronJob. `--dry-run` SHALL make no request and name the CronJob.

#### Scenario: A Job from the runner template
- **WHEN** the Job builder gets CronJob `devops-cli-runner` with the args `roadmap implement --item 7 --confirm`
- **THEN** the Job has a name that starts with `devops-cli-runner-`, `prepare`, `agent` and `publish` have those args with their `--phase` and `--work`, every other field of the pod template equals the CronJob's, and the Job and its pod carry the label `app.kubernetes.io/name=devops-cli-job`

#### Scenario: A repository that does not fit the template
- **WHEN** `run-job` gets the runner template with no `--repo`, or `--repo` with the default template
- **THEN** the command exits 1, names the option, and sends no request

#### Scenario: A dry run
- **WHEN** `devops k8s run-job --template runner --repo example/project --dry-run -- roadmap implement --item 7` runs
- **THEN** no process starts, and the plan names CronJob `devops-cli-runner`, the token repository, the lookup of the running Jobs, and the Job of the three containers with the args of each

### Requirement: A runner Job carries the label of its repository and is the only one
The Job and its pod of `run-job --template runner` SHALL carry the label `implement-repo` with the digest of `--repo` in lower case, the label that the Service lists its Jobs by. `run-job` SHALL create no Job while a Job with that label has not ended, whoever made it. The lock is best effort: the Service and `run-job` list the Jobs just before they create one, and a Job that starts between the two calls is not seen.

#### Scenario: The label of the repository
- **WHEN** `run-job --template runner --repo example/project` creates a Job
- **THEN** the Job and its pod carry `implement-repo` with the label value that the Service computes for `example/project`

#### Scenario: Another spelling of the repository
- **WHEN** a Job of `example/project` has not ended and `run-job` gets `--repo Example/Project`
- **THEN** the command exits 1 and creates no Job

#### Scenario: A running Job of the repository
- **WHEN** `run-job --template runner --repo example/project` runs and a Job with that label has no Complete or Failed condition
- **THEN** the command exits 1, names the running Job, and creates no Job

### Requirement: The Service creates Jobs through a narrow Role
ServiceAccount `roadmap-service` SHALL be the account of the Service pod, and a RoleBinding SHALL bind a Role in namespace `devops` to this account only. The Role SHALL allow `get` on each CronJob that the Service builds Jobs from, by name, and the verbs in the scenario below, and nothing else. The Service pod SHALL mount a projected token with `expirationSeconds` 3600. The pods of Jobs SHALL keep no token.

#### Scenario: The manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get role,rolebinding,deployment/roadmap-service -o yaml` runs
- **THEN** the Role allows `create`, `delete`, `get`, `list` and `patch` on `jobs` and on `workflows` of `argoproj.io`, `get` on the four CronJobs of the runner, `get` on Deployment `roadmap-service`, `list` on `pods` and `get` on `pods/log`
- **AND** the RoleBinding names one subject, `roadmap-service` mounts a 3600-second projected token with `automountServiceAccountToken: false`, and Job CronJobs mount no token

#### Scenario: The Service reads each runner template
- **WHEN** `kubectl auth can-i get cronjobs.batch/<name> -n devops --as=system:serviceaccount:devops:roadmap-service` runs for `devops-cli-runner`, `devops-cli-runner-docs-audit`, `devops-cli-runner-fix-conflict` and `devops-cli-runner-infra-plan`
- **THEN** each answer is `yes`, and the answer for another CronJob is `no`

### Requirement: Only the Service pod may reach the API server
A NetworkPolicy SHALL admit egress of the pods labeled `app.kubernetes.io/name=roadmap-service` to TCP 6443 through an `ipBlock` that excludes `169.254.169.254/32`. No policy SHALL admit a Job pod to port 6443. The Job pods SHALL keep the egress of `devops-default-perimeter-egress`: DNS, the gateway on 4000, the cache on 6379, the OTLP collector on 4318 and public HTTPS.

#### Scenario: The policies are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get networkpolicy -o yaml` runs
- **THEN** the `roadmap-service` egress policy holds one rule to port 6443 excluding the metadata address, and no other namespace policy opens port 6443

### Requirement: Public HTTPS excludes the non-public ranges
The public HTTPS rule of `devops-default-perimeter-egress` SHALL exclude the private ranges, the shared address space `100.64.0.0/10`, the link-local range `169.254.0.0/16`, `169.254.169.254/32`, `192.0.0.0/24` and `198.18.0.0/15`.

#### Scenario: The policy is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders Application `devops`, and a person reads NetworkPolicy `devops-default-perimeter-egress` of the render
- **THEN** the `except` list of the port 443 rule holds exactly those ranges

### Requirement: An admission policy covers only the Jobs of the Service
A ValidatingAdmissionPolicy and a binding SHALL apply to `CREATE` and `UPDATE` of `batch/v1` `jobs` in namespace `devops`, with `failurePolicy: Fail` and the actions `Deny` and `Audit`. A match condition SHALL limit the policy to the user `system:serviceaccount:devops:roadmap-service`, which is the subject of the RoleBinding `roadmap-service-jobs`. The expressions SHALL use only standard CEL.

#### Scenario: The scope is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops`
- **THEN** the policy covers `CREATE` and `UPDATE` of `jobs`, binds namespace `devops` with `failurePolicy: Fail` and actions `Deny` and `Audit`, and matches the RoleBinding subject

#### Scenario: Another identity
- **WHEN** the policy is evaluated for a Job that breaks a rule, made by the CLI user, Argo CD or the CronJob controller
- **THEN** the match condition is false, so the policy does not refuse the Job

### Requirement: The policy pins the image and the account of a Job of the Service
The policy SHALL refuse a Job unless it has the init containers `prepare` and `agent` and the container `publish`, on a `CREATE` and on an `UPDATE`. The policy SHALL admit no other shape of a Job (ADR 0081). Each container SHALL run `ghcr.io/dan-petty/devops-cli/runner` or an image of that name with a tag or digest, and the pod SHALL use ServiceAccount `devops-cli` with no token.

#### Scenario: A Job with another image or account
- **WHEN** the Job from the template changes in one way: another repository, an image that only starts with the repository name, a second container, a third init container, another image of an init container, another ServiceAccount, or a token that mounts or is not set
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The Job of the old template
- **WHEN** the policy checks a runner Job of one container `runner` that holds both keys
- **THEN** it refuses the `CREATE` and the `UPDATE`

#### Scenario: A Job with a part of another shape
- **WHEN** `tests/invariants/test_no_review_scan_job.py` evaluates the policy on a Job of one container that mounts claim `roadmap-service-home`, and on the Job from the template with that claim, ConfigMap `devops-cli-config-sandbox` as the first source of `config`, an `emptyDir` volume `tmp`, another `app.kubernetes.io/name`, another size or an unlisted variable
- **THEN** the policy refuses each Job

### Requirement: The policy pins the secrets, the volumes and the host of a Job of the Service
The policy SHALL refuse a Job unless each `env` entry with `valueFrom` reads an allowed `devops-cli` key (`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`, or the three `VALKEY_*_PASSWORD` keys mapped into `DEVOPS_CLI_VALKEY_PASSWORD`), with the model key only in `agent` and App/cache keys only elsewhere, the template volumes, and no host namespaces.

#### Scenario: A Job with another source or volume
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` changes the Job from the template in one way: an `env` with `valueFrom` from another Secret, an unlisted key of Secret `devops-cli` such as `DEVOPS_CLI_QDRANT_API_KEY` or `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN`, maps a key to another variable name outside the allowed Valkey role keys, gives the App key or cache password to `agent`, gives the model key to `prepare` or `publish`, adds a `hostPath` volume, a Secret volume other than `infra-ssh-key` on `agent` of an infra row, the Secret volume `infra-ssh-key` on a Job of another row, a ConfigMap volume of another name, `hostNetwork`, `hostPID` or `hostIPC`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The keys of the template
- **WHEN** a person creates the Job from the template as the Service with `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server`
- **THEN** the policy admits the Job with `VALKEY_SWEEP_PASSWORD` mapped to `DEVOPS_CLI_VALKEY_PASSWORD` and `DEVOPS_CLI_VALKEY_USER=sweep` in each container `secretKeyRef` / `env`

### Requirement: The policy refuses envFrom in each Job of the Service
The policy SHALL refuse a Job with `envFrom`, on a `CREATE` and on an `UPDATE`. A stage Job and a runner Job read their keys of Secret `devops-cli` with `valueFrom` (#6518), and no runner Job that the Service made with `envFrom` before #6518 is left in the cluster (#6691).

#### Scenario: A Job with envFrom
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the policy against the Job from the template with `envFrom` of a ConfigMap, of another Secret or of Secret `devops-cli`, and against a stage Job with `envFrom` of Secret `devops-cli`
- **THEN** the policy refuses the `CREATE` and the `UPDATE` of each, with the message of the `envFrom` rule alone

### Requirement: The policy keeps a Job of the Service from reaching beyond its pod
The policy SHALL refuse a Job unless `app.kubernetes.io/name` on its pod template is `devops-cli-job`, a non-stage pod sets `app.kubernetes.io/component` neither to `roadmap-stage`, `project-review`, `grade-check`, `roadmap-usage-errors` nor `outcome-fit`, the pod sets `priorityClassName: batch`, the pod sets no `nodeName` or `imagePullSecrets`, the container sets no `command`, the Job sets no `manualSelector`, and `completions` and `parallelism` are 1 or unset.

#### Scenario: A pod with the label of the Service
- **WHEN** the Job from the template changes the label `app.kubernetes.io/name` of its pod to `roadmap-service`, to the name of another pod, or removes the labels
- **THEN** the policy refuses the Job and names the rule

#### Scenario: A Job that reaches beyond the pod
- **WHEN** the Job from the template changes in one way: missing or non-`batch` `priorityClassName`, a `nodeName`, an `imagePullSecrets` entry, a container `command`, `manualSelector`, 2 for `completions`, or 2 for `parallelism`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The default values
- **WHEN** the Job from the template names `priorityClassName: batch`, `completions: 1`, `parallelism: 1` and `manualSelector: false`
- **THEN** the policy admits the Job

#### Scenario: A non-stage Job with component project-review
- **WHEN** the Job from the template sets the pod label `app.kubernetes.io/component: project-review` and is not a stage Job
- **THEN** the policy refuses the Job with the pod label rule

#### Scenario: A non-stage Job with component grade-check
- **WHEN** after the release and the sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>` for a Job whose pod template sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: grade-check`
- **THEN** the API server refuses the Job, and the message of the pod label rule names `grade-check`

#### Scenario: A non-stage Job with component outcome-fit
- **WHEN** the Job from the template sets the pod labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`
- **THEN** the policy refuses the Job with the pod label rule, and the message of the rule names `outcome-fit`

#### Scenario: A Job with no component label is admitted
- **WHEN** the Job from the template sets the pod label `app.kubernetes.io/name: devops-cli-job` and no `app.kubernetes.io/component` label
- **THEN** the policy admits the Job

#### Scenario: The policy manifest validates and names outcome-fit-loki-egress
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files` run on the changed `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** both commands exit 0, and the comment above the pod label rule names `outcome-fit-loki-egress` next to `grade-check-loki-egress`

#### Scenario: A live refusal of outcome-fit after the release
- **WHEN** after the release and the sync of Application `devops`, an agent runs `kubectl apply --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>` for a Job whose pod template sets the labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`
- **THEN** the API server returns `Forbidden` with the message of the pod label rule, which names `outcome-fit`

#### Scenario: Stage and implement Jobs stay admitted
- **WHEN** stage and implement Jobs set `priorityClassName: batch` and valid labels
- **THEN** the policy admits each of those Jobs

### Requirement: The policy refuses the Workflow pod label on a Service Job
The policy SHALL refuse a Job whose pod template carries the label key `workflows.argoproj.io/workflow`.

#### Scenario: A labeled Service Job
- **WHEN** a Service Job carries the label key `workflows.argoproj.io/workflow` on its pod template
- **THEN** the `roadmap-service-jobs` validation rule refuses the Job and names `workflows.argoproj.io/workflow`

### Requirement: The policy bounds the run of a Job of the Service
The policy SHALL refuse a Job unless it sets `backoffLimit: 0` and an `activeDeadlineSeconds` that is at most 14400, the cap of `CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS`. A Job that the Job builder makes from CronJob `devops-cli-runner` SHALL pass the policy.

#### Scenario: A Job from the runner template
- **WHEN** a test builds the Job from the rendered CronJob `devops-cli-runner` with `build_job`, the environment value and the labels of the Service, and evaluates the policy for the Service user
- **THEN** the policy admits the Job, also when the image carries a tag, a digest, or both

#### Scenario: A Job that runs too long or retries
- **WHEN** the Job from the template sets a `backoffLimit` above 0, an `activeDeadlineSeconds` above the cap, or no `activeDeadlineSeconds`
- **THEN** the policy refuses the Job

#### Scenario: A Job at the cap
- **WHEN** the Job from the template sets `activeDeadlineSeconds` to the cap
- **THEN** the policy admits the Job

### Requirement: The runner Job bounds the workers of the test runner to its CPU limit
The container `agent` of CronJob `devops-cli-runner`, which runs the tests of a step (#3700), SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit. `pytest-xdist` counts the CPUs of the node, not the CPU limit of the pod, so without the variable a test run starts one worker for each CPU of the node.

#### Scenario: The variable
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get cronjob devops-cli-runner -o yaml` runs
- **THEN** `PYTEST_XDIST_AUTO_NUM_WORKERS` in container `agent` equals its CPU limit

### Requirement: The local hooks run only programs that the runner image holds
Each `language: system` hook of `.pre-commit-config.yaml` SHALL start with `uv run`, and the tool that it runs SHALL be a dev dependency of the lock (`ast-grep-cli`, `devops`) or a program of `RUNNER_TOOLS` (`openspec`). The `pre-commit` package SHALL be a dev dependency of the lock. The hook environments SHALL be fetched at run time into the home volume, because the perimeter admits public HTTPS.

#### Scenario: A hook that needs another program
- **WHEN** a local hook of `.pre-commit-config.yaml` runs a program that is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`, such as `not-a-runner-tool`
- **THEN** `test_each_program_of_a_hook_is_held_or_left_out_with_a_reason` in `tests/roadmap/test_roadmap_runner_tools.py` fails and names the program

#### Scenario: The config as it is
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` and `uv run pre-commit run uv-lock-check --all-files --hook-stage manual` pass alongside `RUNNER_TOOLS`
- **THEN** every local hook validates cleanly

### Requirement: Repository and item labels
`build_job` SHALL set `roadmap.devops-cli/owner`, `roadmap.devops-cli/repo` and `roadmap.devops-cli/item` on the Job metadata and on the pod template metadata.

#### Scenario: Labels on the Job and on its pod
- **WHEN** `build_job` builds a runner Job for repository `Dan-Petty/DevOps-CLI` and item 4558.
- **THEN** both metadata blocks hold `roadmap.devops-cli/owner: dan-petty`, `roadmap.devops-cli/repo: devops-cli` and `roadmap.devops-cli/item: 4558`.

### Requirement: Repository annotation on the pod
`build_job` SHALL set the annotation `roadmap.devops-cli/repository` to the casefolded `owner/name` on the Job and on the pod template.

#### Scenario: The annotation reaches the pod
- **WHEN** `build_job` builds a Job for `Dan-Petty/DevOps-CLI`.
- **THEN** the Job metadata and the pod template metadata hold the annotation `roadmap.devops-cli/repository: dan-petty/devops-cli`.

### Requirement: Component and ownership labels
`build_job` SHALL set `app.kubernetes.io/component: roadmap-<row>`, `app.kubernetes.io/part-of: devops-cli-stack` and `app.kubernetes.io/managed-by: devops-cli` on the Job and on the pod template.

#### Scenario: The component of the runner Job
- **WHEN** the Service builds a runner Job for the `implement` row.
- **THEN** both metadata blocks hold `app.kubernetes.io/component: roadmap-implement` and `app.kubernetes.io/part-of: devops-cli-stack`.

### Requirement: Runner Job name
The runner Job of the Service SHALL be named `devops-cli-implement-<slug>-<item>-<6 hex>` and MUST hold 63 characters or fewer.

#### Scenario: A long slug is cut
- **WHEN** the slug and the item number make the name longer than 63 characters.
- **THEN** the name holds 63 characters, keeps the `-<6 hex>` suffix, and matches the DNS-1123 subdomain form.

### Requirement: Dry run shows the Job
`devops k8s run-job --template runner --repo owner/name --dry-run -- ARGS` MUST show the Job name and the repository labels and MUST send no request.

#### Scenario: The dry run of a runner Job
- **WHEN** a user runs the command with `--repo dan-petty/devops-cli -- true`.
- **THEN** the printed plan holds the Job name placeholder and the `roadmap.devops-cli/*` labels, and no kubectl command runs.

### Requirement: Runner telemetry service name
The runner CronJob MUST set `OTEL_SERVICE_NAME` to `roadmap-implement`, and the two dashboards that name `devops-cli-job` MUST name `roadmap-implement`.

#### Scenario: The runner reports under its own service name
- **WHEN** `uv run pre-commit run kubeconform --all-files --hook-stage manual` runs.
- **THEN** each of its containers `prepare`, `agent` and `publish` holds `OTEL_SERVICE_NAME` with the value `roadmap-implement`.

### Requirement: The runner tools table names each tool that the gate and the hooks need
`RUNNER_TOOLS` in `devops_cli.roadmap.runner_tools` SHALL list each program that a runner Job needs, its source (the base system, the devtools image, the project or the venv of the checkout), why it is there, and the command that proves it runs. `NOT_IN_RUNNER` SHALL name each program that the Job does not count on, with the reason. The module SHALL hold no tool version: the devtools image and `uv.lock` give them.

#### Scenario: A source of the gate needs a program that is in neither table
- **WHEN** a program of a hook of `.pre-commit-config.yaml`, of a required job of `ci.yml` or of a live-marked test is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`
- **THEN** a test fails and names the program

#### Scenario: A Dockerfile pin bump changes no runner code
- **WHEN** Renovate moves the tag and the digest of the devtools image in `Dockerfile`
- **THEN** its pull request changes no line of `src/devops_cli/roadmap/runner_tools.py`, because `RUNNER_TOOLS` holds no version

### Requirement: The runner image builds FROM the devtools image
The `runner` stage SHALL build from `runner-deps`, which builds FROM the devtools image, pinned by tag and digest. `runner-deps` SHALL add the user `devops` (uid and gid 1000) and install only the runtime requirements of the `lock` stage, with the `review` extra, into `/app/.venv`. The devtools image SHALL give each image tool of `RUNNER_TOOLS`. The image SHALL run as user 1000 with `ENTRYPOINT ["devops"]`, `/app/.venv/bin` first on `PATH` and `UV_COMPILE_BYTECODE=0`.

#### Scenario: The image is built and started
- **WHEN** a person builds `--target runner` and runs `docker run --rm --entrypoint id <image> -u` and `docker run --rm <image> --version`
- **THEN** the build exits 0, the first command prints `1000`, and the second prints the version of devops-cli

#### Scenario: The image venv holds no dev tool
- **WHEN** a person runs `docker run --rm --entrypoint sh <runner image> -c 'ls /app/.venv/bin'`
- **THEN** the output lists no `ruff`, `mypy`, `pytest` or `pre-commit`

### Requirement: The runner image holds no uv cache and no build input
The runner image SHALL hold no uv cache of root and no requirement file of the build. Each uv install of the `Dockerfile` SHALL keep its cache in a cache mount, and the requirement files of the `lock` stage SHALL come in as bind mounts.

#### Scenario: The image holds no uv cache
- **WHEN** a person runs `docker run --rm --user 0 --entrypoint sh <runner image> -c 'test -z "$(find /root/.cache/uv /lock -type f 2>/dev/null)"'`
- **THEN** the command exits 0

### Requirement: The smoke test of the runner image runs the tool check and bounds the size
The smoke test of the runner image in `image.yml` and in the `Verify` job of `release-image.yml` SHALL build the stage `runner-smoke` of `smoke.Dockerfile`, which runs the tool check of the image. It SHALL then run, via `.github/scripts/image-smoke.sh`, the tool check of a copy of the checkout and `uv run ruff --version`, `uv run pytest --version` and `uv run mypy --version` in that copy, and SHALL fail when the unpacked layers of the image have more than 9400000000 bytes.

#### Scenario: The smoke test runs on the loaded image
- **WHEN** the Runner Image job of `image.yml` runs its smoke test on the loaded image
- **THEN** the check module prints that every runner tool is on PATH and runs, for the image and for the checkout, the three `uv run` commands exit 0, and the step fails when the sizes of `docker history` add up to more than 9400000000 bytes

### Requirement: The scan of the runner image reports and stops no build
The Runner Image job of `image.yml` and the `Verify` job of the runner image in the release SHALL scan the `runner` image with Trivy (`HIGH,CRITICAL`) with exit code 0, and SHALL upload the SARIF under the category `trivy-image-runner`. SECURITY.md SHALL record the exception in its table, with the scope, the compensating control, the evidence, the approval and the review.

#### Scenario: The scan of a runner image with findings
- **WHEN** the Runner Image job scans a runner image whose devtools tools hold fixed HIGH findings
- **THEN** the scan step exits 0, the job log names each finding, and code scanning lists them under `trivy-image-runner`

### Requirement: The agent and the checks of a Job find the tools of the checkout first
The shell of the agent of a Job and its `pre-commit` runs SHALL get a PATH that starts with `<checkout>/node_modules/.bin` and `<checkout>/.venv/bin`, then the PATH of the Job process. The Job process and each child that gets a token SHALL keep the PATH of the image.

#### Scenario: The shell of the agent
- **WHEN** the Job builds the shell of its agent for a checkout
- **THEN** the PATH of the shell starts with `node_modules/.bin` and `.venv/bin` of that checkout

#### Scenario: The checks of the implement Job
- **WHEN** the Job runs the hooks of the repository
- **THEN** the PATH of each `pre-commit` child starts with `node_modules/.bin` and `.venv/bin` of the checkout

### Requirement: The implement job runs on three phases
`devops roadmap implement --confirm` SHALL take `--phase prepare|agent|publish` and `--work <folder>` (#3702, #8540). `prepare` and `publish` SHALL hold the App token and run no code of the pull request; `agent` SHALL hold the model key only. In a runner, `--confirm` with no `--phase` or with `--phase all` SHALL exit 2 with a parser usage error. Each phase SHALL first make the process unreadable to its children.

#### Scenario: Confirmed run in a runner without phase exits 2
- **WHEN** `roadmap.implement.in_runner` is true and `devops roadmap implement --item 1 --confirm` runs with no `--phase`
- **THEN** the command writes a parser usage error, exits 2, and runs no phase

#### Scenario: The phases in separate calls
- **WHEN** `prepare`, `agent` and `publish` run in three calls on one run folder
- **THEN** the item reaches the draft

#### Scenario: The agent phase with a GitHub token
- **WHEN** `--phase agent` starts in an environment that holds `GH_TOKEN`
- **THEN** the command refuses before it reads the inputs

### Requirement: A network git call of the implement job runs in a folder that no agent wrote
Each git call of the implement job that reaches `origin` SHALL run in a folder that no agent wrote: the new clone of `prepare` in the run folder, before the agent phase, or the new repository of `publish`. Each git call of `prepare` and `publish` SHALL set `CONST_GIT_ISOLATED_CONFIG_ENV` and get the helper of `gh` from `-c` values. `publish` SHALL give its calls a home folder of the run. No network call with the token SHALL touch the clone of the agent phase.

#### Scenario: A credential helper in the clone
- **WHEN** the agent adds a credential helper and a `pre-push` hook to the configuration of its clone
- **THEN** `publish` pushes from its own repository, and neither program runs

#### Scenario: Programs that the home folder of the Job names
- **WHEN** the agent writes into the git configuration of the home folder of the Job a hook folder and a credential helper that write the `GH_TOKEN` that they see
- **THEN** neither the credential helper nor a hook of that folder runs in `prepare` or `publish`

### Requirement: The Job builder sets each container of the phases
When the pod template holds the init containers `prepare` and `agent` and the container `publish`, `build_job` SHALL give each container the args with its own `--phase` and `--work /run/roadmap`, and the same environment. Only `agent` SHALL get the resources of the unit. A template with one container SHALL keep the args, the environment and the resources on its container.

#### Scenario: A template on the phases
- **WHEN** `build_job` builds a runner Job with a `TRACEPARENT` and a memory limit of `4Gi` from a template on the phases
- **THEN** each container runs the args with its `--phase`, all three get the same `TRACEPARENT`, and only `agent` gets the limit `4Gi`

#### Scenario: The template with one container
- **WHEN** `build_job` builds the same Job from the template with the container `runner`
- **THEN** `runner` gets the args with no `--phase`, the `TRACEPARENT` and the limit `4Gi`

### Requirement: The Service reads each runner container by name
`log_tail` SHALL read the container that the reader names, else the container that runs, else the container that ended the pod, and SHALL read a pod with one container whatever the name. `pod_end` SHALL read the init containers first and SHALL give the first container that failed, else the last one that ended. The fix-checks row SHALL read the result line from `publish`, then from `prepare`.

#### Scenario: The deadline reads the agent
- **WHEN** `prepare` ended, `agent` runs and its log changed
- **THEN** the Service extends the deadline from the log of `agent`

#### Scenario: An OOM kill of the agent
- **WHEN** `agent` ended with exit status 137 and the reason `OOMKilled`, and `publish` waits
- **THEN** the report of the Job records the failure class `oom`

### Requirement: run-job follows each container of the phases in turn
For a Job on the phases, `devops k8s run-job` SHALL follow `prepare`, `agent` and `publish` in turn, SHALL read the exit code of each by its name, and SHALL end with the first exit code that is not 0.

#### Scenario: The agent fails
- **WHEN** `prepare` exits with 0 and `agent` exits with 137
- **THEN** run-job follows `prepare` and `agent`, follows no more containers, and exits with 137

#### Scenario: A dry run of the runner template
- **WHEN** run-job prints the dry run of the runner template, which reads no CronJob
- **THEN** it lists the reads of each phase container, and no read of one container; a run on a CronJob of the three containers makes each request of the dry run

### Requirement: Publish writes no folder of the run
The `publish` phase of implement, fix-checks, fix-conflict and stage SHALL make its new repository in the temporary folder, and SHALL write no file in the run folder or in the data folder, so it runs on a run folder that its container mounts read-only (#3700).

#### Scenario: A read-only run folder
- **WHEN** the run folder, its `state/` and `out/`, and for fix-checks the runs folder of the data folder are read-only, and `publish` runs
- **THEN** it pushes the commits of the run, as on a writable run folder

### Requirement: A prepare that leaves the item out ends the run with its reason
When the plan leaves the named item out, `prepare` SHALL print the plan and write a state that says the run ended, with the reason of the plan. `publish` SHALL print that reason and exit 0.

#### Scenario: An item that is not eligible
- **WHEN** the plan leaves item 1 out because it is not Ready, and `prepare` and then `publish` run on one run folder
- **THEN** both exit 0, the output of `prepare` holds the plan, and the output of `publish` holds the reason

### Requirement: The policy keeps the three containers of a runner Job apart
The policy SHALL refuse a mount other than `run` at `/run/roadmap`, `state` at `/run/roadmap/state`, the own tmp and home of the container, `config` read-only, and, only on `agent` of an infra row, Secret `infra-ssh-key` at `/home/devops/.ssh`, a `subPath`, `state` in `agent`, and a writable `run` or `state` in `publish`. It SHALL refuse `shareProcessNamespace`, and `restartPolicy` or `restartPolicyRules` on any container. Argo CD SHALL apply the policy and its binding before the CronJob.

#### Scenario: A Job that breaks the split
- **WHEN** the Job from the template changes in one way: `state` or the home of `publish` in `agent`, the Secret `infra-ssh-key` in `prepare` or `publish`, or in any container of a Job of another row, a writable `run` or `state` in `publish`, `shareProcessNamespace: true`, a `restartPolicy` on an init container or on `publish`, `restartPolicyRules`, or a `command` on an init container
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The order of the sync
- **WHEN** Argo CD syncs Application `devops` after the merge
- **THEN** it applies the policy and its binding before CronJob `devops-cli-runner`

### Requirement: The policy pins the phase and the environment of the three containers
On the three containers, the policy SHALL refuse a container whose args do not end with `--phase` and its name and `--work /run/roadmap`, or hold another `--phase` or `--work`, a pod with a `restartPolicy` other than `Never`, a `lifecycle`, a probe or a `workingDir`, and a plain `env` value that the template and the Service do not set, or a `DEVOPS_CLI_CONFIG` or `DEVOPS_CLI_DATA_DIR` at another path.

#### Scenario: A Job that runs another phase or loads other code
- **WHEN** the Job from the template changes in one way: `publish` with `--work /run/roadmap/work`, `prepare` with `--phase all`, a second `--phase` or `--work`, `restartPolicy: OnFailure`, a `lifecycle`, a probe, a `workingDir`, `PYTHONPATH`, `LD_PRELOAD`, `GIT_CONFIG_GLOBAL` or `HOME` as a plain value, or `DEVOPS_CLI_DATA_DIR` in the run folder
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The patches of the Service
- **WHEN** the Service patches the deadline of a Job of the three containers, marks its stall, or resumes a fix-checks Job that waited
- **THEN** the policy admits each `UPDATE`

### Requirement: The dry run shows the three containers of the runner template
The dry run of `devops k8s run-job` SHALL read no CronJob. For the runner template, it SHALL show only the create of a Job of the init containers `prepare` and `agent` and the container `publish`, each with the args and its `--phase` and `--work`, under the condition that the CronJob exists. The template in git makes only these three containers.

#### Scenario: The three containers
- **WHEN** the dry run of `--template runner` runs
- **THEN** it sends no request, and shows one create, of the three containers, and no container `runner`

### Requirement: The runner image holds pre-commit
`RUNNER_TOOLS` SHALL name `pre-commit` as a tool of the devtools image, so the check of the image runs it.

#### Scenario: The check of the image
- **WHEN** `python -m devops_cli.roadmap.runner_tools` runs
- **THEN** it runs `pre-commit --version`

### Requirement: The runner reaps the orphans of a command
The entrypoint of the runner image SHALL start `devops` under an init process that is PID 1 of the container and reaps each orphaned child process.

#### Scenario: A command leaves an orphan
- **WHEN** a command in a runner container ends while a child process of it still runs, and that child then ends
- **THEN** no process of the container is in state `Z` one second later

#### Scenario: The image loses the init
- **WHEN** the first program of the entrypoint of the built runner image does not reap an orphan
- **THEN** the smoke check of the runner image fails

### Requirement: The check of the runner image fails on a missing tool
The smoke test of the runner image SHALL run `python -m devops_cli.roadmap.runner_tools` as user 1000 on the loaded image, which checks each image tool. The check SHALL fail when an image program is not on PATH, a version command fails, or the project prints another version. It SHALL compare no other version.

#### Scenario: A tool is missing or at another version
- **WHEN** a program of the image is not on PATH, its version command exits non-zero, or the project prints a version other than the version of its installed distribution
- **THEN** the check names the tool and exits 1

#### Scenario: A tool of the devtools image prints any version
- **WHEN** the version command of a tool that the devtools image gives exits 0
- **THEN** the check of the tool passes, and the check runs only that version command

#### Scenario: Every tool passes
- **WHEN** every version command of an image tool exits 0, and the project prints its installed version
- **THEN** the check prints the number of image tools and exits 0

### Requirement: Forward a usage error of the agent run
The agent run SHALL forward each valid usage-error ledger record from its scratch `home` to the job telemetry (`cli_usage_error` log record and `devops_cli_usage_error_total` counter) with the caller `agent` and the agent tool `devops_implement`. It SHALL drain the ledger once when the run ends, also when the run fails, reading only complete newline-terminated lines from a byte offset.

#### Scenario: Wrong devops form in the shell of the agent
- **WHEN** the shell of the agent records a `devops docs constructz` *(example)* usage error in the ledger under the scratch `home`, and the run ends
- **THEN** the job telemetry receives one `cli_usage_error` log record with `usage.caller="agent"`, `usage.agent_tool="devops_implement"`, and `usage.kind="unknown_command"`, and one `devops_cli_usage_error_total` increment

#### Scenario: A partial line
- **WHEN** the ledger holds one complete line and one line with no newline at the end of the run
- **THEN** the drain emits the complete line and leaves the partial line

### Requirement: Drop an unknown ledger field
The drain SHALL drop a ledger line that does not parse as a JSON object, holds a field not defined by `UsageErrorRecord`, or fails `UsageErrorRecord` validation, and SHALL count each dropped line.

#### Scenario: Ledger line with an unknown field
- **WHEN** the drain reads a ledger line with an extra field not defined on `UsageErrorRecord`
- **THEN** no usage-error telemetry is emitted for that line and the dropped count rises by one

### Requirement: Keep argument values out of the record
The forwarded usage-error record MUST hold only schema fields sanitized via CLI-name validation and MUST hold no argument value.

#### Scenario: Ledger line with an argument value
- **WHEN** the drain reads a ledger line whose `name` field holds an argument value that is not a valid CLI name
- **THEN** the emitted `cli_usage_error` log record sets `usage.name` to `<value>` and no field holds the argument value

### Requirement: implement-prompt-scopes-checks
The implement prompt SHALL tell the agent to run the narrowest command of the repository that covers its change, SHALL name no whole-suite target as a command to run, and SHALL leave the whole suite to the checks of the pull request (#8338).

#### Scenario: a small change in a repository with a large suite
- **WHEN** the agent reads step 4 of the implement prompt for a change of one file
- **THEN** the step tells it to run the narrowest covering command, and names neither `make test` nor `make lint`

### Requirement: Priority classes in k8s/devops
The repository SHALL define `PriorityClass` manifests `platform`, `service`, and `batch` in `k8s/devops/priorityclasses.yaml` ordered `platform` > `service` > `0` > `batch` with `preemptionPolicy: Never` on `batch`, set `priorityClassName: service` on Deployment `roadmap-service`, set `priorityClassName: batch` on CronJob `devops-cli-runner`, and set `podPriorityClassName: batch` on WorkflowTemplates `roadmap-stage` and `rag-ingest`.

#### Scenario: Kustomize build passes schemas and priority invariants
- **WHEN** `kubectl kustomize k8s/devops` is validated with `kubeconform`, `devops k8s lint k8s/devops`, and `tests/k8s/test_k8s_priority_classes.py`
- **THEN** all checks exit `0`

### Requirement: run-job calls the Kubernetes API through the client
`devops k8s run-job` and `devops roadmap implement --item` outside a runner SHALL read the CronJob, list the running Jobs and create the Job through `ClusterJobs` of the Kubernetes client. They SHALL read the pods and follow the log through it too. They SHALL start no kubectl process. Each `ClusterJobs` call SHALL have the connect bound of 5 seconds and the read bound of 10 seconds. The shared client configuration SHALL not change.

#### Scenario: A run starts no kubectl
- **WHEN** `run-job` runs with the Kubernetes API faked and the process edge faked
- **THEN** the Job is created and followed, and the process edge records no call

#### Scenario: The call bound
- **WHEN** `ClusterJobs` makes any call
- **THEN** the call passes `_request_timeout=(5.0, 10.0)`

### Requirement: run-job follows the newest pod until the deadline of the CronJob
The follow SHALL read the whole log of the newest pod of the Job by creation time, with no tail limit. Its read bound SHALL be the `activeDeadlineSeconds` of the CronJob plus 300 seconds. The start wait SHALL poll every 2 seconds for `--start-timeout` seconds until the container runs or ended. It SHALL not wait for the phase of the pod.

#### Scenario: A stage Job
- **WHEN** `run-job --template stage` follows a Job
- **THEN** the read bound of each log read is 11,100 seconds

#### Scenario: A pod that runs again
- **WHEN** the Job has an old pod that ended with 75 and a newer pod that ended with 0
- **THEN** run-job reads the log of the newer pod and exits with 0

#### Scenario: A container that does not start
- **WHEN** no pod runs the container within `--start-timeout`
- **THEN** run-job exits 1, names the container and the Job, and reads no log

#### Scenario: Secrets in the log
- **WHEN** a log line holds a secret
- **THEN** run-job writes the line with the secret masked

### Requirement: run-job reads the exit code of the pod that it streamed
The exit code SHALL come from the status of the container in the pod that run-job streamed. A newer pod that the Job made after the stream ended SHALL not change it. run-job SHALL read the status up to 10 times.

#### Scenario: A pod that replaces the streamed pod
- **WHEN** the streamed pod ended with 75 and the Job made a newer pod with no exit code after the stream ended
- **THEN** run-job exits with 75

### Requirement: run-job ends with exit 1 on a call error
A call of run-job can fail with a reply of the API server, a configuration error, a connection error or an `OSError`. Every `ClusterJobs` call SHALL raise `ClusterJobError` for each of these errors, with the error as the cause. Run-job SHALL print a message and exit 1 for each of them. A failure after the create SHALL name the Job, say that it can still run, and show the kubectl command that describes it.

#### Scenario: A stream that breaks
- **WHEN** the log stream raises a connection error after one line
- **THEN** run-job prints the line, prints a message that names the Job, and exits 1

#### Scenario: A silent API server
- **WHEN** a `ClusterJobs` call gets a read timeout of the client
- **THEN** it raises `ClusterJobError` with the timeout as its cause

#### Scenario: A refusal after the create
- **WHEN** the API server refuses the read of the pods after the create
- **THEN** run-job exits 1 and the message names the Job

#### Scenario: An API server that does not answer
- **WHEN** the read of the CronJob fails with a connection error
- **THEN** run-job exits 1 with a message and creates no Job

### Requirement: A refused call shows the Status message of the API server
When the API server refuses a `ClusterJobs` call with a `Status` body, the error SHALL hold the status, the reason and the body `message`. An admission denial or a quota refusal then shows its cause.

#### Scenario: An admission denial
- **WHEN** the create of the Job gets HTTP 403 with a `Status` message
- **THEN** the error and the output of run-job hold `HTTP 403 Forbidden` and that message

### Requirement: The dry run lists the Kubernetes API calls
`devops k8s run-job --dry-run -- ARGS` SHALL list the Kubernetes API calls of a run in order, each with its context, and the Job body under the create. It SHALL make no request.

#### Scenario: The plan matches the run
- **WHEN** a run whose pod ends at once is compared with its dry run
- **THEN** the calls of the run equal the listed calls, in order

### Requirement: Each program that a roadmap step requires is a tool of the image
`RUNNER_TOOLS` SHALL hold each program that a module of `src/devops_cli/roadmap/steps/` passes to `require_binary` as an image tool, with source `base`, `devtools` or `project`. A Service step runs in the runner image with no setup of a checkout, so a program of source `checkout` or a program in `NOT_IN_RUNNER` does not meet this requirement. The docs-audit step needs `rumdl` and `vale`, and the pages-health step needs `lychee`.

#### Scenario: A step requires a program that is not a tool of the image
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_runner_tools.py` runs, and a module of `roadmap/steps` calls `require_binary` with a program that is not in `IMAGE_TOOLS`
- **THEN** the test `test_each_program_that_a_step_requires_is_a_tool_of_the_image` fails and names the program with the file and line of each call

#### Scenario: The smoke stage checks the programs of the steps
- **WHEN** the stage `runner-smoke` of `smoke.Dockerfile` runs `python -m devops_cli.roadmap.runner_tools` on the runner image
- **THEN** the check runs `rumdl --version`, `vale --version` and `lychee --version`, and the build fails when one of them is missing or exits with a status other than 0

### Requirement: Only the agent of an infra row mounts the infra SSH key
For the rows `infra-plan` and `infra-apply` only, `runner_job` SHALL add a writable `emptyDir` volume `ssh-dir` mounted at `/home/devops/.ssh` in `agent`, add Secret `infra-ssh-key` (`defaultMode` `0400`, `optional: true`) mounted read-only as `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` in `agent`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519` on `agent`. CronJob `devops-cli-runner` and the Job of every other row SHALL hold none of these.

#### Scenario: The infra SSH key on the infra rows
- **WHEN** a test builds the Job of `infra_plan_unit` and of `infra_apply_unit` with `runner_job`
- **THEN** only the container `agent` mounts `ssh-dir` (`emptyDir`) at `/home/devops/.ssh` and volume `infra-ssh-key` (`defaultMode` `0400`, `optional: true`) read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519`, and only `agent` sets `ANSIBLE_SSH_PRIVATE_KEY_FILE`

#### Scenario: No key on another row
- **WHEN** a test builds the Job of a docs-audit, an implement, a fix-checks and a fix-conflict unit with `runner_job`, and `kubectl kustomize k8s/devops` renders CronJob `devops-cli-runner`
- **THEN** no volume, no mount and no variable of `ssh-dir` or `infra-ssh-key` is in the Job or in the CronJob

### Requirement: The policy admits the infra SSH key volume on agent of an infra row
The policy SHALL admit the `emptyDir` volume `ssh-dir` mounted at `/home/devops/.ssh` and the Secret volume `infra-ssh-key` mounted read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` on `agent` only, and only on a Job whose pod component is `roadmap-infra-plan` or `roadmap-infra-apply`. It SHALL refuse either volume or mount on `prepare` or `publish`, on a Job of any other row, any other `subPath`, and any other Secret volume.

#### Scenario: The infra SSH key volume
- **WHEN** a Job of an infra row mounts `ssh-dir` at `/home/devops/.ssh` and Secret `infra-ssh-key` read-only with `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` on `agent`
- **THEN** no rule refuses it, and a Job that mounts either on `prepare` or `publish`, a Job of another row that holds either volume or mount, or a mount with any other `subPath` is refused

### Requirement: The policy admits the SSH key path only on agent of an infra row
The policy SHALL admit `ANSIBLE_SSH_PRIVATE_KEY_FILE` with the value `/home/devops/.ssh/id_ed25519` only on `agent` and only on a Job of the row `infra-plan` or `infra-apply`, and SHALL refuse the name with another value, on `prepare` or `publish`, or on a Job of another row.

#### Scenario: The SSH key path
- **WHEN** a Job of an infra row sets `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519` on `agent`
- **THEN** the policy admits it, and a Job that sets it on `prepare` or `publish`, with another value, or on a Job of another row, is refused

### Requirement: The pod of an infra row has the SSH egress
The runner Job of the row `infra-plan` or `infra-apply` SHALL carry the pod label `roadmap.devops-cli/egress: infra-ssh`, and the runner Job of every other row SHALL NOT. NetworkPolicy `runner-infra-ssh-egress` SHALL select the runner pods with that label and SHALL admit the destination and TCP port 22 of policy `infra-ssh-egress`. The admission policy SHALL admit the label only with the value `infra-ssh` and only on a Job whose row is `infra-plan` or `infra-apply`.

#### Scenario: The label of the infra rows
- **WHEN** a test builds the Job of `infra_plan_unit`, of `infra_apply_unit` and of a docs-audit unit with `runner_job`
- **THEN** the pods of the two infra rows carry `roadmap.devops-cli/egress: infra-ssh` and the pod of the docs-audit row carries no such label

#### Scenario: The policy of the egress
- **WHEN** `uv run devops k8s lint k8s/devops` renders `k8s/devops/networkpolicy-infra.yaml`
- **THEN** policy `runner-infra-ssh-egress` selects the runner pods with the label and allows TCP port 22 to the destination of `infra-ssh-egress`, and no policy gives that egress to another runner pod

#### Scenario: The label on another row
- **WHEN** a Job of the row `docs-audit`, or a Job with the label value `other`, carries the label `roadmap.devops-cli/egress`
- **THEN** the admission policy refuses the Job and names the rule

### Requirement: A lost run of a runner Job gets its next attempt only from its row
A runner Job SHALL run its pod once, with `backoffLimit: 0` and no `podFailurePolicy`, because its `publish` can write to GitHub. `docs/SERVICE_PATTERNS.md` (rule RL4) and `docs/CLUSTER.md` (Runner Jobs, **A lost run**) SHALL say that a lost run gets a new Job only from the row of its job, and SHALL say which row gives none.

#### Scenario: A pod that a preemption stopped
- **WHEN** the scheduler preempts the pod of a runner Job
- **THEN** the Job fails with no new pod, and the row of the job decides whether a new Job starts

#### Scenario: The rows that start a new Job
- **WHEN** a person reads **A lost run** in `docs/CLUSTER.md`
- **THEN** it names `implement` by the stop of the kind `job` with the action `retry`, `fix-checks` and `fix-conflict` by the outcome `none`, `docs-audit` by the weekly CronWorkflow, or by the next push after its Job is gone (the Job name depends on the repository alone and the Job keeps it for 24 h), and `infra-plan` by the next head

#### Scenario: The row that starts none
- **WHEN** a person reads **A lost run** in `docs/CLUSTER.md`
- **THEN** it says that `infra-apply` gets no new attempt, because a lost run leaves its node cordoned

#### Scenario: The documents agree with the admission policy
- **WHEN** a person reads rule RL4 and the admission policy `roadmap-service-jobs`
- **THEN** RL4 names no `podFailurePolicy` for a runner Job, and the policy refuses one

### Requirement: The policy pins every worker count entry of the agent of a runner Job
The resources rule of the admission policy `roadmap-service-jobs` SHALL refuse a runner Job whose `agent` container holds any entry named `PYTEST_XDIST_AUTO_NUM_WORKERS` with a value other than the CPU limit of that container. The rule SHALL still require the entry.

#### Scenario: A duplicate runner worker count is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/runner-dup-xdist.yaml` *(example)* for a runner Job whose `agent` container holds `PYTEST_XDIST_AUTO_NUM_WORKERS` with the value 4 and then 64, and runs the same command on `.data/agent/scratch/runner-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the resources rule, and admits the base Job

### Requirement: The infra host-key scan writes known_hosts before Ansible
`devops infra plan` and `devops infra apply` SHALL scan each in-service inventory host with `ssh-keyscan` bounded by `DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`, keep lines of other hosts, replace stale lines of scanned hosts once, and write `known_hosts` with mode `0600` before Ansible runs. When a host of the run gives no key, the scan SHALL raise `InfraReadError` naming the host and write no `known_hosts` file.

#### Scenario: Scan writes host keys and fails on absent key
- **WHEN** `tests/infra/test_host_keys.py` runs `write_known_hosts` with a fake `ssh-keyscan` and runs `devops infra plan` and `devops infra apply`
- **THEN** `known_hosts` holds the scanned keys with mode `0600` before each Ansible run, preserves non-inventory hosts, and raises `InfraReadError` without writing a file when a host of the run returns no key

### Requirement: The infra-drift Workflow has the same SSH mount
The `infra-drift` WorkflowTemplate SHALL mount writable `emptyDir` `ssh-dir` at `/home/devops/.ssh`, mount key `id_ed25519` of Secret `infra-ssh-key` read-only as `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519`.

#### Scenario: The infra-drift WorkflowTemplate manifest is valid
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `tests/infra/test_host_keys.py` run
- **THEN** both pass and confirm the `ssh-dir` and `subPath: id_ed25519` mounts on `k8s/devops/workflowtemplate-infra-drift.yaml`

### Requirement: The admission policy admits the brain private rules source

ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit a Service Job pod whose projected volume `config` holds the two existing ConfigMap sources and a third ConfigMap source named `brain-private-rules`.

#### Scenario: Third source named brain-private-rules

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with the third source `brain-private-rules` in volume `config`
- **THEN** the policy admits the Job with no refusal

#### Scenario: The changed policy manifest validates

- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** both commands exit 0

### Requirement: The admission policy refuses another third source or a fourth source

The policy SHALL refuse a Service Job pod whose projected volume `config` holds a third ConfigMap source with any name other than `brain-private-rules`, and SHALL refuse a fourth projected source in that volume.

#### Scenario: Third source with another name

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with a third ConfigMap source named `other-rules` in volume `config`
- **THEN** the policy refuses the Job with reason Forbidden and the volume rule message

#### Scenario: A fourth source

- **WHEN** `uv run pytest tests/k8s -k brain_private_rules` evaluates the policy expressions against a Service Job pod with a fourth projected source in volume `config`
- **THEN** the policy refuses the Job with reason Forbidden and the volume rule message

### Requirement: The runner Job builder keeps two sources when the path is unset

The Service Job builder SHALL keep the projected volume `config` with its existing two ConfigMap sources when `roadmap.brain.private_rules_path` is unset.

#### Scenario: Private rules path is unset

- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a runner Job with `roadmap.brain.private_rules_path` unset
- **THEN** volume `config` has exactly `devops-cli-config` and `devops-cli-config-overrides` and no `brain-private-rules` source

### Requirement: Non-stage Service Job refuses component roadmap-brain
The pod label rule of `k8s/devops/roadmap-service/admissionpolicy.yaml` SHALL refuse `app.kubernetes.io/component: roadmap-brain` on a non-stage Service Job, and its message SHALL name `roadmap-brain`.

#### Scenario: A non-stage Job with component roadmap-brain
- **WHEN** A non-stage Job created by `system:serviceaccount:devops:roadmap-service` sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-brain`.
- **THEN** The admission policy refuses the Job and the message names `roadmap-brain`.

### Requirement: The implement agent collects orphans in an Argo step
The container of the template `agent` of WorkflowTemplate `roadmap-implement` SHALL start `devops` under `tini -s`, because PID 1 of an Argo step is `argoexec`, which collects at most one ended process each second.

#### Scenario: A command of the agent leaves many orphans
- **WHEN** the commands of the agent leave more than one orphan each second, and the orphans end
- **THEN** `tini` collects each orphan, and the task count of the pod does not grow with the count of the orphans

#### Scenario: The template loses the subreaper
- **WHEN** the command of the container is not `tini -s -- devops`
- **THEN** a manifest test fails

### Requirement: The runner tools table holds a scanner only for a step of the gate
Each binary of the analyzer table of the review SHALL be a decided program of the runner: an entry of `RUNNER_TOOLS` when a hook or a job of the gate runs it, and an entry of `NOT_IN_RUNNER` with the reason when none does. `NOT_IN_RUNNER` SHALL hold Bandit, Semgrep, Pluto and golangci-lint, because a review in a runner pod starts no scanner (ADR 0081).

#### Scenario: Each analyzer binary has a decision
- **WHEN** `test_a_scanner_of_a_review_is_a_runner_tool_only_for_a_step_of_the_gate` in `tests/roadmap/test_roadmap_runner_tools.py` reads `STATIC_ANALYZERS` and the two tables
- **THEN** each binary is in one of the two tables, and `NOT_IN_RUNNER` holds only `bandit`, `golangci-lint`, `pluto` and `semgrep` of them

### Requirement: The runner Job builder adds the brain private rules to volume config
The Service Job builder SHALL add a third projected ConfigMap source named `brain-private-rules` to volume `config` of a runner Job only when `roadmap.brain.private_rules_path` is set.

#### Scenario: Private rules path is set
- **WHEN** `uv run pytest tests/k8s/test_k8s_cluster_job.py -k brain_private_rules` builds a runner Job with `roadmap.brain.private_rules_path` set
- **THEN** the generated Job has the third source `brain-private-rules` in volume `config`, volume `config` mounts read-only at `/config` in each container so the file appears at the configured path under `/config`, and the admission policy admits the Job

### Requirement: The implement prompt forbids unmeasured values
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to write no measured value, date or command output that no command of the run printed and that the task text does not give. It SHALL NOT forbid a value that the agent decides, such as a constant.

#### Scenario: A task asks for a live value
- **WHEN** a task asks for a measured value that no command of the run printed and that the task text does not give
- **THEN** the agent writes no such value

### Requirement: The implement prompt stops when a task needs an unreachable service
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to leave the task box empty, not archive the change, and name the command and its error in the last message when a task needs a service that the pod cannot reach.

#### Scenario: A task needs a service outside the pod
- **WHEN** a task needs a service that the pod cannot reach
- **THEN** the agent leaves the task box empty, does not archive the change, and names the command and its error in its last message

### Requirement: A host outside the run cannot stop the host-key scan
The hosts of a run are the hosts of its plays under the limit, and for an apply the hosts of the saved plan. Another in-service host that gives no key SHALL NOT stop `devops infra plan` or `devops infra apply`. The scan SHALL keep the lines of that host in `known_hosts` and log a warning that names it.

#### Scenario: A host outside the limit gives no key
- **WHEN** `ssh-keyscan` of `node-1` fails, and a test runs `devops infra plan` and `devops infra apply` with the limit `node-3`
- **THEN** both exit 0, and a plan with no limit exits 1 and names `node-1`

#### Scenario: A host of the limit gives no key
- **WHEN** a test saves a plan with the limit `node-3`, `ssh-keyscan` of `node-3` then fails, and the test runs the apply of that plan and a new plan with the same limit
- **THEN** both exit 1 and name `node-3`

### Requirement: The runner image holds Kilo
The runner image SHALL hold `kilo`, which the stage Job starts, and `RUNNER_TOOLS` SHALL name it as a tool of the image.

#### Scenario: The smoke test of the runner image
- **WHEN** `python -m devops_cli.roadmap.runner_tools` runs in the built runner image
- **THEN** `kilo --version` exits 0, and the command exits 1 and names `kilo` when the image does not hold it

### Requirement: The implement prompt keeps a plan pull request inside the plan
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL name a plan pull request
as a kind of task of its own. It SHALL tell the agent that the pull request holds only a plan, that
the agent repairs only the files of its change folder, and that it implements nothing, ticks no
task and archives nothing. It SHALL say that the rule to tick each task and archive the change is
for a change that the agent implements.

#### Scenario: A plan pull request
- **WHEN** the agent reads the implement prompt for a plan pull request
- **THEN** step 3 tells it that the pull request holds only a plan, to repair only the files of the
  change folder, to implement nothing, to tick no task and to archive nothing, and step 5 says that
  it is for a change that the agent implements
