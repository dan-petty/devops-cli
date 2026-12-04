# Tasks

## 1. Tests & Verification First
- [x] 1.1 Write failing test suite for Agent-path decision calls, loop behavior, missing-answer fallback, `RunUsage`/spend hook, span privacy (`include_content=False`), and removal of `asyncio.run`/`BlockingPortal`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/test_jev.py tests/roadmap/test_roadmap_decision_point.py tests/roadmap/intake/test_roadmap_intake_jev.py -k "hold_no_event_loop_glue or no_style_noise or missing_asked_answer or keeps_span_content_off or partial_reply_of_intake or typed_int_enum_rubrics" -q` (confirmed RED baseline)

## 2. Implementation
- [x] 2.1 Update `build_agent` in `src/devops_cli/ai/client/factory.py` (skip ASD-STE100 instructions for `DecisionModel`, fall back to `base_url` in spend tracking, fail open on ledger errors) and refactor `src/devops_cli/ai/jev.py` to remove `jev_portal`, `reset_jev_portal`, `decide_with_jev`, `record_jev_spend`, and remove `reset_jev_portal` from `tests/conftest.py`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/client/test_agent_factory.py tests/ai/test_jev*.py -q`
- [x] 2.2 Migrate `src/devops_cli/roadmap/decision_step.py` and `src/devops_cli/roadmap/decision_point.py` to `build_agent` (`run_sync` / `await run`) with bounded float output models and `UnexpectedModelBehavior` fallback
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_roadmap_decision_point.py tests/roadmap/references/test_reference_step.py -q`
- [x] 2.3 Migrate `src/devops_cli/roadmap/intake/intake_jev.py` and `src/devops_cli/roadmap/intake/intake_jev_shadow.py` to one Agent output model with `ValueLevel`/`EffortLevel` `IntEnum`s, described `type` options, and `duplicates` list/shortlist fields
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/intake/test_roadmap_intake_jev.py tests/roadmap/intake/test_roadmap_intake_jev_shadow.py tests/roadmap/test_roadmap_jev_eval.py tests/roadmap/test_roadmap_jev_shadow_report.py tests/commands/test_roadmap_eval_jev.py -q`
- [x] 2.4 Migrate `src/devops_cli/ai/jev_ask.py` and `src/devops_cli/roadmap/jev_completeness.py` to `build_agent` with kind-selected output models
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_ai_ask_jev.py tests/roadmap/test_jev_completeness.py tests/roadmap/test_jev_completeness_eval.py -q`

## 3. Documents & Gates
- [x] 3.1 Update `src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md`, verify docs, archive OpenSpec change, and verify ruff, mypy, docs check, openspec check, and test coverage (339 passed, 91.26% coverage)
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 uv run devops openspec check`
