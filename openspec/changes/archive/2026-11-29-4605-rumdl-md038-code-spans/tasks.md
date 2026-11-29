# Tasks

## 1. Behavior

- [x] 1.1 Add invariant tests for living-spec scope, trimmed `docs/roadmap/stage.md` log prefix tokens, and `MD038`/`openspec/specs` doc mentions in `tests/invariants/test_rumdl_links.py`
  - Verification: `$ uv run pytest tests/invariants/test_rumdl_links.py`
- [x] 1.2 Enable `MD038` in `.rumdl.toml` and update `tests/gate/rumdl_links.py` for `MD038` defect verification and `openspec/specs/` scope
  - Verification: `$ uv run python -c "import sys; from tests.gate.rumdl_links import main; sys.exit(main())"`
- [x] 1.3 Fix split nested-backtick and edge-space code spans across in-scope Markdown and `openspec/specs/`, update `docs/roadmap/stage.md`, and update `CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md`
  - Verification: `$ uv run devops ci --check --no-cache --only docs`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
