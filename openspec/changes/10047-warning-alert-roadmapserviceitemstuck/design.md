# Design: #10047

## Context

See `proposal.md` - Why. Two functions of `src/devops_cli/github/metrics.py` decide the gauge
values: `get_item_age_metrics` (`metrics.py:801-905`) reads the settings (`metrics.py:838`), parses
the stage filter and the implement filter (`metrics.py:848-849`), and for each open item calls
`_is_parked` (`metrics.py:769-776`) before `is_stalled` (`metrics.py:866-876`). The implement row
does not take an item only when its filter misses: it also runs one pass for each value of
`roadmap.implement.effort` through `effort_passes` and `effort_filter`
(`src/devops_cli/roadmap/implement/implement.py:145-169`). `effort_filter` returns a filter that
already names an effort family unchanged (`implement.py:154-155`).

The alert group `roadmap-service-items` reads the stalled gauge only
(`k8s/devops/monitoring/prometheus-rules-values.yaml:479-486`). Its fixture
`tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml` feeds gauge series to
`promtool`, so it can show that the rule stays quiet at 0 and fires at 1, but it cannot classify an
item.

## Goals / Non-Goals

**Goals:**

- An open Ready or Planned item that the stage filter and the implement row do not take, because
  its effort is outside `roadmap.implement.effort` or it has no effort label, is counted parked and
  not stalled.
- The Prometheus fixture holds the two scenarios of the issue: three parked planned items stay
  quiet, and one eligible stalled planned item fires with a count of 1.

**Non-Goals:**

- No change to the alert rule expression or annotations.
- No change to the row selection of the stage job or the implement job.
- The metrics row stays label-based. An item with a matching filter and effort that the implement
  row leaves out for a plan state (no plan on the default branch, an open dependency, all tasks
  ticked) still counts stalled; to decide those needs the plan tree that the metrics row does not
  read.

## Decisions

- **Apply the effort set to the implement filter before the parked check.** In
  `get_item_age_metrics`, build `implement_filter` as
  `effort_filter(parse_filters((), settings.roadmap.implement.filter), settings.roadmap.implement.effort)`
  and pass that to `_is_parked`. `effort_filter` is the function that the implement job uses
  (`implement.py:151-156`), so a filter that names an effort itself keeps its named values.
  `settings` is already loaded at `metrics.py:838`, so the round reads the settings once.
- **Keep the decision in `_is_parked`, not in `is_stalled`.** `is_stalled` (`roadmap/phase.py:283-313`)
  takes no settings; it answers whether an item is old, unclaimed and without a running unit.
  Whether a row takes an item is the row filter question that `_is_parked` owns (#9202), and the
  `ROADMAP_PARKED_ITEMS` gauge already sends that count.
- **Import `effort_filter` at the top of `metrics.py`.** `metrics.py` already imports `stage.stage`
  at the top (`metrics.py:65`), and `implement.py` imports neither `github.metrics` nor
  `roadmap.run`; `uv run --no-sync python -c "import devops_cli.roadmap.implement.implement as i; import devops_cli.github.metrics as m; print('imports ok', callable(i.effort_filter), callable(m._is_parked))"`
  printed `imports ok True True`.
- **Name the effort set in the instrument descriptions and regenerate docs.** The descriptions
  of `ROADMAP_STALLED_ITEMS` and `ROADMAP_PARKED_ITEMS` in
  `src/devops_cli/telemetry/instruments.py:664-681` are in the telemetry contract and in
  `docs/TELEMETRY.md:219-220`; `tests/telemetry/test_telemetry_instruments.py:1062-1070` compares
  the stalled description with the document, so the document changes in the same group. The
  descriptions keep the words `stage row`, `implement row`, `parked`, `repo` and `phase` that
  `tests/telemetry/test_telemetry_instruments.py:1038-1060` asserts.
- **Change the fixture, not the rule.** Add the planned parked case (stalled 0, parked 3, no
  alert) and add the `parked` series at 0 to the eligible planned case. The rule expression stays
  `max by (repo, phase) (last_over_time(devops_cli_roadmap_stalled_items{job="roadmap-service"}[30m])) > 0`
  (`prometheus-rules-values.yaml:480`).

## Rejected alternatives

- **Change the alert rule predicate.** The rule reads `devops_cli_roadmap_stalled_items` only
  (`prometheus-rules-values.yaml:480`), and the Service already excludes filter-parked items from
  that gauge (`metrics.py:862-876`). A rule over `devops_cli_roadmap_parked_items`, such as an
  `unless`, would drop a phase that holds both a parked and a genuine stalled item, because both
  gauges carry only `repo` and `phase`. The "Fix the alert rule predicate" option of the Proposed
  design cannot separate the two kinds in the phase that the rule sees.
- **Apply the effort set in `is_stalled`.** `is_stalled(item, running_units=..., stall_hours=..., times=..., pulls=..., now=...)`
  (`src/devops_cli/roadmap/phase.py:283-291`) takes no settings and no row filters. Its callers
  other than the metrics row pass their own units and limits; a settings read inside it would put
  the row selection into the generic stall check and change `is_stalled` for callers that do not
  measure row eligibility.
- **Count every Planned item as parked.** The fixture case at
  `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml:72-87` and the issue's second
  acceptance scenario require that one eligible stalled planned item fires with a count of 1. A
  Planned `type/bug` `effort/low` item is taken by the implement row (`probe: ('effort/low',)
  implement row takes True`) and must count stalled.
- **Extend only the fixture and close as already fixed by #9202.** The probe on the homelab
  filters shows that a Planned `type/bug` item with `effort/high` or no effort label printed
  `implement row takes: False` and `stalled_count=1, parked_count=0`. The fixture-only change
  would leave that false positive in the gauge.

## Risks / Trade-offs

- **[The parked check now names the effort set, so a change of `roadmap.implement.effort` changes
  both the row passes and the parked count.]** → They read the same setting in the same round, so
  they stay in step; the existing setting change already changes the row selection.
- **[A planned item with a matching filter and effort can still be left out for a plan-state
  reason and counted stalled.]** → This change keeps the parked check to labels that the metrics
  row reads. The follow-up would read the plan tree; no follow-up issue is filed here.
- **[A deployment in progress can show an old stalled series for up to 30 minutes.]** → The rule
  uses `max` over `last_over_time(...[30m])`; the window ages out the old pod series and the alert
  resolves.

## Open Questions

- Which effort the 3 planned items of dan-petty/homelab hold is not in the issue snapshot. After
  the release is deployed, `devops prometheus query` on `devops_cli_roadmap_stalled_items` and
  `devops_cli_roadmap_parked_items` for the repository and phase `planned` shows whether the 3
  moved to the parked gauge. The approach and the specs do not depend on the answer.
