# runner-job-sizes Specification

## Purpose

Keep runner Job CPU and memory sizes in suspended CronJob manifests rather than in Python code.

## Requirements

### Requirement: No runner size table in code
The implement size module SHALL hold no CPU or memory table for runner Jobs.

#### Scenario: The size module has no table
- **WHEN** `tests/roadmap/implement/test_roadmap_implement_size.py` imports `devops_cli.roadmap.implement.implement_size`
- **THEN** the module exposes no `RUNNER_SIZES` tuple and no `RunnerSize` class.

### Requirement: Service reads resources from the chosen CronJob template
The Service SHALL select the runner CronJob template by `ServiceRow` and preserve the `agent` container resources from that template.

#### Scenario: Each row uses its template resources
- **WHEN** `runner_job` builds a Job from a template for `DOCS_AUDIT`, `FIX_CONFLICT`, `REVIEW`, `INFRA_PLAN`, or a default row
- **THEN** the Job selects `devops-cli-runner-docs-audit`, `devops-cli-runner-fix-conflict`, `devops-cli-runner-infra-plan`, or `devops-cli-runner`, keeps its `agent` resources, and sets `PYTEST_XDIST_AUTO_NUM_WORKERS` to the template CPU request.

### Requirement: CronJob templates and admission policy stay aligned
The admission policy `roadmap-service-jobs` SHALL admit each CPU and memory pair in the four rendered CronJob templates under `k8s/devops/runner-sizes/` and refuse unlisted sizes, mismatched limits, and mismatched worker counts.

#### Scenario: Policy matches the four templates
- **WHEN** `tests/k8s/test_roadmap_service_jobs_policy_size.py` evaluates the CEL size rule against Jobs built from the four templates
- **THEN** all four sizes are admitted, unlisted sizes are refused, and all four templates plus the policy carry `argocd.argoproj.io/sync-wave: "-1"`.

### Requirement: Each runner template runs its phases in order
Each rendered CronJob template under `k8s/devops/runner-sizes/` SHALL hold the init containers `prepare` and `agent` in this order and the container `publish`.

#### Scenario: A size patch keeps the order
- **WHEN** `kubectl kustomize` renders `docs-audit`, `fix-conflict` and `infra-plan` of `k8s/devops/runner-sizes/`
- **THEN** the first init container is `prepare`, the second is `agent`, and the API server admits the Job that `runner_job` builds from the render
