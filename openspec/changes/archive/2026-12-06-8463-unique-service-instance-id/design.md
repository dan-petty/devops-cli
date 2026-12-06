# Design

## Decisions

- **Inject per-Job `service.instance.id=<job-name>` in `RunnerUnit.env` and `cluster_jobs.py::_job_env` using `otel_instance_env(name)`**: Both `RunnerUnit.launch` and `devops k8s run-job` (`execute_job`) already supply per-Job environment dictionaries merged into `build_job(...)` across every container (including all phase containers `prepare`, `agent`, and `publish`). Sharing `otel_instance_env(name)` in `src/devops_cli/k8s/cluster_job.py` alongside `stage_job_env` keeps plain-env formatting identical across stage, runner, and ad-hoc Jobs and complies with `roadmap-service-jobs` CEL rules.
- **Set `<host>-<pid>` fallback in `OTelTelemetryClient` when `OTEL_RESOURCE_ATTRIBUTES` is unset**: Sequential or concurrent CLI runs on the same host get disjoint `service.instance.id` values without affecting Pods or Jobs that set `OTEL_RESOURCE_ATTRIBUTES` (where `OTELResourceDetector().detect()` overrides code defaults).
- **Keep `service.instance.id=devops-cli-job` in CronJob templates as fallback**: Unoverridden runs still retain a stable fallback value in git, while Job creators override it per Job instance.
- **Account for series cardinality growth**: Separating `N` writers per day increases Prometheus cardinality by `(N - 1) * series_per_writer` (`#8023`). Named writers measured on `2026-12-06`: `roadmap-implement`, `roadmap-fix-checks`, `roadmap-fix-conflict`, `devops-cli`, `devops-cli-rag-ingest`, `roadmap-stage`, `roadmap-service`, `roadmap-docs`, `roadmap-resolve`, `roadmap-split`.

## Rejected alternatives

- **Injecting `OTEL_RESOURCE_ATTRIBUTES` inside `build_job()` unconditionally**: Would override callers calling `build_job()` directly and break unit tests that assert exact template vs built container env lists.
- **Keep shared `service.instance.id=devops-cli-job` across concurrent Jobs**: Causes `delta_to_cumulative` in the OTel collector to drop overlapping deltas (`delta.ErrOutOfOrder`), observed at `8.0056` dropped points in 24h.
- **Remove `OTEL_RESOURCE_ATTRIBUTES` from CronJob templates completely**: Would cause unoverridden CronJob pods to fall back to `<pod>-<pid>` unnecessarily instead of retaining a predictable fallback documented in git.
