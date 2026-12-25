# Tasks

## 1. The effort of a plan

- [x] 1.1 Add the tests of an alert item from refine to its Job, of the limits, of the items that get no effort, of a busy round, of a write that fails and of a change of a person to `tests/roadmap/implement/test_roadmap_implement_submit.py`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py -q -k effort`
- [x] 1.2 Add `effort_of` and `missing_effort` to `src/devops_cli/roadmap/stage/stage_size.py`, and write the effort in `run_implement_round`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py -q`

## 2. The plan draft in the watch row

- [x] 2.1 Add the test of a green plan of a bug item with no effort to `tests/roadmap/test_watch_draft_staged_rule.py`, and use `missing_effort` in `_item_effort_passes`
  - Verification: `$ uv run pytest tests/roadmap/test_watch_draft_staged_rule.py -q`

## 3. Documents

- [x] 3.1 Write the rule in `docs/roadmap/implement.md`, `docs/CLUSTER.md` and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change runs in the cluster, run `uv run devops roadmap implement --plan --why -R dan-petty/devops-cli`. The part "Matched no filter" names no planned bug item with the effort none and a `stage.size` record. #10926 holds `effort/medium`. Post the result in one comment on #11289.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
