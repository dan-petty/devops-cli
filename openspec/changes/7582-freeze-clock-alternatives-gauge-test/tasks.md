# Tasks

## 1. Behavior

- [x] 1.1 Freeze `NOW` with `@time_machine.travel(NOW, tick=False)` on the alternatives gauge tests
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/test_roadmap_alternatives.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec change folder
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops openspec check`
