# Tasks

## 1. The check (behavior)

- [x] 1.1 Write the failing tests in `tests/roadmap/refine/test_roadmap_refine_placeholder.py`: five cut texts fail with `placeholder_text`, three texts that name the marker stay valid, a cut deferred part fails, and two cut replies file no issue and write nothing.
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_placeholder.py -q`
- [x] 1.2 Add `ends_cut` and the message `reply_cut`, and call them from `_reply_text`.
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_placeholder.py tests/roadmap/test_roadmap_pull_form.py -q`

## 2. The documents (documents)

- [x] 2.1 State the rule in `docs/roadmap/refine.md` and validate the change artifacts.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 8953-refuse-a-reply-text-that-ends-cut --strict`
