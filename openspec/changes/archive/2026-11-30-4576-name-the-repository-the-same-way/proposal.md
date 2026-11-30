# Proposal

## Why

The logs, the metrics and the traces of the roadmap Service name a repository in different ways: the router's delivery line carries the GitHub spelling of the repository, traces use `service.repo`, and the `repo` label of a Service metric keeps the spelling of `service.repos`. One Grafana variable cannot filter the three signals for one repository with one value (#4576).

The Loki stream label `repo` for a unit pod was part of this item. On 2026-11-26 the log label setting moved to the infrastructure repository, so it is the follow-up `dan-petty/homelab#270` and this change does not carry it.

## What Changes

- Add `src/devops_cli/telemetry/repo_context.py` with `current_repo`, `repo_scope` and `RepoContextFilter`, and export the three names from `src/devops_cli/telemetry/__init__.py`.
- Attach `RepoContextFilter` to the `json` handler of `service_log_config` in `src/devops_cli/server/json_logs.py`, beside the trace filter.
- Write the router's delivery record inside `repo_scope` in `src/devops_cli/server/routes/webhooks.py`, so the record holds the casefolded key of the delivery's repository and not the GitHub spelling.
- Set the repository scope around each round of `RepoWorker` in `src/devops_cli/server/service.py`, and give the `service.job` span and the `service.scoped` span the OpenTelemetry VCS attributes in place of `service.repo`.
- Hold `service.repos` as casefolded `RepoRef` keys in `ServiceManager`, prime the Service counters from that set, give a `RepoWorker` round the key or `other` through `RepoRef.metric_value`, and give the two `repo` labels of the webhook route the casefolded key.
- Add `check_the_router_deployment_carries_no_repository_annotation` to `tests/gate/k8s_checks/roadmap_service.py`, so the `k8s` row fails when the router Deployment `roadmap-service` carries the repository annotation. The check renders the product base `k8s/devops`, as the checks beside it do.
- Document the repository value of the logs, the metrics and the traces in `docs/TELEMETRY.md`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-logs`: A Service log line names the repository of its work
- `repository-names`: A round span names its repository with the VCS attributes, A Service metric names its repository by the casefolded key
- `monitoring-collectors`: The router pod keeps its stream labels

## Impact

- Code: `src/devops_cli/telemetry/repo_context.py`, `src/devops_cli/telemetry/__init__.py`, `src/devops_cli/server/json_logs.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/server/service.py`
- Tests: `tests/telemetry/test_repo_context.py`, `tests/server/test_service_log_trace_ids.py`, `tests/server/test_server_service.py`, `tests/telemetry/test_service_counter_series.py`, `tests/gate/k8s_checks/roadmap_service.py`
- Documents: `docs/TELEMETRY.md`

## Feasibility

- The probe says "The path `src/devops_cli/telemetry/logging_bridge.py` is a file of the staging commit.", and the module holds the filter that the issue names as the pattern of the change: `class TraceCorrelationFilter(logging.Filter):` and `def filter(self, record: logging.LogRecord) -> bool:`.
- The probe says "The path `service.repo` is no file of the staging commit. No commit in the history deleted or renamed it.", so `service.repo` is a span attribute and not a path; the plan replaces it on the round spans of `src/devops_cli/server/service.py`, where `src/devops_cli/server/service.py:684:"service.repo": self.repo,` sits, with the VCS attributes.
- `read_file` on `src/devops_cli/server/json_logs.py` shows `src/devops_cli/server/json_logs.py:93:"filters": {"trace": {"()": TraceCorrelationFilter}},` and `src/devops_cli/server/json_logs.py:95:"json": {"class": JsonLogStreamHandler, "formatter": "json", "filters": ["trace"]}`, so one filter entry and one handler list take the repository filter, and the entry line reads `"filters": {"trace": {"()": TraceCorrelationFilter}},`.
- `read_file` on `src/devops_cli/server/json_logs.py` shows `src/devops_cli/server/json_logs.py:14:CONTEXT_LOG_KEYS: Final[tuple[str, ...]] = (` with `repo` as its first key, so the formatter writes a `repo` attribute of a record, and `src/devops_cli/server/json_logs.py:84:name: {"handlers": ["json"], "level": numeric_level, "propagate": False}` shows that the `devops_cli` logger does not propagate, so a filter on the root logger would miss its records.
- `read_file` on `src/devops_cli/server/routes/webhooks.py` shows `src/devops_cli/server/routes/webhooks.py:467:"repo": self.repo,` inside `src/devops_cli/server/routes/webhooks.py:452:def conclude(self, outcome: str) -> None:`, so the delivery record already writes `repo` with the GitHub spelling, and the gap of the issue is the casefolded key.
- `read_file` on `src/devops_cli/github/repo_ref.py` shows the constants and methods that the plan relies on: `OTHER_REPOSITORY: Final[str] = "other"` at line 36, `def metric_value(self, configured: Collection[RepoRef]) -> str:` at line 219 and `def span_attributes(self) -> dict[str, str]:` at line 225. The module is on `origin/main`.
- `search_code` for `roadmap.devops-cli/repository` finds `REPOSITORY_ANNOTATION` in `src/devops_cli/k8s/cluster_job.py:52`, and the annotation is written by #4558 (closed). No committed manifest under `k8s/` carries it, so the router Deployment carries none today.
- `applied_documents(DEVOPS_DIR)` in `tests/gate/k8s_checks/roadmap_service.py` renders the product base `k8s/devops` from the checkout, the same call that the checks beside it use. The directory `k8s/monitoring/` does not exist on `origin/main`, so the plan names no monitoring file.
- No other function that the plan calls needs a checkout, a client or a network: `RepoRef`, `RepoRef.metric_value`, `RepoRef.span_attributes`, `repo_scope` and `RepoContextFilter` read and set values in memory, and the class `RepoRef` holds `return self.display.casefold()` as its `key` property.
- Each verify runs `uv`, `devops`, `python` and `pytest` from the runner image with the failure class `test`, and `uv run devops ci --check --only k8s` also runs `kubectl` from the image; no program of the plan is `NOT_IN_RUNNER`, and the pod settings that apply are readOnlyRootFilesystem: true, runAsNonRoot: true, allowPrivilegeEscalation: false, capabilities.drop: ALL and seccompProfile: RuntimeDefault.
- The first checks that the implementation runs against the real system are `uv run devops ci test tests/telemetry/test_repo_context.py`, `uv run devops ci test tests/server/test_service_log_trace_ids.py`, `uv run devops ci test tests/server/test_server_service.py`, `uv run devops ci test tests/telemetry/test_service_counter_series.py`, `uv run devops ci --check --only k8s` and `uv run devops ci docs`; each runs offline from the image with no network, no cluster and no model call.
- The capability `monitoring-collectors` exists on the living specs and holds no requirement for the router pod, so its one requirement is `added`.

## Existing Tool Considered

OpenTelemetry semantic conventions (Apache-2.0) cover the VCS span attributes. The project writes the log-record filter, the context variable and the bounded metric label itself: about 200,000 tokens and 2 hours to build, about 5,000 tokens a month to keep, and about 20,000 tokens to fix. The change deletes no internal code.

## Dependencies

- #4558 (closed): it writes the pod annotation `roadmap.devops-cli/repository` from `RepoRef.key` on the Service Job and the pod template of a repository's unit of work.
- #4533 (closed): it added `src/devops_cli/github/repo_ref.py` with the casefolded `key` that this change writes into the logs, the metrics and the traces.
- `dan-petty/homelab#270`: the Loki stream label `repo` for a unit pod, from the pod annotation, in the infrastructure repository.
