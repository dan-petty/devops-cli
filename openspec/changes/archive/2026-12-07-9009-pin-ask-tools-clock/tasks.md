# Tasks

## 1. Behavior

- [x] 1.1 Reproduce the post-`2026-12-07T12:00:00Z` expiry failure locally on `tests/roadmap/test_roadmap_ask_tools.py`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/test_roadmap_ask_tools.py`
- [x] 1.2 Pin the clock with `@time_machine.travel(_NOW, tick=False)` in `tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_research_measure.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec metadata and run `make lint`.
  - Verification: `UV_COMPILE_BYTECODE=0 make lint`
