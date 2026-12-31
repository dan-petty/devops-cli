# Tasks

## 1. The requirements with no behavior

Kind: other.

- [x] 1.1 Read the nine requirements again for a behavior, and remove them with a Reason and a Migration
  - Verification: `$ ! git grep -nE 'fill_prompt is removed|tests/gate/. is deleted|CI freshness job removed|Schedule comment removed|Usage guide shows no removed option|Legacy pool, exports|Custom broken-links helper is removed|Documentation drops removed scan features|Dead main.ts blocks removed' -- openspec/specs`
- [x] 1.2 State the events that start the CI workflow in `check-definitions`
  - Verification: manual. Run `devops gh run list -w ci.yml -L 200 --json event`, and see that each event is `push`, `pull_request` or `workflow_dispatch`.
- [x] 1.3 Take the names of the deleted constants out of `python-minor-source`
  - Verification: `$ ! git grep -n DEFAULT_ANALYSIS_PYTHON_FLOOR -- openspec/specs`

## 2. The decision record of intake

Kind: other.

- [x] 2.1 Replace the two requirements on the counter with one on the decision record, and correct the two statements that named its outcomes
  - Verification: `$ ! git grep -nE 'jev_error|jev_fields_total' -- openspec/specs`
- [x] 2.2 Compare the new text with the tests of the shadow mode
  - Verification: `$ uv run pytest -n 2 --no-cov tests/roadmap/intake/test_intake_proposal_point.py tests/roadmap/intake/test_roadmap_intake_jev_shadow.py tests/roadmap/intake/test_roadmap_intake_jev.py`

## 3. The living specifications

Kind: other.

- [x] 3.1 Archive the change, and correct the Purpose of `ci-freshness`, `review-group-thread-pool` and `web-ui-bundle`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
