# Tasks: #4867

- [x] 1.1 Write failing unit tests for soft-cap extension on falling judge findings, flat count failure, ceiling 5 failure, non-judge failure keeping limit 3, and extension message counts.
- [x] 1.2 Add `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING = 5` in `src/devops_cli/config/constants.py` and register it in `tests/roadmap/test_roadmap_limit_classes.py`.
- [x] 1.3 Update `_tries_on` and extension message formatting in `src/devops_cli/roadmap/refine/refine.py` and `src/devops_cli/lang/en/messages.py`.
- [x] 1.4 Update the job-failure section in `docs/roadmap/refine.md` and verify `make lint` and targeted pytest suites pass.
