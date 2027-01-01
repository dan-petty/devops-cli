# Show an SLO with no data in the project review

## Why

The weekly project review leaves an SLO out of the page when Prometheus gives no series for its
queries. No line names that SLO, so the summary can say "No incidents triggered and all 4 tracked
SLOs met objective" with the state "OK" while a fifth SLO was not read (#12259). Rule F2 of
`docs/DESIGN.md` says that a state with no reading is "Not known", that it is never "OK", and that a
summary counts it apart.

Two functions drop the row. `src/devops_cli/roadmap/project_review/sre.py:556` returns `None, []`
when the error query or the total query has no value, and `sre.py:639` adds only the rows that
exist. `sre.py:504` does the same for the SLO `roadmap-service/stage`. `presentation.py:949` then
builds the tiles and the SLO table from `sre.slos` only, so a review with no row has no line that
names the SLO.

A second source has the same fault. `evaluate_self_improvement` reads
`src/devops_cli/roadmap/project_review/self_improvement.py:779` with `snapshot=None` when no store
has a listing snapshot. `self_improvement.py:818` then leaves the collection of signal links empty,
so `effects` is empty and `loop_coverage` is `None` (`signal_links.py:54`), as in a week with no
closed fix. A review with one grade of 90 and no snapshot has the state "OK" for "Evals & quality",
and no sentence says that the interventions were not read.

The change #12252 (merged 2026-12-31) corrected the states of the readings that the page has and
added `with_slo_notes` (`presentation.py:922`) to count the SLOs with too few events. It did not
change which SLOs the reader of the metrics gives, so the gap above stays open.

## What Changes

- `SreReview` in `data.py` records, in `unmeasured_slos: list[str]` with an empty default, the name
  of each Sloth SLO whose error query or total query gave no series, and the name
  `roadmap-service/stage` when the stage query gave no series.
- The tile "SLOs met", the summary phrases and the SLO table count each unmeasured SLO. The tile
  shows the count `1 / 2` and the state "Not known" when no other SLO is breached or at risk, and it
  keeps a breached or at-risk state when one also exists. Each summary phrase adds the note
  `(1 had no reading)`.
- The SLO table has one row for each unmeasured SLO, with `-` in each numeric column and the status
  "Not known".
- `SelfImprovementReview` in `data.py` records `interventions_not_read: bool = False`, which
  `evaluate_self_improvement` sets to true when it has no listing snapshot. The line "Evals &
  quality" then has the state "Not known" and says that the interventions were not read, unless a
  quality item is failed or warned.
- A stored review with no `unmeasured_slos` and stored self-improvement data with no
  `interventions_not_read` load with the empty default and still render.

No new tool is necessary: `with_slo_notes` and `slos_mark` of `presentation.py` already give one
place for the count and the state of the SLOs.

## Capabilities

### New Capabilities

(no new capability)

### Modified Capabilities

- `roadmap-project-review-sre`: adds the requirements that record an SLO with no series and that
  show it in the tile, the summary and the table.
- `roadmap-self-improvement`: adds the requirements that record unread self-improvement
  interventions and that show them as "Not known".

## Impact

- `src/devops_cli/roadmap/project_review/data.py`: `SreReview.unmeasured_slos`,
  `SelfImprovementReview.interventions_not_read`.
- `src/devops_cli/roadmap/project_review/sre.py`: `_evaluate_sloth_spec`, `_query_stage_row`,
  `_collect_prometheus_sre`, `evaluate_sre`.
- `src/devops_cli/roadmap/project_review/self_improvement.py`: `evaluate_self_improvement`.
- `src/devops_cli/roadmap/project_review/presentation.py`: `slos_mark`, `with_slo_notes`,
  `build_sre_context`, the KPI and executive-summary SLO phrases.
- `src/devops_cli/roadmap/project_review/summaries.py`: `_slo_outage_sentence`,
  `_evals_from_self_improvement`.
- Stored `data.json` files of earlier windows keep loading, because both fields have a default.
- `tests/roadmap/project_review/test_review_sre.py`,
  `tests/roadmap/project_review/test_review_absent_readings.py`.

This change fits one pull request.

## Feasibility

The premise holds against the source of the default branch. `sre.py:556` returns `None, []` when
`bad` or `total` is `None`, `sre.py:639` appends only a row that exists, `sre.py:504` does the same
for the stage SLO, and `presentation.py:949` builds the tiles from `sre.slos`. On the
self-improvement side, `self_improvement.py:779` takes `snapshot: ListingSnapshot | None = None` and
`self_improvement.py:813` gives `SignalLinksCollection()` with `coverage` `None`
(`signal_links.py:54`) when the snapshot is absent. The rule that the page must follow is
`docs/DESIGN.md:474` (F2). No cluster, metric store or provider account is needed to confirm any
part of it: the test of each requirement uses a fake Prometheus response and a made list of rows.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of the issue body records the verdict `none`, and a search names no open,
maintained library that renders an SLO state of "Not known" for a Prometheus query with no series.
The one tool that covers the need is already here: `with_slo_notes` and `slos_mark` of
`presentation.py` (#12252), which this change extends. The change adds no dependency and has no
separate build cost.

Internal code that the change deletes: none. It adds two fields and extends two helpers.

## Open questions

- The unmeasured SLO row of the table holds no objective, because `unmeasured_slos` keeps the name
  only. The row shows `-` in the objective column. A later change can keep the objective of the spec
  when a reader needs it.
