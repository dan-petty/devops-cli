# Design

## Context

See `proposal.md` - Why. `is_stalled` (`src/devops_cli/roadmap/phase.py:283-329`) is a pure predicate over an item, running units, phase times, pulls and the optional `waits_for_throttle` flag. The two callers in `src/devops_cli/github/metrics.py` are `stalled_items` (`:907`) for `devops roadmap inbox --kind stalled` and `get_item_age_metrics` (`:970`) for the metrics row. Both reach `is_stalled` through `_stall_state` (`:865`), so one change there keeps the list and the metric equal.

The shared dependency rule is `open_dependency` (`src/devops_cli/roadmap/dependencies.py:202-233`). It reads the Dependencies section of the body and quoted dependency titles, follows tracker sub-issues through `open_blockers`, and reads blockers of another configured repository through `BlockerReads`. Stage and implement call it as a rule before their selection (`src/devops_cli/roadmap/stage/stage.py:557`, `src/devops_cli/roadmap/implement/implement.py:408`). Today a rule failure stays stalled (`src/devops_cli/roadmap/phase.py:304-329`), so an item that only an open dependency holds is counted as stalled.

The metrics row reads the phase metrics through `_read_item_ages` (`src/devops_cli/github/metrics.py:1105-1124`). On a `GitHubOperationError` or `GitOperationError` it logs a warning and returns an empty phase list. `_emit_item_ages` (`:1565-1576`) calls `_emit_item_phases(repo, report.item_phases)` without checking whether the round read phase metrics. `_emit_item_phases` (`:1527-1549`) treats every phase in `_sent_phase_series` that is absent from the current list as emptied and emits 0 for the item, stalled, parked and aging gauges. So a failed round sends 0 for every phase of the last successful round. The same path runs when `collect_project_metrics_report` is called with `item_ages=False` (`:1429-1433`).

## Goals / Non-Goals

**Goals:**

- Exclude an item with an open dependency from `is_stalled`, `stalled_items` and the stalled count of `get_item_age_metrics`.
- Keep the list and the metric on one open-dependency check.
- Keep the last stalled gauge value when a metrics round reads no phase metrics.
- Send 0 only when a successful phase read finds that a phase has no open item.
- Update the metric description, the alert description and the documents that name the stalled rules.

**Non-Goals:**

- Change the alert expression, `for` duration, severity or labels of `RoadmapServiceItemStuck` (`k8s/devops/monitoring/prometheus-rules-values.yaml:531-538`).
- Change the throttle-wait check from #10771 or the rule-failure and failed-unit behavior.
- Change the person-cause, claim, tracker, task or running-unit exclusions of `is_stalled`.
- Add a setting, dependency, manifest resource or credential.

## Decisions

### D1: Compute the open-dependency set once per round with the shared rule

Add `items_with_open_dependency(store, items, *, reads=None) -> frozenset[int]` in `src/devops_cli/roadmap/dependencies.py`. It loops over the open items of `items`, calls the existing `open_dependency` with the full item list, one lazy `DependencyGraph` and one `BlockerReads`, and returns the numbers for which the reason is not None. The full item list is the one from `store.items()`, as stage and implement use (`src/devops_cli/roadmap/stage/stage.py:537`, `src/devops_cli/roadmap/implement/implement.py:388`), so quoted titles and tracker sub-issue links resolve as they do in the jobs.

`stalled_items` changes from `store.items()` filtered inline to one `all_items = list(store.items())` and an open-items subset. `get_item_age_metrics` already holds `all_items` and open `items` (`src/devops_cli/github/metrics.py:1006-1007`). Each function computes the open-dependency set once and gives it to `_stall_state`, next to the existing `throttled` set.

### D2: Add the open-dependency result to the pure stalled predicate

Add `has_open_dependency: bool = False` to `is_stalled` (`src/devops_cli/roadmap/phase.py:283`). When it is true, `is_stalled` returns false before the age check, next to `waits_for_throttle`. `_stall_state` passes `item.number in open_dependencies`. Existing direct callers and tests keep their present behavior, and tests can check the predicate offline with no store.

An item with a closed dependency, or with no dependency, keeps the normal stall check. A recorded `refine.blocked_by` already gives a person cause through `has_person_cause` (`src/devops_cli/roadmap/phase.py:267-280`), so this change does not duplicate that exclusion.

### D3: Keep one parked and stalled decision for the list and the metric

`_stall_state` (`src/devops_cli/github/metrics.py:865-894`) already serves both `stalled_items` and `get_item_age_metrics`. Add `open_dependencies: Collection[int]` to its keyword arguments and pass `has_open_dependency=item.number in open_dependencies` to `is_stalled`. Both loops keep their existing call. This makes the inbox list and the gauge count omit the same items.

### D4: Mark an unread phase list as absent, not empty

Change `ProjectMetricsReport.item_phases` (`src/devops_cli/github/metrics.py:299`) to `list[ItemPhaseMetric] | None = None`. `_read_item_ages` returns `None` for the phase list on its caught failure path (`:1128`), and `collect_project_metrics_report` sets `item_phases` to `None` when `item_ages` is false (`:1431-1435`). A successful `get_item_age_metrics` returns a list, which can be empty when the repository has no open item.

In `_emit_item_ages` (`:1565-1576`), call `_emit_item_phases` only when `report.item_phases is not None`. On the failed or unrequested path, the emitter sends no phase gauge, leaves `_sent_phase_series` unchanged and keeps the last Prometheus sample. On a successful read with no open items, the list is `[]` and `_emit_item_phases` sends 0 once for each phase that the last successful round sent. The tests that assert `report.item_phases == []` on the failed and unrequested paths change to `None`.

### D5: Update the observable descriptions and documents

Change the `ROADMAP_STALLED_ITEMS` description (`src/devops_cli/telemetry/instruments.py:685-696`) to say that an item with an open dependency is not stalled. Regenerate `docs/TELEMETRY.md` with `uv run devops docs generate`. Change the `RoadmapServiceItemStuck` description (`k8s/devops/monitoring/prometheus-rules-values.yaml:538`) and the expected text in `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml` to say that an item with an open dependency does not count. Keep the expression `max by (repo, phase) (last_over_time(devops_cli_roadmap_stalled_items{job="roadmap-service"}[30m])) > 0`, `for: 1h` and `severity: warning` unchanged. Update the `RoadmapServiceItemStuck` row in `docs/CLUSTER.md:197` and the stalled-class text in `docs/roadmap/inbox.md:45` to match.

## Rejected alternatives

- **Count only blockers in the body Dependencies section.** `open_dependency` (`src/devops_cli/roadmap/dependencies.py:202-233`) also reads quoted titles through `title_dependencies` (`src/devops_cli/roadmap/refine/refine.py:1929`) and blockers of another configured repository through `BlockerReads` (`src/devops_cli/roadmap/dependencies.py:78-95`). A separate body-only check could count an item that stage and implement leave out for a quoted title or a cross-repository blocker.
- **Make `is_stalled` parse the body on each call.** Both metric loops call `_stall_state` for each open item (`src/devops_cli/github/metrics.py:945`, `:1041`). Parsing CommonMark and building `ItemTree` for each item repeats work that `items_with_open_dependency` does once per round with a shared graph.
- **Skip `_emit_item_phases` whenever the phase list is empty.** A successful read of a repository whose last open item closed also gives an empty list, and `_emit_item_phases` must send 0 once for each emptied phase (`src/devops_cli/github/metrics.py:1527-1549`; `tests/github/test_github_metrics.py:2248`). An explicit `None` for an unread list keeps that behavior.
- **Change the alert rule to `max_over_time` or a longer `for`.** The rule has no per-item labels (`k8s/devops/monitoring/prometheus-rules-values.yaml:531-538`), so a looser rule cannot tell a real stall from an open dependency or a failed read. It delays a real stall and leaves the gauge unstable, and the issue body rejects it.

## Risks / Trade-offs

- `items_with_open_dependency` follows a cross-repository blocker through `BlockerReads`, as the stage and implement selections already do. A blocker of another repository outside `service.repos` names no blocker, and a failed read of another repository raises the same way the selection read does.
- The open-dependency check parses the body of each open item once per metrics round and once per `--kind stalled` inbox run. The listing read already holds every item and body, so no new GitHub request is added for the repository itself.
- The metrics report JSON now gives `item_phases: null` when the caller did not read item ages. No consumer in the repository reads that field for CLI output; the tests that read it are updated with the emitter behavior.
- The live hourly series is not re-measured in this checkout. The post-release check after deployment compares two metric polls 10 minutes apart and the inbox list.
