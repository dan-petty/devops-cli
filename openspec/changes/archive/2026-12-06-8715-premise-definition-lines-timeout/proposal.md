# Proposal: #8715

## Why
`tests/roadmap/test_premise.py::test_the_definition_lines_of_an_identifier_come_from_the_commit` runs a real `git grep` with the 15 s product timeout. When 16 xdist workers run the full suite together, that child process can take more than 15 s, log a timeout warning, and make the test fail.

## What Changes
- Add a `timeout` keyword argument (default `15` seconds from `DEFAULT_GIT_RESULT_TIMEOUT_SECONDS`) to `definition_lines`, `git_result`, and `StageProbe._Run.git`.
- Pass `timeout=120` in `test_the_definition_lines_of_an_identifier_come_from_the_commit`.
- Add unit tests confirming custom `timeout=120` and default `15` reach the git runner.

## Capabilities
No user-facing CLI capability changes; internal test timeout seam on `definition_lines`.

## Impact
`src/devops_cli/roadmap/premise.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stage/stage_probe.py`, `tests/roadmap/test_premise.py`, and `tests/roadmap/stage/test_roadmap_stage_probe.py`.

## Feasibility
Confirmed in `src/devops_cli/roadmap/refine/refine.py` (`git_result` uses `timeout=15`) and `tests/roadmap/test_premise.py`.

## Existing Tool Considered
Alternatives check records `not-applicable` (`type/test`, no model call). `pytest` and `pytest-xdist` run the tests; adding the `timeout` seam costs ~300 tokens and ~15 minutes.
