# Tasks

## 1. The template and the policy

Kind: other. Manifests.

- [x] 1.1 Give CronJob `roadmap-stage` the init containers `prepare` and `agent` and the container `publish`
  - Verification: `$ kubectl kustomize k8s/devops`
- [x] 1.2 Let the policy `roadmap-service-jobs` admit the three containers for a stage Job and pin their rules
  - Verification: `$ kubectl apply --dry-run=server -f <the rendered CronJob and policy>`

## 2. The Service reads the new Job

Kind: behavior. Code.

- [x] 2.1 Read the log of a stage pod by its shape, and select the result lines of `prepare` and `publish`
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_run_job.py tests/roadmap/stage/test_roadmap_stage_submit.py`

## 3. Documents

Kind: other. Documents.

- [x] 3.1 Update CLUSTER.md, the stage document and the specs
  - Verification: `$ uv run devops docs check`
