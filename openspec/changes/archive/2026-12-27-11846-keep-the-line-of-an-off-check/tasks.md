# Tasks

## 1. The lines that a document names

Kind: behavior. Reads: `src/devops_cli/roadmap/job_result.py`. Changes: `src/devops_cli/roadmap/alternatives_submit.py`, `src/devops_cli/roadmap/open_row.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_roadmap_sweep_lines.py`, `tests/roadmap/test_roadmap_open_row.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [x] 1.1 Add `test_a_sweep_says_one_time_a_round_why_the_alternatives_check_is_off`, which runs `devops roadmap sweep` over the fake collector. Read the lines of the mode `plan` and of a skipped Job from stderr in their present tests. Before the change, each test finds no line.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_sweep_lines.py`
- [x] 1.2 Write the three lines with `log_job_line`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_open_row.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 2. The alert table

Kind: other. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Give the Loki query of the line and the value `All` of the variable `Job` in the row `RoadmapServiceAlternativesNotSearching`.
  - Verification: `$ ! git grep -n -F 'Read the log of the Service for `The alternatives check' -- docs/`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds the change, run the query of the alert row in Loki for a repository with the check off, 5 hours after the rollout, and post the count and one line in one comment on #11846.
