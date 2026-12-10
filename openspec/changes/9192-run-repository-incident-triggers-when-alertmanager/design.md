# Design

## Context

The incident triggers of the Service live in one function, `run_incident_job` (`src/devops_cli/roadmap/incident.py:568-638`). It evaluates two groups:

- The cluster-wide triggers, Alertmanager alerts and SLO budgets, which `include_global_triggers` gates (`incident.py:588-596`).
- The required-check and revert-commit triggers of one repository, which nothing gates (`incident.py:598-603`).

`_run_incident_adapter` (`src/devops_cli/roadmap/run.py:1249-1273`) makes the first repository of `service.repos` the only caller of the first group. So the row that holds the repository triggers of dan-petty/devops-cli is also the row that reads Alertmanager, and a refused read ends it before the triggers run.

The pieces that the change builds on:

- `DEFAULT_DUE_TABLE` (`run.py:1462`) holds 19 rows. Each row has its own entry in `schedule.json`, its own series in `devops_cli_service_jobs_total` and its own entry in the FailureLedger, which suspends and probes each row by itself (`_execute_due_rows`, `run.py:2294-2394`).
- `service_lanes` (`run.py:1467`) gives each row a lane of its own by default, and `prime_service_counters` (`src/devops_cli/server/counter_series.py:73-159`) primes the counters of each lane, so a new row needs no counter code.
- `_run_redeliver_adapter` (`run.py:1196-1221`) is the pattern of a row that one repository runs: `repos = load_settings().service.repos`, then `if repos and repo != repos[0]: return JobOutcome()`.
- `build_stub_table` (`run.py:1703-1761`) keeps a row only when its map entry is true, so a row with no entry is in every stub table and every test that builds one would run it.
- `docs/CLUSTER.md:60` (item 17) lists the rows that call no model, in the order of the table.

## Goals / Non-Goals

**Goals:**

- A failed Alertmanager read fails only the row that reads Alertmanager.
- The `incident` row of each repository evaluates its required-check and revert-commit triggers in every round, whatever Alertmanager answers.
- The cluster-wide triggers run once in a round and file no duplicate signal.
- One setting, `roadmap.incident`, sets the mode, the URL, the thresholds and the interval of both rows.

**Non-Goals:**

- The ingress rule of namespace `monitoring`, which is in dan-petty/homelab. This change edits three comments of manifests and no manifest key.
- #8872, which moves the reader of the cluster state to `roadmap.incident.env_tree_repo`.
- A retry, a circuit breaker or a fallback around the Alertmanager read.
- A second interval setting for the cluster row.

## Decisions

### 1. The row `incident_cluster` holds the cluster-wide triggers

`NO_MODEL_ROWS` (`run.py:1385-1390`) gains a row beside `incident`:

```python
    JobRow(
        name="incident",
        cadence=attrgetter("incident"),
        runner=_run_incident_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="incident_cluster",
        cadence=attrgetter("incident"),
        runner=_run_incident_cluster_adapter,
        first_run_due=True,
    ),
```

Both rows read `roadmap.incident` for the mode, the URL, the thresholds and the interval, so a person sets one section. `first_run_due=True` runs the cluster row in the first round after a start, as `incident` does today. The row needs no clone, so `needs_clone` stays `False`.

### 2. `_run_incident_cluster_adapter` reads the cluster state in the first repository

`run.py` gains the adapter after `_run_incident_adapter`:

```python
def _run_incident_cluster_adapter(
    *,
    repo: str = "",
    now: datetime | None = None,
    **_: Any,
) -> JobOutcome:
    """Evaluate the cluster-wide incident triggers, the Alertmanager alerts and the SLO budgets, and
    file or comment on their signals (#9192). The state is the cluster's, so only the first
    repository of `service.repos` asks and the row of each other repository sends nothing, as
    `_run_redeliver_adapter` does (#7925). A read that fails raises, so this row fails and no other
    row does (#4052)."""
    from devops_cli.roadmap.incident import run_incident_job

    settings = load_settings()
    if not repo:
        return JobOutcome()
    repos = settings.service.repos
    if repos and repo != repos[0]:
        return JobOutcome()
    run_incident_job(
        repo,
        config=settings.roadmap.incident,
        now=now,
        include_repo_triggers=False,
    )
    return JobOutcome()
```

The local import of `run_incident_job` keeps the seam that `tests/roadmap/test_roadmap_incident.py` patches. The adapter raises nothing of its own: `fetch_alertmanager_state` raises `httpx2.ConnectError`, `_execute_due_rows` counts the row as `error`, writes no stamp and records the failure in the ledger.

### 3. `_run_incident_adapter` sends no Alertmanager request

The first-repository branch leaves, and every repository gets the same call:

```python
def _run_incident_adapter(
    *,
    repo: str = "",
    now: datetime | None = None,
    **_: Any,
) -> JobOutcome:
    """Run the repository triggers of the Service incident row in `roadmap.incident.mode` (`plan` by
    default, #5477). The cluster-wide triggers run in the `incident_cluster` row, so a failed
    Alertmanager read cannot stop the required-check and revert-commit triggers of a repository
    (#9192)."""
    from devops_cli.roadmap.incident import run_incident_job

    settings = load_settings()
    if not repo:
        return JobOutcome()
    run_incident_job(
        repo,
        config=settings.roadmap.incident,
        now=now,
        include_global_triggers=False,
    )
    return JobOutcome()
```

`load_settings()` stays before the empty-repository guard, as it is today, so a run with no repository reads the settings and returns.

### 4. `run_incident_job` takes `include_repo_triggers`

`src/devops_cli/roadmap/incident.py`:

```python
def run_incident_job(
    repo: str,
    *,
    config: RoadmapIncidentConfig,
    now: datetime | None = None,
    slo_budget_states: Sequence[Mapping[str, Any]] = (),
    client: GitHubClient | None = None,
    include_global_triggers: bool = True,
    include_repo_triggers: bool = True,
) -> IncidentRunResult:
    """Evaluate incident triggers for `repo` and file/comment only in mode `on` (#5477, #8897).
    `include_global_triggers` evaluates the Alertmanager and SLO-budget triggers of the cluster, and
    `include_repo_triggers` the required-check and revert-commit triggers of `repo` (#9192)."""
```

and the two calls of the repository triggers move into one guarded block:

```python
    if include_repo_triggers:
        signals.extend(
            evaluate_required_check_triggers(session, repo, config.triggers, now=current_time)
        )
        signals.extend(
            evaluate_revert_commit_triggers(session, repo, config.triggers, now=current_time)
        )
```

The default `True` keeps each existing call site as it is, and the mode `off` return stays first, so a row in mode `off` sends no request in either group. A cluster row that holds a signal files it in the first repository, as the row did before this change.

### 5. The row map and the two docstrings

`build_stub_table` gains `"incident_cluster": "incident_cluster" in r,` after `"incident"`, so a stub table holds the cluster row only when a test asks for it. The module docstring (`run.py:1-46`) and the docstring of `NO_MODEL_ROWS` (`run.py:1411-1420`) name the two incident rows and say that a failed Alertmanager read fails only the cluster row.

### 6. The tests that hold the row names

`tests/roadmap/test_roadmap_incident.py` gains four tests and one signature change:

- `test_incident_repo_triggers_survive_alertmanager_connect_error`: `fetch_alertmanager_state` is patched to raise `httpx2.ConnectError`. The `incident` row of the first repository calls `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` and returns a success outcome, and the `incident_cluster` row of the same repository raises `httpx2.ConnectError`.
- `test_incident_cluster_row_sends_no_request_outside_first_repo`: with `service.repos` of two repositories, the `incident_cluster` row of the second repository returns `JobOutcome()` and records no request in the `web` fake.
- `test_incident_row_sends_no_alertmanager_request`: `run_incident_job` is patched, and each call of the `incident` row for each repository holds `include_global_triggers=False`.
- `test_incident_cluster_row_skips_repo_triggers`: `run_incident_job` is patched, and the call of the `incident_cluster` row for the first repository holds `include_repo_triggers=False`.
- The fake `_fake_run_incident_job` of `test_run_incident_adapter_skips_empty_repo_and_delegates` (line 661) takes `**_: Any`, because the adapter now passes a keyword argument.

Two tests of the file assert the behavior that leaves, so they change in the same task:

- `test_incident_row_files_alertmanager_alert_only_in_first_repo` (lines 972-1009) becomes `test_incident_cluster_row_files_alertmanager_alert_only_in_first_repo`: the `incident_cluster` row files the `CIJobTimeOverBudget` issue in `service.repos[0]`, and its run for `service.repos[1]` files none.
- `test_incident_row_keeps_per_repo_triggers_for_second_repo` (lines 1012-1077) keeps the revert-commit issue of `service.repos[1]` and drops the Alertmanager issue of `service.repos[0]` from its expected list, because the `incident` row files none.

The other test files hold a copy of the row list, and each copy gains `incident_cluster` after `incident`:

- `tests/support/roadmap_run.py:516-533` (`DEFAULT_JOB_NAMES`, so a poll runs no row that a test did not ask for).
- `tests/roadmap/test_roadmap_run_lanes.py:386-388,408-411,471-474,492-495`.
- `tests/roadmap/test_roadmap_run_due_table.py:467`.
- `tests/roadmap/test_roadmap_status_rows.py:56-72` (`STATUS_ROW_NAMES`) and the expected-count dict at lines 170-182, which gains `"incident_cluster": (1, 0)`. The loops at lines 255 and 266 follow `STATUS_ROW_NAMES` and need no edit.
- `tests/roadmap/test_roadmap_run_job_rows.py:110-112` (the dry-run line).
- `tests/roadmap/test_roadmap_run_service.py:84-104` (the jobs and lanes of the Service).
- `tests/roadmap/test_roadmap_run_failure_ledger.py:152-167`.
- `tests/roadmap/implement/test_roadmap_implement_submit.py:185-201`.
- `tests/roadmap/stage/test_roadmap_stage_submit.py:280-295`.
- `tests/roadmap/test_roadmap_run_row_cadence.py:88-103`: the test reads `getattr(roadmap, row.name)` for each row with a cadence, and `RoadmapConfig` has no `incident_cluster` attribute. The test maps `incident_cluster` to the `incident` section and expects it in the set.

### 7. The document

`docs/CLUSTER.md:60` (item 17): the row list becomes `... redeliver, onboard, incident, incident_cluster, inherit, github_status and cloudflare_status ...`, and one sentence after the two status rows says that `incident` evaluates the required-check and revert-commit triggers of its repository and that `incident_cluster` evaluates the Alertmanager alerts and the SLO budgets in the first repository of `service.repos` only, so a failed Alertmanager read fails only the cluster row and the repository triggers keep their cadence (#9192).

## Risks / Trade-offs

- **One more lane for each repository.** `service_lanes()` returns 20 lanes in place of 19, and the Service primes one more series for each repository. The cluster lane of a repository that is not the first sends no request and ends at once; it still holds one worker and one trigger queue.
- **One setting for two rows.** `roadmap.incident.interval_minutes` sets the interval of both. A person who needs another cadence for the cluster read gets it from a later item; this change keeps the one setting that the issue names.
- **The ledger suspends the cluster row.** After its limit of failed rounds the cluster row stops for its probe interval, as any row does, so the fault signal pauses too. The row alerts fire before that, and the repository triggers keep their cadence throughout.
- **The cluster row files in the first repository.** The signal of a cluster-wide trigger lands in `service.repos[0]`, as it does today. #8872 moves the reading of the cluster state to the run of `roadmap.incident.env_tree_repo`; the two changes touch different lines of `run.py`, so they have no merge order.
- **The incident timeline loses the Alertmanager alerts of a repository-trigger issue.** `build_incident_timeline` (`incident.py:607`) takes the alerts that `run_incident_job` read. The `incident` row reads none, so the timeline of an issue that a required-check or revert-commit trigger files holds no alert event. Before this change, the `incident` row of the first repository held them. The `incident_cluster` row files its own cluster signals with their alerts. This change accepts the loss, because the alerts come from the read that must not stop the repository triggers.
- **A second repository of `service.repos` costs one short round each interval.** The row reads `load_settings()` and returns.

## Rejected alternatives

- **Catch the Alertmanager error in the `incident` row and return success.** `docs/CLUSTER.md:60` says a read that fails fails its own row and that `RoadmapServiceJobsFailing` names the row, and the 4 alerts of the issue for `row="incident"` are what found the fault. This option removes the fault from the row alerts.
- **Catch the error, evaluate the repository triggers, and raise at the end.** The row still fails each round, so the FailureLedger suspends it: the issue records `devops_cli_service_job_suspended{repo="dan-petty/devops-cli",row="incident",class="ci_infra"}` at 1 for about half of each hour, and no trigger of the row runs while it is suspended.
- **Keep the cluster-wide triggers in the first repository.** That is `run.py:1263-1265`, and the issue shows that it couples the repository triggers of `service.repos[0]` to the Alertmanager read.
- **A `pybreaker` circuit breaker around `fetch_alertmanager_state`.** It short-circuits the read, but the read stays in `run_incident_job` before the repository triggers (`incident.py:588-603`), so the row that fails still holds them.
- **A second settings section for the cluster row.** Both rows read `roadmap.incident`; a second section would hold the URL, the mode and the thresholds twice, and a person would set each of them twice.
- **Each repository reads Alertmanager.** The 9 repositories of the issue would send 9 reads each interval and could file the same cluster signal 9 times.
