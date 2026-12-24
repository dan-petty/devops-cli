# Tasks

## 1. The next attempt of a lost round

- [x] 1.1 Add the tests of a lost round for each failure class, of the cap, and of a record with no class, which fail on the base, and add `is_lost` and `UnitRecord.goes_on` to the watch row
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_fix_checks_row.py -q`
- [x] 1.2 Add the tests of a round that the model gateway ended and of a round that used its limit, which fail on the base, and make the step write no end of a lost round
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_fix_checks.py -q`

## 2. The stop and the retry of a person

- [x] 2.1 Add the tests of the stop after the last attempt and of its class, which fail on the base, and name the class of the last round in the stop
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_watch_row.py -q`
- [x] 2.2 Add the tests of `implement: retry` on an ended unit, which fail on the base, and start the count of attempts again
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_stop_clear.py -q`

## 3. Documents

- [x] 3.1 Write the rule of the next attempt in the documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 7 days after the release, run the Loki query `{service_name="devops-cli-job"} |= "fix_checks" | json | job_extracted="fix_checks" | class="provider"` for these 7 days. Count the result lines. For each line, check in the item record or in the list of the fix Jobs that the head has a next attempt, or a stop with the class of its last round. Post the count and each exception in one comment on #11284.
