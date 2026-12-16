# Tasks

## 1. The link line reaches stderr in a Job pod

Kind: behavior. Reads: `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/references/step.py`, `src/devops_cli/commands/roadmap_jobs.py`, `tests/roadmap/references/test_reference_step.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/references/step.py`, `tests/roadmap/references/test_reference_step.py`.

- [x] 1.1 Write the failing test: the step in mode `plan` inside `job_lines_to_stderr` writes the verified link to stderr as one JSON line, and writes no line for a dropped path. Point the existing test of the link line at the new logger.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/references/test_reference_step.py`
- [x] 1.2 Add `CONST_ROADMAP_ALTERNATIVES_REFERENCE_LINKS_LOGGER`, log the link line of `ReferenceStep._log_plan` on that logger, and list it in `_LINE_LOGGERS`.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/references tests/roadmap/test_job_result.py tests/roadmap/test_roadmap_alternatives_references.py tests/roadmap/test_roadmap_limit_classes.py`

## 2. Documents

Kind: other. Reads: `docs/roadmap/alternatives.md`, `docs/roadmap/job-success.md`. Changes: `docs/roadmap/alternatives.md`.

- [ ] 2.1 Write in the section of the reference step that a Job pod writes each verified link of mode `plan` to stderr, so Loki holds it.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release runs in the cluster, a Loki query `{namespace="devops"} |= "The reference step of"` returns lines from the alternatives pods, one for each verified link that their result lines count in `references=`. Then the agent re-measures the relevance of #8896.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
