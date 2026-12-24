# Tasks

## 1. The commands write the result line to stderr

- [x] 1.1 Add the test of a sweep row that reports a result, which fails on the base, and wrap the loop of `devops roadmap sweep`
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_result_lines.py -q`
- [x] 1.2 Add the test of the phase `agent` of `devops roadmap resolve`, which fails on the base, and wrap this phase
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_resolve_phases.py -q`
- [x] 1.3 Add the test of the daily brain run, which fails on the base, and wrap `devops roadmap brain daily`
  - Verification: `$ uv run pytest tests/commands/test_roadmap_brain.py -q`
- [x] 1.4 Add the check of each pod command to the `cli` fixture, and the test of a command with no wrap, which the fixture refuses
  - Verification: `$ uv run pytest tests/commands/test_roadmap_brain.py -q`

## 2. The plan funnel reads the container `main`

- [x] 2.1 Add the test of a staged line in the container `main`, which fails on the base, and use the shared selector in the two plan reads
  - Verification: `$ uv run pytest tests/roadmap/test_plan_outcome.py tests/roadmap/test_job_grade_report.py -q`

## 3. Documents

- [x] 3.1 Write in `docs/roadmap/job-success.md` which commands write the line and which containers the reads take
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, `uv run devops roadmap eval grades --window 24h` gives attempts for `retitle` and `brain_daily`, and a `Plans that build` line for `stage`.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
