# Tasks

## 1. Tests
- [x] 1.1 Update existing Jev intake/shadow/eval tests for removed priority question, situation-only rubric strings, and simplified Value High text in `tests/roadmap/intake/` and `tests/roadmap/test_roadmap_jev_eval.py`
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_jev.py tests/roadmap/intake/test_roadmap_intake_jev_shadow.py tests/roadmap/test_roadmap_jev_eval.py`
- [x] 1.2 Add failing tests for closing-PR changed lines, changed files, `implement.trace` seconds, truncated/missing PR no-signal handling, two-way `halves` fitting, saved `effort_signal_edges.json` loading, >=100 bar wording, and legacy `priority` mark reading in `tests/roadmap/test_roadmap_jev_shadow_report.py` and `tests/commands/test_roadmap_eval_jev.py`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_jev_shadow_report.py tests/commands/test_roadmap_eval_jev.py`

## 2. Implementation
- [x] 2.1 Remove priority from Jev request/proposal/shadow observation, default `ModelProposal.priority = ""`, omit degree prefixes in `_rubric`, and update `CONST_ROADMAP_JEV_VALUE_LEVELS` `High` description
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_jev.py tests/roadmap/intake/test_roadmap_intake_jev_shadow.py tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/test_roadmap_jev_eval.py`
- [x] 2.2 Implement merged-PR effort signals, trace seconds, `halves` 33rd/67th percentile fitting, `src/devops_cli/roadmap/effort_signal_edges.json` loader/data, and bar/Effort section in `jev_shadow_report.py`, `roadmap_eval_jev.py`, and `messages.py`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_jev_shadow_report.py tests/commands/test_roadmap_eval_jev.py`

## 3. Documents and Gates
- [x] 3.1 Regenerate docs and run `openspec`, `docs`, `lint`, `format`, `typecheck`, and `tests/roadmap/` validation
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only docs --only openspec --only lint --only format --only typecheck`
