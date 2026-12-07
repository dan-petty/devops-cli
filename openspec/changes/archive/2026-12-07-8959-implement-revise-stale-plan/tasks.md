# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`, and `tests/roadmap/test_roadmap_explain.py` covering `plan_older` selection, `_task` revise prompt, `_describe` title order, `stage.text_hash` write on publish, and `devops roadmap explain`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/test_roadmap_explain.py -q`
- [x] 1.2 Add `plan_older_than_text` in `body_hash.py` (and reuse in `review_facts.py`), mark `ImplementTarget` in `implement.py`, surface reason in `explain.py`, and wire `prepare`, `_task`, `_describe`, and `_publish_done` in `implement_phases.py` + `messages.py`
  - Verification: `$ uv run pytest tests/roadmap/implement/ tests/roadmap/test_roadmap_explain.py tests/roadmap/steps/test_roadmap_step_review.py -q`

## 2. Documents

Kind: other.

- [x] 2.1 Document the `stage.text_hash` rule in `docs/roadmap/implement.md` and validate OpenSpec + `uv run devops docs check`
  - Verification: `$ uv run devops docs check && npm exec --offline -- openspec validate --all --strict`
