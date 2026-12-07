# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit, Hypothesis property, and stage publish detail tests (#8947)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/stage/test_roadmap_stage_publish_checks.py tests/security/test_redaction_properties.py tests/security/test_secret_redaction.py`
- [x] 1.2 Implement `SecretMatch`/`find_secret`, update `stage_secret`, and pass `path`, `line`, and `label` in `check_content`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/stage/test_roadmap_stage_publish_checks.py tests/security/test_redaction_properties.py tests/security/test_secret_redaction.py`

## 2. Documents

- [x] 2.1 Update `roadmap-stage/phases` spec delta and run `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
