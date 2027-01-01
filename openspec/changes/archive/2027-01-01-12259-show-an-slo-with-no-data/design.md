# Design

## Context

The review page already has two places that give the state of a group of values.
`slos_mark` (`presentation.py:913`) gives the worst known state of the SLO statuses and "OK" only
when each status is `met`. `with_slo_notes` (`presentation.py:922`) adds the count of the SLOs with
too few events to a phrase that counts the SLOs, and `slos_met_phrase` (`presentation.py:930`) uses
it. The tile "SLOs met" and the KPI tile of the page count `met` over the rows of `sre.slos`
(`presentation.py:949`, `presentation.py:2097`). The summary sentences read the `slo_rows` dicts
that `build_sre_context` gives (`presentation.py:1012`, `summaries.py:106`).

`SreReview` and `SelfImprovementReview` (`data.py:419`, `data.py:494`) use
`ConfigDict(extra="forbid", frozen=True)`, so a new field needs a default to keep a stored
`data.json` valid. `rebuild._load_review_data` (`rebuild.py:72`) and `publish._load_review`
(`publish.py:64`) read a stored review with `ReviewData.model_validate_json`.

## Goals / Non-Goals

**Goals:**

- A SLO whose queries give no series has a line in the tile, the summary and the SLO table, and it
  counts apart from the SLOs that are met.
- The self-improvement section tells a week with no closed fix from a week whose listing was not
  read.
- A stored review of an earlier window still loads and renders.

**Non-Goals:**

- The change reads no new metric and no new store object. It changes only which of the values the
  review already has reach the page.
- The change gives no objective, error budget or burn rate for a SLO with no series. There is no
  reading of them, so the row shows `-`.
- The change does not correct the states of the readings that the page has; #12252 does that.

## Decisions

### One list of names on `SreReview`

`SreReview.unmeasured_slos: list[str]` holds the name of each SLO with no series. The three readers
of the page read that one field: the tile count, the summary phrase and the SLO table.

`_evaluate_sloth_spec` and `_query_stage_row` of `sre.py` give back the name of the SLO when the
query result has no value, and `_collect_prometheus_sre` (`sre.py:604`) and `evaluate_sre`
(`sre.py:768`) carry the names to `SreReview`. The name of the Sloth SLO is
`f"{spec.service}/{spec.name}"`, which is the `slo` of the row that `_build_slo_row` makes
(`sre.py:576`). The name of the stage SLO is `STAGE_SLO`.

### An unmeasured SLO is one more row of `slo_rows`

`build_sre_context` appends one dict to `slo_rows` for each name of `sre.unmeasured_slos`, with
`status` `NOT_KNOWN` and `-` in each numeric column. The tile, the KPI tile, the summary of the
section and the executive summary all read `slo_rows`, so one row gives all four the count and the
state:

- `slos_mark` (`presentation.py:913`) gives "Not known" for the statuses `{met, Not known}` without
  a change, because it gives "OK" only when each status is `met`, and it gives "Fail" or "Warn"
  before "Not known" when a SLO is breached or at risk.
- `with_slo_notes` (`presentation.py:922`) gains one note, `f"{n} had no reading"`, for the statuses
  equal to `NOT_KNOWN`. It keeps the note of the SLOs with too few events.
- `status_mark_key` (`presentation.py:350`) maps no known state to an unknown word, so the row gets
  the dashed circle of "Not known".

The tile "SLOs met" of `build_sre_context` counts `met` over the rows that it builds, so its
`value` becomes `1 / 2`. The three SLO tiles compare the count of readings against the number of
SLOs (`presentation.py:987`), so they compare against `len(slo_rows)`.

### The tiles and the table render when each SLO has no series

`presentation.py:949` builds the tiles and the table only when `sre.slos` is not empty. The guard
becomes "at least one SLO row or one unmeasured SLO". The budget chart of the same block
(`presentation.py:1047`) then has a label for each unmeasured SLO and `None` for its value, and no
bar.

### A boolean for the self-improvement interventions

`SelfImprovementReview.interventions_not_read: bool = False` is set by `evaluate_self_improvement`
from `snapshot is None` (`self_improvement.py:779`). The empty list of effects cannot say this: a
week with a snapshot and no closed fix holds the same empty list.

`_evals_from_self_improvement` (`summaries.py:335`) then adds the part "interventions were not read"
and gives the state through `ok_only_if_read` (`presentation.py:377`), which gives "Not known" to a
"OK" state. A grade below 60 keeps "Warn", because `warns` is part of the state before the call.

## Rejected alternatives

- **A second list of unmeasured SLOs beside the `slo_rows` dicts.** The tile, the summary and the
  table each count that list again, and `slos_mark` (`presentation.py:913`) needs a new argument.
  The rows already go to each of the three readers, as `slo_rows` in `build_sre_context`
  (`presentation.py:1191`).
- **A new status word `unmeasured` on `SloRow`.** `SloRow` requires an objective, an event count and
  a budget (`data.py:150`), and there is no reading of them for a SLO with no series. The property
  `budget_reading` (`data.py:179`) would look like a value where the page must show `-`.
- **An entry in `probe_errors` for the missing listing snapshot.** That list holds a read that
  failed (`self_improvement.py:923`), and no read failed: no store had a snapshot to read.

## Risks / Trade-offs

- A review that reads no series at all now shows a row of `-` for each SLO instead of no SLO
  section. The section and the tile usually show "Not known" alone, which is the wanted state, and
  the count tells a reader that the store answered with nothing.
- The count of SLOs includes the stage SLO, as the count of the tile does today, so a review with a
  Sloth SLO that has a series and a stage query with no series reads `1 of 2 SLOs met objective`.
