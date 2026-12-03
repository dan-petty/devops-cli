# Tasks

## 1. The answer step (behavior)

- [x] 1.1 Write failing tests for the source gate, the post-check, the owner frame, the person criterion, the challenger, the read-only tools and the spend cap
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve_answer.py`
- [x] 1.2 Add `resolve_answer.py` with `answer_item`, `verify_source`, `post_check`, `SpendCap`, `AgentAnswerer` and `CheckoutSources`, and the two task prompts
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve_answer.py`

## 2. The run, the gate and the measures (behavior)

- [x] 2.1 Write failing tests for one comment for each answers hash, a stop after each write, a stop at the cap, the gold-set gate and the useful share
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py`
- [x] 2.2 Wire the step into `run_resolve`, add `resolve_measure.py`, the record keys, the two counters, the dry-run requests and the option `--source`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py`
- [x] 2.3 Make the limits of the step settings of `roadmap.resolve` (ADR 0048), with the USD cap as a hard ceiling, and give each other number a class in the limit table
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_limit_classes.py tests/security/test_config_declarations.py`

## 3. Documents

- [x] 3.1 Regenerate the command and telemetry references, and describe the answer step in the roadmap documents
  - Verification: `$ uv run devops docs generate`

## Workflow follow-up

- The gold set, its scorer, the fit of `resolve.question_class` in `shadow` and the live proof on 5 items: #8283.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
