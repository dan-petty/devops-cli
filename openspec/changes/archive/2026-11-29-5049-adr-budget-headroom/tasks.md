# Tasks

## 1. Behavior

- [x] 1.1 Add failing ADR headroom, low-headroom helper, comment-parity, and limit-class ceiling tests in `tests/roadmap/test_roadmap_adr.py` and `tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.2 Raise `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` to `10700` and update its comment in `src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_roadmap_alternatives.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
