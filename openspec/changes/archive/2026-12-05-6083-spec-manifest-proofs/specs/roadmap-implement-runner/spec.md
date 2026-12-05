## MODIFIED Requirements

### Requirement: The release publishes the runner image
The release SHALL build the `runner` target of `Dockerfile` one time, push it by digest as `ghcr.io/<repository>/runner`, run the smoke test on that digest, scan it with Trivy for HIGH and CRITICAL findings, attest its provenance, and tag the attested digest with the release tag and `latest`. `ci.yml` SHALL build, smoke-test and scan the same target on a pull request, push nothing, and run only when image content changed.

#### Scenario: The release workflow is read
- **WHEN** a person reads the `Runner Image` jobs of the first release after the merge with `uv run devops gh run view <run_id> --log`
- **THEN** `Build` pushed one digest, `Verify` started and scanned that digest, and `Attest & Tag` attested it and put the release tag and `latest` on it

#### Scenario: The pull request check is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual` validates `.github/workflows/ci.yml`
- **THEN** the workflow validates cleanly with `target: runner`, `push: false`, `load: true`, and change-gated image build steps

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

### Requirement: The Service creates Jobs through a narrow Role
ServiceAccount `roadmap-service` SHALL be the account of the Service pod. A Role in namespace `devops` SHALL allow `create`, `get`, `list` and `patch` on `jobs`; `get` on `cronjobs` named `devops-cli-runner` and on `deployments` named `roadmap-service`; `list` on `pods`; `get` on `pods/log`; and nothing else. A RoleBinding SHALL bind the Role to the account only. The Service pod SHALL mount a projected token with `expirationSeconds` 3600. The pods of Jobs SHALL keep no token.

#### Scenario: The manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get role,rolebinding,deployment/roadmap-service -o yaml` runs
- **THEN** the Role holds those rules, the RoleBinding names one subject, `roadmap-service` mounts a 3600-second projected token with `automountServiceAccountToken: false`, and Job CronJobs mount no token

### Requirement: Only the Service pod may reach the API server
A NetworkPolicy SHALL admit egress of the pods labeled `app.kubernetes.io/name=roadmap-service` to TCP 6443 through an `ipBlock` that excludes `169.254.169.254/32`. No policy SHALL admit a Job pod to port 6443. The Job pods SHALL keep the egress of `devops-default-perimeter-egress`: DNS, the gateway on 4000, the cache on 6379, the OTLP collector on 4318 and public HTTPS.

#### Scenario: The policies are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get networkpolicy -o yaml` runs
- **THEN** the `roadmap-service` egress policy holds one rule to port 6443 excluding the metadata address, and no other namespace policy opens port 6443

### Requirement: An admission policy covers only the Jobs of the Service
A ValidatingAdmissionPolicy and a binding SHALL apply to `CREATE` and `UPDATE` of `batch/v1` `jobs` in namespace `devops`, with `failurePolicy: Fail` and the actions `Deny` and `Audit`. A match condition SHALL limit the policy to the user `system:serviceaccount:devops:roadmap-service`, which is the subject of the RoleBinding `roadmap-service-jobs`. The expressions SHALL use only standard CEL.

#### Scenario: The scope is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops`
- **THEN** the policy covers `CREATE` and `UPDATE` of `jobs`, binds namespace `devops` with `failurePolicy: Fail` and actions `Deny` and `Audit`, and matches the RoleBinding subject

#### Scenario: Another identity
- **WHEN** the policy is evaluated for a Job that breaks a rule, made by the CLI user, Argo CD or the CronJob controller
- **THEN** the match condition is false, so the policy does not refuse the Job

### Requirement: The runner Job bounds the workers of the test runner to its CPU limit
The container `agent` of CronJob `devops-cli-runner`, which runs the tests of a step (#3700), SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit. `pytest-xdist` counts the CPUs of the node, not the CPU limit of the pod, so without the variable a test run starts one worker for each CPU of the node.

#### Scenario: The variable
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get cronjob devops-cli-runner -o yaml` runs
- **THEN** `PYTEST_XDIST_AUTO_NUM_WORKERS` in container `agent` equals its CPU limit

### Requirement: The local hooks run only programs that the runner image holds
Each `language: system` hook of `.pre-commit-config.yaml` SHALL start with `uv run`, and the tool that it runs SHALL be a dev dependency of the lock (`ast-grep-cli`, `devops`) or a program of `RUNNER_TOOLS` (`openspec`). The `pre-commit` package SHALL be a dev dependency of the lock. The hook environments SHALL be fetched at run time into the home volume, because the perimeter admits public HTTPS.

#### Scenario: A hook that needs another program
- **WHEN** a fixture pre-commit config has a local hook with the entry `vale`
- **THEN** `tests/roadmap/test_roadmap_runner_tools.py` rejects the config and names the hook and the program

#### Scenario: The config as it is
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` and `uv run pre-commit run uv-lock-check --all-files --hook-stage manual` pass alongside `RUNNER_TOOLS`
- **THEN** every local hook validates cleanly
