# Tasks

## 1. Record an SLO whose queries give no series

- [ ] 1.1 Add tests to `tests/roadmap/project_review/test_review_sre.py`: a Sloth spec of one SLO
  with a Prometheus answer of no series gives `SreReview.unmeasured_slos` the name
  `<service>/<name>` and an empty `SreReview.slos`; an error series and a total series with a value
  give an empty `unmeasured_slos` and one row; a stage good query or stage total query with no
  series gives `roadmap-service/stage` in `unmeasured_slos`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py`
- [ ] 1.2 Add `unmeasured_slos: list[str]` with an empty default to `SreReview`
  (`src/devops_cli/roadmap/project_review/data.py:419`).
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py`
- [ ] 1.3 Make `_evaluate_sloth_spec` (`sre.py:532`) and `_query_stage_row` (`sre.py:482`) give back
  the name of the SLO when a query result has no end value, and carry the names through
  `_collect_prometheus_sre` (`sre.py:604`) and `evaluate_sre` (`sre.py:768`) to
  `SreReview.unmeasured_slos`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py`

## 2. Show an SLO with no series in the tile, the summary and the table

- [ ] 2.1 Add tests to `tests/roadmap/project_review/test_review_absent_readings.py`: one SLO `met`
  and one name in `unmeasured_slos` give the tile "SLOs met" the value `1 / 2` and the state
  "Not known", and the sentence of the section "Outages & reliability" says
  `1 of 2 SLOs met objective (1 had no reading)`; one SLO `breached` and one unmeasured gives the
  state "Fail" and `1 of 2 SLOs breached (1 had no reading)`; one SLO `at risk` and one unmeasured
  gives the state "Warn"; a review with one name in `unmeasured_slos` and no row in `sre.slos`
  renders a row of `-` with the status "Not known" in the SLO table and the tile `0 / 1`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`
- [ ] 2.2 In `build_sre_context` (`presentation.py:937`), append one dict to `slo_rows` for each
  name of `sre.unmeasured_slos` with the status `NOT_KNOWN` and `-` in each numeric column, and
  build the tiles and the table when `sre.slos` or `sre.unmeasured_slos` is not empty
  (`presentation.py:949`). Compare the count of readings against `len(slo_rows)` in the three SLO
  tiles (`presentation.py:987`).
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`
- [ ] 2.3 In `with_slo_notes` (`presentation.py:922`), add the note `<n> had no reading` for the
  statuses equal to `NOT_KNOWN`, after the note of the SLOs with too few events. Leave `slos_mark`
  (`presentation.py:913`) as it is, and confirm with tasks 2.1 that a breached or at-risk state
  stays above "Not known".
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`

## 3. Record and show self-improvement interventions that were not read

- [ ] 3.1 Add tests to `tests/roadmap/project_review/test_self_improvement_probe_errors.py`:
  `evaluate_self_improvement` with `snapshot=None` gives `interventions_not_read` true, and the same
  call with a listing snapshot gives it false.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py`
- [ ] 3.2 Add `interventions_not_read: bool = False` to `SelfImprovementReview` (`data.py:494`) and
  set it from `snapshot is None` in `evaluate_self_improvement` (`self_improvement.py:779`).
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py`
- [ ] 3.3 Add tests to `tests/roadmap/project_review/test_review_absent_readings.py`: a review with
  a workflow grade of 90 and `interventions_not_read` true gives the line "Evals & quality" the
  state "Not known" and a sentence that says the interventions were not read; a grade of 50 with
  the same flag gives the state "Warn" and the same sentence.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`
- [ ] 3.4 In `_evals_from_self_improvement` (`summaries.py:335`), add the part "interventions were
  not read" when `si.interventions_not_read` is true, and pass the reading of the grades to
  `ok_only_if_read` only when `si.interventions_not_read` is false (`summaries.py:354`).
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`

## 4. Keep a stored review of an earlier window readable

- [ ] 4.1 Add a test to `tests/roadmap/project_review/test_review_absent_readings.py` that writes a
  stored `data.json` whose `sre` object has no `unmeasured_slos` and whose `self_improvement` object
  has no `interventions_not_read`, loads it with the loader `_load_review_data` of
  `src/devops_cli/roadmap/project_review/rebuild.py:72`, and renders the page. Assert that
  `sre.unmeasured_slos` is `[]`, that `self_improvement.interventions_not_read` is false, and that
  the page renders.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`

## 5. Run the gates

- [ ] 5.1 Run the lint gate of the repository.
  Verification: `$ make lint`
- [ ] 5.2 Run the tests of the project review.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review`

## Workflow follow-up

- The row of the SLO table for a SLO with no series shows `-` in the objective column, because
  `unmeasured_slos` keeps the name only. A later change can keep the objective of the Sloth spec
  when a reader needs it.

Pending an agent: confirm that the SLO tile, the summary and the SLO table name the SLOs with no
series, and that the line "Evals & quality" is "Not known" when the interventions were not read:
`uv run pytest -n 4 tests/roadmap/project_review/test_review_absent_readings.py`, and post the pass
or fail result in one comment on the item.

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
