# Tasks

## 1. Fail-first tests

- [x] 1.1 Write failing tests for runner Job per-phase `service.instance.id`, `devops k8s run-job` per-Job `service.instance.id`, and `<host>-<pid>` CLI fallback in `tests/k8s/test_k8s_cluster_job.py`, `tests/commands/k8s/test_k8s_run_job.py`, and `tests/telemetry/test_telemetry.py`
  - Verification: `$ uv run pytest -n 0 -q tests/k8s/test_k8s_cluster_job.py tests/commands/k8s/test_k8s_run_job.py tests/telemetry/test_telemetry.py -k "test_two_runner_jobs_carry_distinct_instance_ids_on_every_phase_container or test_two_run_jobs_carry_distinct_instance_ids or test_a_workstation_metric_resource_names_its_host_as_the_instance or test_two_processes_on_one_host_send_distinct_instance_ids"`

## 2. Implementation & Documentation

- [x] 2.1 Add `otel_instance_env` in `src/devops_cli/k8s/cluster_job.py`, wire into `stage_job_env`, `RunnerUnit.env` (`src/devops_cli/roadmap/job_launcher.py`), and `_job_env` (`src/devops_cli/commands/k8s/cluster_jobs.py`), set `<host>-<pid>` in `src/devops_cli/telemetry/tracer.py`, and update CronJob comments and `src/devops_cli/docs/generator.py` (`docs/TELEMETRY.md`)
  - Verification: `$ uv run devops docs generate && uv run pytest -n 0 -q tests/telemetry/ tests/k8s/test_k8s_cluster_job.py tests/commands/k8s/test_k8s_run_job.py tests/roadmap/test_roadmap_fix_checks_row.py tests/docs/test_docs.py`
