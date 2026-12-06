# Design

## Decisions
- Define `DEFAULT_GIT_RESULT_TIMEOUT_SECONDS` (`15`) on `git_result` in `src/devops_cli/roadmap/refine/refine.py` and accept `timeout: float` on `git_result`, `_Run.git`, `_grep`, `_parsed_definitions`, and `definition_lines`.
- Pass `timeout=120` only from `test_the_definition_lines_of_an_identifier_come_from_the_commit` so all product callers keep the `15` s default.

## Rejected alternatives
- Raising the `15` s default on `git_result` would alter product timeout behavior for every caller.
- Skipping the test under `xdist` would hide regressions on the real repository.
