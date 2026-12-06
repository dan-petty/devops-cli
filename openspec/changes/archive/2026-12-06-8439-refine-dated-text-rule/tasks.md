# Tasks

## 1. Prompt and Investigation Rule

- [x] 1.1 Add failing tests in `tests/roadmap/refine/test_roadmap_refine_proposal.py` and `tests/roadmap/refine/test_roadmap_refine_investigation.py` asserting the dated-text rule, live-read requirement, block prohibition, and `search_code` archive note.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_proposal.py tests/roadmap/refine/test_roadmap_refine_investigation.py -k "dated_text or archive_as_past_plans"` fails on base
- [x] 1.2 Update `src/devops_cli/ai/tasks/roadmap_refine_reply.md` (in ASD-STE100 at `sources` and `suspected_block`) and `search_code` docstring in `src/devops_cli/roadmap/refine/refine_investigation.py`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine`
  - Verification: `$ git grep -n 'openspec/changes/archive' -- src/devops_cli/ai/tasks/roadmap_refine_reply.md src/devops_cli/roadmap/refine/refine_investigation.py`

## 2. Documents and Checks

- [x] 2.1 Validate OpenSpec change, docs, and pre-commit lint suite.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --all --strict && make lint`
